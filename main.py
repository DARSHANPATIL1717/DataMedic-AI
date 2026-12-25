import hashlib
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as Uploaded
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

import database as db
import engine as e
from report import pdf
from security import Boundary, UserError, check_csv, check_settings, spreadsheet

URL = os.environ["APP_URL"].rstrip("/")
check_settings(URL, os.environ["SESSION_KEY"])
secure = URL.startswith("https://")
google = bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))
oauth = OAuth()
if google:
    oauth.register(
        "google",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
        },
    )


@asynccontextmanager
async def lifespan(app):
    db.init()
    yield


app = FastAPI(title="DataMedic API", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SESSION_KEY"],
    https_only=secure,
    session_cookie="dm_flow",
    max_age=600,
    same_site="lax",
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[urlsplit(URL).hostname])


app.add_middleware(Boundary, origin=URL)


@app.exception_handler(RequestValidationError)
def bad_fields(req, exc):
    return JSONResponse(
        {"detail": "Invalid request fields. Check required values and lengths."}, 422
    )


@app.exception_handler(ValueError)
def invalid(req, exc):
    message = (
        str(exc)
        if isinstance(exc, UserError)
        else "Invalid input. Check the data type and format."
    )
    return JSONResponse({"detail": message}, 400)


@app.exception_handler(db.psycopg.IntegrityError)
def conflict(req, exc):
    return JSONResponse({"detail": "Account or version already exists."}, 409)


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    name: str = Field(default="", max_length=80)


class Profile(BaseModel):
    name: str = Field(max_length=80)
    bio: str = Field(default="", max_length=300)


class Password(BaseModel):
    current: str = Field(max_length=256)
    new: str = Field(max_length=256)


class Edit(BaseModel):
    head: int = Field(ge=1, le=2147483647)
    actions: list[str] = Field(default_factory=list, max_length=4)
    drop: list[str] = Field(default_factory=list, max_length=100)
    weights: dict[str, int] = Field(default_factory=dict, max_length=5)
    version: int | None = None
    title: str = Field(default="", max_length=80)


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start(req, response, uid, prior=None):
    raw = secrets.token_urlsafe(40)
    with db.connect() as c:
        if (
            prior
            and not c.execute(
                "SELECT id FROM users WHERE id=%s AND digest=%s FOR UPDATE",
                (uid, prior),
            ).fetchone()
        ):
            raise HTTPException(401, "Sign in again.")
        c.execute(
            "DELETE FROM sessions WHERE expires<=now() OR token=%s",
            (hashed(req.cookies.get("dm", "")),),
        )
        c.execute(
            "INSERT INTO sessions VALUES (%s,%s,now()+interval '1 hour')",
            (hashed(raw), uid),
        )
    req.session.clear()
    response.set_cookie(
        "dm", raw, max_age=3600, httponly=True, secure=secure, samesite="lax"
    )
    return response


def current(req: Request):
    with db.connect() as c:
        return c.execute(
            """SELECT id,name,email,bio,joined,subject IS NOT NULL AS google,digest IS NOT NULL AS local
        FROM users JOIN sessions ON owner=id WHERE token=%s AND expires>now()""",
            (hashed(req.cookies.get("dm", "")),),
        ).fetchone()


def user(req: Request):
    u = current(req)
    if not u:
        raise HTTPException(401, "Sign in to continue.")
    return u


@app.get("/api/me")
def me(req: Request):
    return dict(
        user=current(req),
        google=google,
        link=req.session.get("link", {}).get("email"),
        actions=e.ACTIONS,
    )


@app.post("/api/auth/{method}")
def auth(method: str, p: Login, req: Request):
    prior = None
    if (
        method == "register"
        and os.getenv("ALLOW_REGISTRATION", "true").lower() != "true"
    ):
        raise HTTPException(403, "Account registration is closed.")
    if method == "register":
        uid = db.create(p.name, p.email, p.password)
    elif method == "login":
        uid, prior = db.verify(p.email, p.password)
    elif method == "link":
        link = req.session.get("link")
        if not link or link["exp"] <= time.time():
            raise UserError("Start Google sign-in again.")
        uid, prior = db.verify(link["email"], p.password)
        with db.connect() as c:
            if not c.execute(
                "UPDATE users SET subject=%s WHERE id=%s AND subject IS NULL AND digest=%s",
                (link["sub"], uid, prior),
            ).rowcount:
                raise UserError("Already linked. Sign in again.")
    else:
        raise HTTPException(404)
    return start(req, JSONResponse({"ok": True}), uid, prior)


