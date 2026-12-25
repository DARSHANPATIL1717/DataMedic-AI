import hashlib
import hmac
import os
import re
import secrets
import time
from contextlib import contextmanager
from uuid import uuid4

import boto3
import psycopg
from botocore.exceptions import ClientError
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from security import UserError

load_dotenv()
env = os.environ
bucket = env.get("S3_BUCKET") or "datamedic"
external = bool(env.get("S3_BUCKET"))


def client():
    if external:
        return boto3.client(
            "s3",
            endpoint_url=env.get("S3_ENDPOINT") or None,
            region_name=env.get("AWS_REGION", "us-east-1"),
        )
    return boto3.client(
        "s3",
        endpoint_url=env.get("LOCAL_OBJECT_URL", "http://127.0.0.1:19016"),
        aws_access_key_id="datamedic",
        aws_secret_access_key=env["OBJECT_PASSWORD"],
        region_name="us-east-1",
    )


s3 = client()


@contextmanager
def connect():
    options = (
        {}
        if env.get("DATABASE_URL")
        else dict(
            host=env.get("PG_HOST", "127.0.0.1"),
            port=int(env.get("PG_PORT", "55436")),
            user=env.get("PG_USER", "datamedic_app"),
            dbname="datamedic",
            password=env["DB_APP_PASSWORD"],
        )
    )
    with psycopg.connect(
        env.get("DATABASE_URL", ""), row_factory=dict_row, connect_timeout=5, **options
    ) as c:
        yield c


