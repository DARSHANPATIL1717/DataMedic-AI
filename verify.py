"""Run against a local Docker installation. Creates and removes two disposable identities."""

import os
import secrets
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

import database as db

load_dotenv()
url = os.environ["APP_URL"]
assert (
    url == "http://127.0.0.1:8512" and not db.external and not os.getenv("DATABASE_URL")
)
clients = [
    httpx.Client(
        base_url="http://127.0.0.1:8000" if os.getenv("PG_HOST") == "postgres" else url,
        headers={"X-DataMedic": "1"},
        timeout=150,
        trust_env=False,
    )
    for _ in range(2)
]
a, b = clients
emails = [secrets.token_hex(20) + "@example.invalid" for _ in clients]
pw = secrets.token_urlsafe(24)


def ok(r):
    assert r.is_success, (r.status_code, r.text[:240])
    return r.json()


try:
    with db.connect() as c:
        rights = c.execute(
            "SELECT rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user"
        ).fetchone()
        assert not any(rights.values())
        assert not c.execute(
            "SELECT has_table_privilege(current_user,'versions','UPDATE') as edit"
        ).fetchone()["edit"]
    assert not os.getenv("POSTGRES_PASSWORD")
    anon = a.get("/api/datasets")
    assert anon.status_code == 401
    assert anon.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in anon.headers["Content-Security-Policy"]
    assert anon.headers["X-Content-Type-Options"] == "nosniff"
    assert a.get("/docs").status_code == 404
    assert a.get("/.env").status_code == 404
    assert a.post("/api/logout", headers={"X-DataMedic": "0"}).status_code == 403
    assert (
        a.post("/api/inspect", files={"file": ("sample.csv", b"a,b\n1,2")}).status_code
        == 401
    )
    assert a.post("/api/auth/login", content=b" " * 65537).status_code == 413
    invalid = a.post("/api/auth/login", json={"email": "invalid", "password": pw * 10})
    assert invalid.status_code == 422 and pw not in invalid.text

    assert (
        a.post("/api/logout", headers={"Origin": "https://example.invalid"}).status_code
        == 403
    )
    if a.get("/api/me").json()["google"]:
        r = a.get("/api/google")
        print(
            "Google redirect:",
            r.status_code,
            urlsplit(r.headers.get("location", "")).hostname,
        )
        assert urlsplit(r.headers.get("location", "")).hostname == "accounts.google.com"
    for client, email in zip(clients, emails):
        ok(
            client.post(
                "/api/auth/register", json=dict(name="QA", email=email, password=pw)
            )
        )
        assert ok(client.get("/api/datasets")) == []
    assert (
        a.post("/api/inspect", files={"file": ("notes.txt", b"a,b\n1,2")}).status_code
        == 400
    )
    assert (
        a.post("/api/inspect", files={"file": ("notes.csv", b"a,b\n1")}).status_code
        == 400
    )
    assert ok(a.post("/api/inspect"))["rows"] == 850
    ok(a.patch("/api/profile", json=dict(name="Test account", bio="Updated")))
    assert a.get("/api/me").json()["user"]["name"] == "Test account"
    import engine

    data = engine.demo()
    assert ok(a.post("/api/inspect", files={"file": ("test.csv", data)}))["rows"] == 850
    did = ok(
        a.post(
            "/api/datasets",
            files={"file": ("test.csv", data), "reference": ("ref.csv", data)},
            data=dict(target="churn", title="Test", reserve="true"),
        )
    )["id"]
    path = "/api/datasets/" + did
    assert (
        b.get(path).status_code == 404
        and b.get(path + "/download/original").status_code == 404
    )
    assert b.post(path + "/rename", json=dict(head=1, title="Other")).status_code == 404
    assert b.get(path + "/download/reference").status_code == 404
    assert b.delete(path + "?head=1").status_code == 409
    assert a.get(path + "/download/original").content == data
    assert a.get(path + "/download/reference").content == data
    d = ok(a.get(path))
    assert d["rows"] + d["held_count"] == 850

    def action(op, head, **kwargs):
        return ok(a.post(path + "/" + op, json=dict(head=head, **kwargs)))

    plan = dict(actions=engine.ACTIONS, drop=["annual_fee"])
    assert action("preview", 1, **plan)["removed"] > 0
    action("apply", 1, **plan)
    assert a.post(path + "/undo", json=dict(head=1)).status_code == 409
    action("compare", 2)
    action("weights", 3, weights=engine.WEIGHTS)
    action("rename", 4, title="Renamed")
    assert a.get(path + "/download/pdf").content.startswith(b"%PDF")
    assert "annual_fee" not in a.get(path + "/download/csv").text.splitlines()[0]
    cookie = a.cookies.get("dm")
    ok(a.post("/api/logout"))
    assert a.get(path, headers={"Cookie": "dm=" + cookie}).status_code == 401
    assert a.get(path).status_code == 401
    ok(a.post("/api/auth/login", json=dict(email=emails[0], password=pw)))
    assert ok(a.get(path))["state"]["metrics"]["Cleaned"]["Accuracy"] > 0
    action("undo", 4)
    action("restore", 5, version=3)
    d = ok(a.get(path))
    assert len(d["history"]) == 6 and d["state"]["metrics"] and d["title"] == "Renamed"
    ok(a.delete(path + "?head=6"))
    assert a.get(path).status_code == 404
    old = a.cookies.get("dm")
    ok(a.post("/api/password", json=dict(current=pw, new=secrets.token_urlsafe(24))))
    assert a.get("/api/datasets", headers={"Cookie":"dm="+old}).status_code==401
    print(
        "PASS: accounts, ownership, CSV, reference, diagnosis, repairs, comparison, revisions, PDF, deletion, password"
    )
finally:
    for client in clients:
        client.close()
    with db.connect() as c:
        for email in emails:
            for row in c.execute(
                "DELETE FROM datasets WHERE owner=(SELECT id FROM users WHERE email=%s) RETURNING id,owner",
                (email,),
            ).fetchall():
                db.discard(row["owner"], row["id"])
            c.execute("DELETE FROM users WHERE email=%s", (email,))
