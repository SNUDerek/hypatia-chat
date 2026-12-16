"""Hypatia account management. One process for this single-host deployment."""

import hmac
import secrets
import time
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
import httpx
import invites
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from proxy import active, removing, router, server_limits
from pydantic import BaseModel, Field
from security import connect, digest, hash_password, matches, validate


@asynccontextmanager
async def lifespan(app):
    async with await connect() as db, httpx.AsyncClient(timeout=300, trust_env=False) as client:
        if await db.fetchval("SELECT value FROM hypatia.installation WHERE key='pepper'") != digest(
            "installation", "check"
        ):
            raise RuntimeError("Restore the original account pepper.")
        app.state.db = db
        app.state.client = client
        app.state.dummy = await hash_password(secrets.token_hex(32))
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
attempts = {}


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    # Never echo a validation payload containing a password or invite.
    return JSONResponse({"detail": "Check the submitted fields."}, status_code=422)


@app.exception_handler(asyncpg.UniqueViolationError)
async def conflict(request, exc):
    return JSONResponse({"detail": "That username or code is already in use."}, status_code=409)


@app.get("/ready")
async def ready():
    await app.state.db.fetchval("SELECT 1")
    return {"ready": True}


def web(request: Request):
    if request.headers.get("x-chat-ui") != "1" or request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Use the Hypatia interface.")


def throttle(request):
    # The Nginx UI overwrites X-Client-IP using the tunnel's connecting IP.
    now = time.monotonic()
    ip = request.headers.get("x-client-ip", "local")
    if len(attempts) > 5000:
        for key in list(attempts):
            if attempts[key][0] < now:
                del attempts[key]
    until, count = attempts.get(ip, (0, 0))
    if now >= until:
        until, count = now + 60, 0
    if count >= 15:
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    attempts[ip] = (until, count + 1)


def profile(user):
    return {
        **{k: user[k] for k in ("username", "name", "token_hint", "token_created", "token_used")},
        "admin": user["id"] == "owner",
    }


async def session(request: Request):
    web(request)
    token = request.cookies.get("hypatia", "")
    user = await app.state.db.fetchrow(
        """SELECT u.* FROM hypatia.users u JOIN hypatia.sessions s
        ON u.id=s.account WHERE s.digest=$1 AND s.expires>now()""",
        digest("session", token),
    )
    if not user:
        raise HTTPException(401, "Please sign in.")
    return user


async def admin(user=Depends(session)):
    if user["id"] != "owner":
        raise HTTPException(403, "Administrator access required.")


class Login(BaseModel):
    username: str = Field(max_length=32)
    password: str = Field(max_length=128)


class Signup(Login):
    confirm: str
    invite: str = Field(max_length=80)
    name: str = ""


class Edit(BaseModel):
    username: str
    name: str
    current_password: str = Field(max_length=128)
    password: str = ""
    confirm: str = ""


async def issue_session(conn, user, request, response):
    value = secrets.token_urlsafe(32)
    await conn.execute(
        "DELETE FROM hypatia.sessions WHERE expires<=now() OR digest=$1",
        digest("session", request.cookies.get("hypatia", "")),
    )
    await conn.execute(
        """INSERT INTO hypatia.sessions VALUES ($1,$2,now()+interval '14 days')""",
        digest("session", value),
        user["id"],
    )
    response.set_cookie(
        "hypatia",
        value,
        max_age=14 * 86400,
        httponly=True,
        secure=request.headers.get("x-local-ui") != "yes",
        samesite="strict",
    )
    return profile(user)


@app.get("/account/limits")
async def limits(user=Depends(session)):
    return await server_limits(app.state.client)


@app.get("/account/me")
async def me(user=Depends(session)):
    return profile(user)


@app.post("/account/login", dependencies=[Depends(web)])
async def login(form: Login, request: Request, response: Response):
    throttle(request)
    db = app.state.db
    user = await db.fetchrow(
        "SELECT * FROM hypatia.users WHERE lower(username)=lower($1)", form.username.strip()
    )
    ok = await matches(user["password_hash"] if user else app.state.dummy, form.password)
    if not user or not ok:
        raise HTTPException(401, "Incorrect username or password.")
    async with db.acquire() as conn, conn.transaction():
        current = await conn.fetchrow("SELECT * FROM hypatia.users WHERE id=$1 FOR UPDATE", user["id"])
        if not current or current["password_hash"] != user["password_hash"]:
            raise HTTPException(401, "Please sign in again.")
        return await issue_session(conn, current, request, response)


@app.post("/account/register", dependencies=[Depends(web)])
async def register(form: Signup, request: Request, response: Response):
    throttle(request)
    username, name = form.username.strip(), form.name.strip()
    validate(username, name, form.password)
    if form.password != form.confirm:
        raise HTTPException(422, "Passwords do not match.")
    async with app.state.db.acquire() as conn, conn.transaction():
        if not await conn.fetchval(
            "DELETE FROM hypatia.invites WHERE code=$1 RETURNING code", form.invite.strip()
        ):
            raise HTTPException(400, "Invalid or already used invitation.")
        user = await conn.fetchrow(
            """INSERT INTO hypatia.users(id,username,name,password_hash)
            VALUES ($1,$2,$3,$4) RETURNING *""",
            str(uuid4()),
            username,
            name,
            await hash_password(form.password),
        )
        await conn.execute(
            "INSERT INTO hypatia.events(action,subject) VALUES ('register',$1)", user["id"]
        )
        return await issue_session(conn, user, request, response)