def schema():
    with connect() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS users(
         id uuid PRIMARY KEY, name text NOT NULL, email text UNIQUE NOT NULL, bio text DEFAULT '',
         salt bytea, digest bytea, subject text UNIQUE, joined timestamptz DEFAULT now(),
         failures int DEFAULT 0, retry bigint DEFAULT 0);
        CREATE TABLE IF NOT EXISTS sessions(
         token text PRIMARY KEY, owner uuid REFERENCES users ON DELETE CASCADE, expires timestamptz NOT NULL);
        CREATE TABLE IF NOT EXISTS datasets(
         id uuid PRIMARY KEY, owner uuid NOT NULL REFERENCES users, title text NOT NULL, filename text NOT NULL,
         target text NOT NULL, held jsonb NOT NULL, refname text, bytes bigint, head int DEFAULT 0,
         created timestamptz DEFAULT now(),updated timestamptz DEFAULT now());
        CREATE INDEX IF NOT EXISTS owned ON datasets(owner,updated DESC);
        CREATE TABLE IF NOT EXISTS versions(
         dataset uuid REFERENCES datasets ON DELETE CASCADE, version int, event text NOT NULL,
         rows int, health real, state jsonb NOT NULL, stamp timestamptz DEFAULT now(), PRIMARY KEY(dataset,version));
        CREATE TABLE IF NOT EXISTS garbage (key text PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY,stamp timestamptz DEFAULT now());
        """)


def init():
    with connect() as c:
        c.execute("SELECT id FROM users LIMIT 0")
    if not external:
        try:
            s3.head_bucket(Bucket=bucket)
        except ClientError as err:
            if err.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
            s3.create_bucket(Bucket=bucket)
    purge()


def key(uid, did, ref=False):
    return f"uploads/{uid}/{did}/" + ("reference.csv" if ref else "original.csv")


def put(uid, did, raw, ref):
    for r, data in [(False, raw), (True, ref)]:
        if data is not None:
            s3.put_object(
                Bucket=bucket, Key=key(uid, did, r), Body=data, ContentType="text/csv"
            )


def get(uid, did, ref=False):
    stream = s3.get_object(Bucket=bucket, Key=key(uid, did, ref))["Body"]
    try:
        data = stream.read(10_000_001)
        if len(data) > 10_000_000:
            raise UserError("Stored file size exceeds the upload limit.")
        return data
    finally:
        stream.close()


def discard(uid, did):
    with connect() as c:
        for r in [False, True]:
            c.execute(
                "INSERT INTO garbage VALUES (%s) ON CONFLICT DO NOTHING",
                (key(uid, did, r),),
            )
    purge()


def purge():
    with connect() as c:
        for row in c.execute(
            "SELECT key FROM garbage FOR UPDATE SKIP LOCKED"
        ).fetchall():
            s3.delete_object(Bucket=bucket, Key=row["key"])
            c.execute("DELETE FROM garbage WHERE key=%s", (row["key"],))


def label(name):
    if not 1 <= len(name.strip()) <= 80:
        raise UserError("Enter a name of 1â€“80 characters.")
    return name.strip()


def digest(p, salt):
    return hashlib.scrypt(
        p.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=256 * 1024**2
    )


def credentials(p):
    if not 12 <= len(p) <= 256:
        raise UserError("Use 12â€“256 characters for your password.")
    salt = secrets.token_bytes(16)
    return salt, digest(p, salt)


def create(name, email, p):
    uid = uuid4()
    email = email.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise UserError("Invalid email.")
    with connect() as c:
        c.execute(
            "INSERT INTO users(id,name,email,salt,digest) VALUES (%s,%s,%s,%s,%s)",
            (uid, label(name), email, *credentials(p)),
        )
    return uid


def verify(email, password):
    with connect() as c:
        u = c.execute(
            "SELECT * FROM users WHERE email=%s FOR UPDATE", (email.strip().casefold(),)
        ).fetchone()
        now = int(time.time())
        if u and u["retry"] > now:
            raise UserError("Please retry in a minute.")
        check = digest(password, u["salt"] if u and u["salt"] else bytes(16))
        if u and u["digest"] and hmac.compare_digest(check, u["digest"]):
            c.execute("UPDATE users SET failures=0,retry=0 WHERE id=%s", (u["id"],))
            return u["id"], u["digest"]
        if u:
            c.execute(
                "UPDATE users SET failures=%s,retry=%s WHERE id=%s",
                (
                    (u["failures"] + 1) % 5,
                    now + 60 if u["failures"] >= 4 else 0,
                    u["id"],
                ),
            )
    raise UserError("Check your email and password.")


def google(claims):
    if (
        claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com")
        or claims.get("email_verified") is not True
    ):
        raise UserError("A verified Google email is required.")
    subject = claims["sub"]
    email = claims["email"].strip().casefold()
    with connect() as c:
        row = c.execute("SELECT id FROM users WHERE subject=%s", (subject,)).fetchone()
        if row:
            return row["id"]
        row = c.execute(
            "SELECT id,subject FROM users WHERE email=%s", (email,)
        ).fetchone()
        if row:
            if row["subject"]:
                raise UserError("This email already has another Google identity.")
            return None
        if env.get("ALLOW_REGISTRATION", "true").lower() != "true":
            raise UserError("Account registration is closed.")
        uid = uuid4()
        c.execute(
            "INSERT INTO users(id,email,name,subject) VALUES (%s,%s,%s,%s)",
            (uid, email, (claims.get("name") or email)[:80], subject),
        )
        return uid


def owned(c, uid, did, version=None):
    row = c.execute(
        """SELECT d.*,v.version,v.state,v.health,v.rows FROM datasets d JOIN versions v
      ON v.dataset=d.id AND v.version=coalesce(%s,d.head) WHERE d.owner=%s AND d.id=%s""",
        (version, uid, did),
    ).fetchone()
    if not row:
        raise LookupError("Dataset or version unavailable.")
    return row


def save(c, uid, did, head, event, state, rows, health):
    row = c.execute(
        "UPDATE datasets SET head=head+1,updated=now() WHERE owner=%s AND id=%s AND head=%s RETURNING head",
        (uid, did, head),
    ).fetchone()
    if not row:
        raise UserError("This dataset changed. Reopen it before editing.")
    c.execute(
        "INSERT INTO versions(dataset,version,event,state,rows,health) VALUES (%s,%s,%s,%s,%s,%s)",
        (did, head + 1, event, Jsonb(state), rows, health),
    )