@app.get("/api/google")
async def google_start(req: Request):
    if not google:
        raise HTTPException(503, "Google sign-in is not configured.")
    req.session.clear()
    return await oauth.google.authorize_redirect(
        req, URL + "/oauth2callback", prompt="select_account"
    )


@app.get("/oauth2callback")
async def callback(req: Request):
    try:
        token = await oauth.google.authorize_access_token(req)
        claims = token["userinfo"]
        if (
            not claims.get("sub")
            or not claims.get("email")
            or claims.get("exp", 0) <= time.time()
        ):
            raise UserError("Invalid identity.")
        uid = await run_in_threadpool(db.google, claims)
        if not uid:
            req.session.clear()
            req.session["link"] = {k: claims[k] for k in ("email", "sub", "exp")}
            return RedirectResponse("/")
        return await run_in_threadpool(start, req, RedirectResponse("/"), uid)
    except Exception as err:
        logging.warning("Google login failed: %s", type(err).__name__)
        req.session.clear()
        return RedirectResponse("/?auth=failed")


@app.post("/api/logout")
def logout(req: Request, response: Response):
    with db.connect() as c:
        c.execute(
            "DELETE FROM sessions WHERE token=%s", (hashed(req.cookies.get("dm", "")),)
        )
    response.delete_cookie("dm")
    req.session.clear()
    return {"ok": True}


@app.patch("/api/profile")
def profile(p: Profile, u=Depends(user)):
    with db.connect() as c:
        c.execute(
            "UPDATE users SET name=%s,bio=%s WHERE id=%s",
            (db.label(p.name), p.bio, u["id"]),
        )
    return {"ok": True}


@app.post("/api/password")
def password(p: Password, response: Response, u=Depends(user)):
    if not u["local"]:
        raise HTTPException(403, "Manage your password with Google.")
    uid, prior = db.verify(u["email"], p.current)
    with db.connect() as c:
        if not c.execute(
            "UPDATE users SET salt=%s,digest=%s WHERE id=%s AND digest=%s",
            (*db.credentials(p.new), uid, prior),
        ).rowcount:
            raise HTTPException(409, "Password changed. Sign in again.")
        c.execute("DELETE FROM sessions WHERE owner=%s", (uid,))
    response.delete_cookie("dm", secure=secure, httponly=True)
    return {"ok": True}


@app.get("/api/datasets")
def library(u=Depends(user)):
    with db.connect() as c:
        return c.execute(
            """SELECT id,title,filename,target,updated,bytes,head,rows,health,event FROM datasets
          JOIN versions ON id=dataset AND head=version WHERE owner=%s ORDER BY updated DESC""",
            (u["id"],),
        ).fetchall()


def fetch(uid, did, v=None):
    with db.connect() as c:
        try:
            return db.owned(c, uid, did, v)
        except LookupError:
            raise HTTPException(404, "Dataset unavailable.")


def replay(row):
    data = e.read(db.get(row["owner"], row["id"]))
    held = row["held"]
    test = data.loc[held] if held else None
    original = working = data.drop(held)
    for acts, drop in row["state"]["plans"]:
        working = e.repair(working, row["target"], acts, drop)
    return original, working, test


def table(data):
    return dict(
        fields=list(data.columns),
        records=json.loads(data.head(100).to_json(orient="values")),
        ids=data.index[:100].tolist(),
    )


async def csv_form(req: Request, u=Depends(user)):
    # Authenticate before any multipart parsing or spooling.
    async with req.form(max_files=2, max_fields=4, max_part_size=4096) as form:
        yield form


