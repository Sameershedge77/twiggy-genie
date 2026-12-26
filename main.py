import asyncio, json, time, secrets, hashlib, sqlite3, re
from contextlib import asynccontextmanager, closing
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from commerce import (
    db,
    connect,
    uid,
    state,
    mcp,
    Profile,
    Result,
    search_restaurants,
    get_menu,
    view_cart,
    add_to_cart,
    preview_order,
    place_order,
    track_order,
    cancel_order,
    status,
)
from agent import plan
from languages import localized
from commerce import allowed, dishes
from typing import Literal

remote = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    from receipts import worker

    async with mcp.session_manager.run():
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


app = FastAPI(title="Twiggy Commerce", lifespan=lifespan)


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


@app.middleware("http")
async def auth(request: Request, next):
    path = request.url.path
    if path.startswith(("/mcp", "/api")) and path not in (
        "/api/eval/token",
        "/api/login",
        "/api/signup",
    ):
        kind, _, token = request.headers.get("authorization", "").partition(" ")
        with closing(connect()) as c:
            row = c.execute(
                "SELECT user FROM sessions WHERE hash=? AND expires>?",
                (digest(token), time.time()),
            ).fetchone()
        if kind.lower() != "bearer" or not row:
            return JSONResponse(
                {"error": "Login required"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
        uid.set(row[0])
    response = await next(request)
    response.headers["Cache-Control"] = (
        "no-store" if path.startswith(("/api", "/mcp")) else "no-cache"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    )
    return response


def session(c, user):
    token = secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (digest(token), user, time.time() + 86400 * 7),
    )
    return {"token": token}


def create(p, email=None, password=None):
    with closing(connect()) as c, c:
        try:
            user = c.execute(
                "INSERT INTO users(email,password,state) VALUES(?,?,?)",
                (
                    email,
                    password,
                    json.dumps(dict(profile=p.model_dump(), cart={}, orders={})),
                ),
            ).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Email already registered.")
        return session(c, user)


class Login(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=128)


def password_hash(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt.encode(), n=16384, r=8, p=1
    ).hex()


@app.post("/api/signup")
def signup(body: Login):
    salt = secrets.token_hex(16)
    return create(
        Profile(), body.email.lower(), salt + ":" + password_hash(body.password, salt)
    )


@app.post("/api/login")
def login(body: Login):
    with closing(connect()) as c, c:
        r = c.execute(
            "SELECT id,password FROM users WHERE email=?", (body.email.lower(),)
        ).fetchone()
        if r:
            salt, h = r[1].split(":")
            if secrets.compare_digest(h, password_hash(body.password, salt)):
                return session(c, r[0])
    raise HTTPException(401, "Incorrect email or password.")


@app.post("/api/logout")
def logout(request: Request):
    with closing(connect()) as c, c:
        c.execute(
            "DELETE FROM sessions WHERE hash=?",
            (digest(request.headers["authorization"].split(" ", 1)[1]),),
        )
    return {"ok": True}


@app.post("/api/eval/token")
def fresh(body: Profile):
    return create(body)


@app.get("/api/me")
def me():
    with state() as s:
        return {
            "profile": s["profile"],
            "payment": s.get("payment", "Cash on delivery"),
            "orders": [
                {**o["receipt"], "status": status(o)}
                for o in reversed(s["orders"].values())
            ],
        }


@app.put("/api/profile")
def update(body: Profile):
    with state(True) as s:
        s.pop("delivery_edit", None)
        s.pop("saved", None)
        s.update(
            profile=body.model_dump(),
            cart={
                i: q
                for i, q in s["cart"].items()
                if allowed(dishes[i], body.diet, body.allergens)
            },
            preview=None,
            chat_id=None,
            choices=[],
            filters={},
        )
    return body


class Payment(BaseModel):
    method: Literal["Cash on delivery", "UPI / online", "Card"]


@app.put("/api/payment")
def payment(body: Payment):
    with state(True) as s:
        s.update(payment=body.method, preview=None, chat_id=None)
    return body


for fn in [
    search_restaurants,
    get_menu,
    add_to_cart,
    view_cart,
    preview_order,
    place_order,
    track_order,
    cancel_order,
]:
    app.post("/api/" + fn.__name__)(fn)


@app.post("/api/new-chat")
def reset():
    with state(True) as s:
        s.pop("delivery_edit", None)
        s.update(chat_id=None, preview=None, choices=[], filters={})
    return {"ok": True}


@app.get("/api/events")
async def events():
    async def stream():
        last = ""
        while True:
            o = track_order()
            key = (o.order_id, o.status, o.order_label)
            if key != last and o.ok:
                yield "data: " + json.dumps(key) + "\n\n"
            else:
                yield ": ping\n\n"
            last = key
            await asyncio.sleep(3)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


class Chat(BaseModel):
    text: str = Field(min_length=1, max_length=800)


locks = [asyncio.Lock() for _ in range(128)]


@app.post("/api/chat")
async def chat(body: Chat):
    async def stream():
        q = asyncio.Queue()

        async def call(name, **args):
            start = time.perf_counter()
            _, data = await mcp.call_tool(name, args)
            result = Result.model_validate(data)
            await q.put(
                dict(
                    tool=name,
                    ms=round(1000 * (time.perf_counter() - start), 1),
                    ok=result.ok,
                )
            )
            return result

        async def run():
            try:
                async with locks[uid.get() % 128]:
                    with state() as s:
                        language = s["profile"].get("language", "en")
                    kind, message = await plan(body.text, call)
                    message = localized(kind, message, language)
                for word in re.findall(r"\S+\s*", message):
                    await q.put(dict(delta=word))
                    await asyncio.sleep(0.012)
                with state() as current:
                    count = len(current.get("choices", [])) if kind == "choices" else 0
                await q.put(dict(done=kind, count=count))
            except Exception:
                import logging

                logging.exception("Agent failed")
                await q.put(
                    dict(
                        delta="I couldn't complete that. Check your cart.", done="error"
                    )
                )

        task = asyncio.create_task(run())
        try:
            while True:
                row = await q.get()
                yield json.dumps(row) + "\n"
                if "done" in row:
                    break
        finally:
            task.cancel()

    return StreamingResponse(
        stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


@app.get("/")
def home():
    return FileResponse("static/index.html")


app.mount("/static", StaticFiles(directory="static"))
app.mount("/", remote)