@app.post("/account/logout", dependencies=[Depends(web)])
async def logout(request: Request, response: Response):
    await app.state.db.execute(
        "DELETE FROM hypatia.sessions WHERE digest=$1",
        digest("session", request.cookies.get("hypatia", "")),
    )
    response.delete_cookie("hypatia")
    return {"ok": True}


@app.patch("/account/me")
async def edit(form: Edit, request: Request, response: Response, user=Depends(session)):
    throttle(request)
    username, name = form.username.strip(), form.name.strip()
    validate(username, name, form.password or None)
    if form.password != form.confirm:
        raise HTTPException(422, "Passwords do not match.")
    if not await matches(user["password_hash"], form.current_password):
        raise HTTPException(403, "Incorrect current password.")
    password = await hash_password(form.password) if form.password else user["password_hash"]
    async with app.state.db.acquire() as conn, conn.transaction():
        updated = await conn.fetchrow(
            """UPDATE hypatia.users SET username=$1,name=$2,password_hash=$3
            WHERE id=$4 AND password_hash=$5 RETURNING *""",
            username,
            name,
            password,
            user["id"],
            user["password_hash"],
        )
        if not updated:
            raise HTTPException(409, "Please sign in again.")
        if form.password:
            await conn.execute("DELETE FROM hypatia.sessions WHERE account=$1", user["id"])
            return await issue_session(conn, updated, request, response)
        return profile(updated)


@app.post("/account/token")
async def generate(user=Depends(session)):
    token = "hyp_" + secrets.token_urlsafe(32)
    await app.state.db.execute(
        """UPDATE hypatia.users SET token_hash=$1,token_hint=$2,
        token_created=now(), token_used=NULL WHERE id=$3""",
        digest("token", token),
        token[-6:],
        user["id"],
    )
    return {"token": token}


@app.delete("/account/token")
async def revoke(user=Depends(session)):
    await app.state.db.execute(
        """UPDATE hypatia.users SET token_hash=NULL,token_hint=NULL,
        token_created=NULL, token_used=NULL WHERE id=$1""",
        user["id"],
    )
    return {"ok": True}


@app.get("/account/admin", dependencies=[Depends(admin)])
async def overview():
    return {
        "users": [
            dict(u)
            for u in await app.state.db.fetch(
                "SELECT id,username,name,created FROM hypatia.users ORDER BY created"
            )
        ],
        "invites": [
            dict(i)
            for i in await app.state.db.fetch(
                "SELECT code,created FROM hypatia.invites ORDER BY created DESC"
            )
        ],
    }


@app.post("/account/admin/preview", dependencies=[Depends(admin)])
async def preview():
    while True:
        code = invites.generate()
        if not await app.state.db.fetchval(
            "SELECT 1 FROM hypatia.issued WHERE fingerprint=$1", digest("invite", code)
        ):
            break
    return {"code": code, "proof": digest("preview", code).hex()}


class Invite(BaseModel):
    code: str = Field(max_length=80)
    proof: str


@app.post("/account/admin/invites", dependencies=[Depends(admin)])
async def save_invite(form: Invite):
    if not hmac.compare_digest(digest("preview", form.code).hex().encode(), form.proof.encode()):
        raise HTTPException(400, "Generate a new preview.")
    async with app.state.db.acquire() as conn, conn.transaction():
        await conn.execute("INSERT INTO hypatia.issued VALUES ($1)", digest("invite", form.code))
        await conn.execute("INSERT INTO hypatia.invites(code) VALUES ($1)", form.code)
        await conn.execute("INSERT INTO hypatia.events(action) VALUES ('create invite')")
    return {"ok": True}


@app.delete("/account/admin/invites/{code}", dependencies=[Depends(admin)])
async def remove_invite(code: str):
    async with app.state.db.acquire() as conn, conn.transaction():
        await conn.execute("DELETE FROM hypatia.invites WHERE code=$1", code)
        await conn.execute("INSERT INTO hypatia.events(action) VALUES ('revoke invite')")
    return {"ok": True}


@app.delete("/account/admin/users/{uid}", dependencies=[Depends(admin)])
async def delete_user(uid: str):
    if uid == "owner":
        raise HTTPException(403, "Cannot delete the administrator.")
    if uid in active or uid in removing:
        raise HTTPException(409, "User is active. Retry when the request ends.")
    removing.add(uid)
    try:
        if not await app.state.db.fetchval("SELECT hypatia.remove_account($1)", uid):
            raise HTTPException(404, "User not found.")
    except asyncpg.LockNotAvailableError:
        raise HTTPException(409, "A run is still active. Retry shortly.")
    finally:
        removing.discard(uid)
    return {"ok": True}