def read_upload(f):
    if (
        not isinstance(f, Uploaded)
        or not f.filename
        or not f.filename.lower().endswith(".csv")
        or len(f.filename) > 240
        or any(ch in f.filename for ch in ("\\", "/", "\r", "\n", "\0"))
    ):
        raise UserError("Select a CSV file with a valid filename.")
    raw = f.file.read(10_000_001)
    check_csv(raw)
    return raw


@app.post("/api/inspect")
def inspect(form=Depends(csv_form)):
    d = e.read(read_upload(form["file"]) if "file" in form else e.demo())
    return {"columns": list(d.columns), "rows": len(d)}


@app.post("/api/datasets")
def upload(form=Depends(csv_form), u=Depends(user)):
    target, title, reserve = (form.get(k, "") for k in ("target", "title", "reserve"))
    if not all(
        isinstance(x, str) for x in (target, title, reserve)
    ) or reserve.lower() not in ("", "true", "false"):
        raise UserError("Invalid upload options.")
    reserve = reserve.lower() != "false"
    title = db.label(title)
    file, reference = form.get("file"), form.get("reference")
    raw = read_upload(file) if file is not None else e.demo()
    ref = read_upload(reference) if reference is not None else None
    d = e.read(raw)
    if target not in d:
        raise UserError("Choose a valid target.")
    train, test = e.split(d, target) if reserve else (d, None)
    result = e.diagnose(train, target, e.read(ref) if ref is not None else None)
    state = dict(result=result, plans=[], weights=e.WEIGHTS, metrics=None)
    uid, did = u["id"], uuid4()
    try:
        db.put(uid, did, raw, ref)
        with db.connect() as c:
            c.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (uid,))
            if (
                c.execute(
                    "SELECT count(*) AS n FROM datasets WHERE owner=%s", (uid,)
                ).fetchone()["n"]
                >= 50
            ):
                raise UserError(
                    "Dataset limit reached. Remove a dataset before adding another."
                )
            c.execute(
                "INSERT INTO datasets(id,owner,title,filename,target,held,refname,bytes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    did,
                    uid,
                    title,
                    file.filename if file else "churn.csv",
                    target,
                    Jsonb(test.index.tolist() if reserve else []),
                    reference.filename if reference else None,
                    len(raw),
                ),
            )
            db.save(
                c,
                uid,
                did,
                0,
                "Initial diagnosis",
                state,
                len(train),
                e.score(result["parts"], e.WEIGHTS),
            )
    except Exception:
        db.discard(uid, did)
        raise
    return {"id": did}


@app.get("/api/datasets/{did}")
def detail(did: UUID, version: int | None = None, u=Depends(user)):
    row = fetch(u["id"], did, version)
    _, data, _ = replay(row)
    with db.connect() as c:
        history = c.execute(
            "SELECT version,stamp,event,rows,health FROM versions WHERE dataset=%s ORDER BY version DESC",
            (did,),
        ).fetchall()
    counts = data[row["target"]].astype("string").value_counts().head(30)
    row.pop("owner", None)
    row["held_count"] = len(row.pop("held"))
    return dict(
        **row,
        **table(data),
        history=history,
        missing=int(data.isna().sum().sum()),
        classes=[[str(k), int(v)] for k, v in counts.items()],
    )


