"""Copy the legacy DB exactly once into an empty local installation."""

import json
import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb

import database as db


def migrate(path):
    if db.external or db.env.get("DATABASE_URL"):
        raise RuntimeError("Only migrate to the local Compose stack.")
    old = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    old.execute("BEGIN")
    db.init()
    ids = {}
    created = []
    count = 0
    try:
        with db.connect() as c:
            c.execute("LOCK TABLE users IN EXCLUSIVE MODE")
            if c.execute("SELECT 1 FROM migrations").fetchone():
                return
            if c.execute("SELECT 1 FROM users").fetchone():
                raise RuntimeError("Use an empty database.")
            c.execute("SET TIME ZONE 'UTC'")
            google = {
                r["owner"]: r for r in old.execute("SELECT * FROM google_accounts")
            }
            for u in old.execute("SELECT * FROM accounts"):
                uid = ids[u["id"]] = uuid4()
                g = google.get(u["id"])
                local = not g or not g["google_only"]
                c.execute(
                    "INSERT INTO users(id,email,name,bio,joined,salt,digest,subject,failures,retry) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        uid,
                        u["email"],
                        u["name"],
                        u["bio"],
                        u["joined"],
                        u["salt"] if local else None,
                        u["digest"] if local else None,
                        g["subject"] if g else None,
                        u["failures"],
                        u["retry"],
                    ),
                )
            for row in old.execute("SELECT * FROM datasets"):
                did = uuid4()
                uid = ids[row["owner"]]
                created.append((uid, did))
                db.put(uid, did, row["source"], row["reference"])
                for ref, name in [(False, "source"), (True, "reference")]:
                    if row[name] is not None and db.get(uid, did, ref) != row[name]:
                        raise RuntimeError("Stored bytes did not match.")
                c.execute(
                    "INSERT INTO datasets(id,owner,title,filename,target,held,refname,bytes,head,created,updated) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        did,
                        uid,
                        row["title"],
                        row["filename"],
                        row["target"],
                        Jsonb(json.loads(row["held"])),
                        row["refname"],
                        len(row["source"]),
                        row["head"],
                        row["created"],
                        row["updated"],
                    ),
                )
                for v in old.execute(
                    "SELECT * FROM revisions WHERE dataset=?", (row["id"],)
                ):
                    state = json.loads(v["state"])
                    c.execute(
                        "INSERT INTO versions VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (
                            did,
                            v["version"],
                            v["event"],
                            v["rows"],
                            v["health"],
                            Jsonb(state),
                            v["stamp"],
                        ),
                    )
                    if db.owned(c, uid, did, v["version"])["state"] != state:
                        raise RuntimeError("State mismatch")
                    count += 1
            c.execute("INSERT INTO migrations(name) VALUES ('legacy')")
    except Exception:
        for uid, did in created:
            db.discard(uid, did)
        raise
    finally:
        old.close()
    print(
        "Verified import:",
        len(ids),
        "users,",
        len(created),
        "datasets,",
        count,
        "revisions",
    )


if __name__ == "__main__":
    migrate(sys.argv[1] if len(sys.argv) > 1 else "../DataMedic/history.sqlite")