@app.post("/api/datasets/{did}/{op}")
def modify(did: UUID, op: str, p: Edit, u=Depends(user)):
    uid = u["id"]
    if len(set(p.drop)) != len(p.drop) or len(set(p.actions)) != len(p.actions):
        raise UserError("Choose each operation once.")
    if op == "restore" and not p.version:
        raise UserError("Select a version.")
    row = fetch(uid, did, p.version if op == "restore" else None)
    if row["head"] != p.head:
        raise HTTPException(409, "Reopen the dataset to load the latest changes.")
    if p.head >= 200 and op != "rename":
        raise UserError("Version limit reached. Export and start a new dataset.")
    state = row["state"]
    target = row["target"]
    if op == "rename":
        with db.connect() as c:
            c.execute(
                "UPDATE datasets SET title=%s WHERE id=%s AND owner=%s",
                (db.label(p.title), did, uid),
            )
        return {"id": did}
    if op == "restore":
        event = f"Restored version {p.version}"
    elif op == "weights":
        if set(p.weights) != set(e.WEIGHTS) or any(
            v < 0 or v > 100 for v in p.weights.values()
        ):
            raise UserError("Use weights between 0 and 100.")
        state["weights"] = p.weights
        event = "Updated scoring weights"
    elif op in ("apply", "preview", "undo", "compare"):
        original, data, test = replay(row)
        plans = state["plans"]
        if op == "compare":
            if not plans:
                raise UserError("Apply a repair before comparing.")
            state["metrics"] = e.compare(original, test, target, plans)
            event = "Compared models"
        else:
            if op == "undo":
                if not plans:
                    raise UserError("No repair to undo.")
                plans.pop()
                _, data, _ = replay(row)
                event = "Undo last repair"
            else:
                if (
                    (not p.actions and not p.drop)
                    or set(p.actions) - set(e.ACTIONS)
                    or set(p.drop) - set(data.columns)
                ):
                    raise UserError("Choose valid repairs.")
                after = e.repair(data, target, p.actions, p.drop)
                if op == "preview":
                    before = data.loc[after.index, after.columns]
                    changes = ~(before.eq(after) | (before.isna() & after.isna()))
                    examples = []
                    for col in after:
                        for idx in changes.index[changes[col]][:25]:
                            examples.append(
                                [
                                    int(idx),
                                    col,
                                    str(before.at[idx, col]),
                                    str(after.at[idx, col]),
                                ]
                            )
                    return dict(
                        **table(after),
                        removed=len(data) - len(after),
                        changed=int(changes.sum().sum()),
                        examples=examples[:25],
                    )
                data = after
                plans.append([p.actions, p.drop])
                event = ", ".join(p.actions + ["Removed " + col for col in p.drop])
            ref = e.read(db.get(uid, did, True)) if row["refname"] else None
            state.update(result=e.diagnose(data, target, ref), metrics=None)
            row["rows"] = len(data)
    else:
        raise HTTPException(404)
    score = e.score(state["result"]["parts"], state["weights"])
    with db.connect() as c:
        db.save(c, uid, did, p.head, event, state, row["rows"], score)
    return {"id": did}


@app.delete("/api/datasets/{did}")
def remove(did: UUID, head: int, u=Depends(user)):
    uid = u["id"]
    with db.connect() as c:
        if not c.execute(
            "DELETE FROM datasets WHERE id=%s AND owner=%s AND head=%s",
            (did, uid, head),
        ).rowcount:
            raise HTTPException(409, "Unavailable or changed dataset.")
        for ref in [False, True]:
            c.execute("INSERT INTO garbage VALUES (%s)", (db.key(uid, did, ref),))
    db.purge()
    return {"ok": True}


@app.get("/api/datasets/{did}/download/{kind}")
def export(did: UUID, kind: str, version: int | None = None, u=Depends(user)):
    row = fetch(u["id"], did, version)
    s = row["state"]
    if kind == "reference" and not row["refname"]:
        raise HTTPException(404)
    if kind in ("original", "reference"):
        raw = db.get(u["id"], did, kind == "reference")
    elif kind == "json":
        raw = json.dumps(s, indent=2).encode()
    elif kind in ("csv", "pdf"):
        _, data, _ = replay(row)
        raw = (
            spreadsheet(data)
            if kind == "csv"
            else pdf(
                row["title"],
                data,
                row["target"],
                s["result"],
                s["weights"],
                s["metrics"],
                s["plans"],
                len(row["held"]),
            )
        )
    else:
        raise HTTPException(404)
    ext = kind if kind in ("pdf", "json") else "csv"
    if kind in ("original", "reference"):
        ext = "csv.txt"
    return Response(
        raw,
        media_type={
            "csv": "text/csv",
            "csv.txt": "application/octet-stream",
            "pdf": "application/pdf",
            "json": "application/json",
        }[ext],
        headers={
            "Content-Disposition": f'attachment; filename="DataMedic-{kind}-v{row["version"]}.{ext}"'
        },
    )


app.mount("/", StaticFiles(directory="public", html=True), name="ui")
