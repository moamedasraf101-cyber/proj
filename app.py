"""VYRA AI: Gradio app. Run:  python app.py   then open http://127.0.0.1:7860

Gradio Blocks hosts the interface. The interface (HTML/CSS/JS in ./web) is served
by the same server and talks to /api/* routes that call the backend package.
"""
import hashlib
import hmac
import os
import re
import secrets
import time

import gradio as gr
import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import db, kb, pipeline, status
from backend.config import DATA_DIR, WEB_DIR

db.init()
api = FastAPI(title="VYRA AI")

# ---- accounts: register / sign in. On by default. Set VYRA_AUTH=off to disable. ----
AUTH_ON = os.environ.get("VYRA_AUTH", "on").lower() not in ("off", "0", "false", "no")
_KEY_FILE = DATA_DIR / "session.key"
if not _KEY_FILE.exists():
    _KEY_FILE.write_text(secrets.token_hex(32))
_KEY = _KEY_FILE.read_text().strip().encode()
COOKIE = "vyra_session"
SESSION_SECONDS = 7 * 86400


def _sign(msg: str) -> str:
    return hmac.new(_KEY, msg.encode(), hashlib.sha256).hexdigest()


def _token(uid: int) -> str:
    msg = f"{uid}.{int(time.time()) + SESSION_SECONDS}"
    return f"{msg}.{_sign(msg)}"


def _user_id(tok):
    try:
        uid, exp, sig = (tok or "").split(".", 2)
        if int(exp) > time.time() and hmac.compare_digest(sig, _sign(f"{uid}.{exp}")):
            return int(uid)
    except Exception:
        pass
    return None


def _current_user(cookies):
    uid = _user_id(cookies.get(COOKIE))
    return db.get_user(uid) if uid else None


def _uid(cookies) -> int:
    """Account id of the caller. 0 is the single local user when accounts are off."""
    if not AUTH_ON:
        return 0
    u = _current_user(cookies)
    return u["id"] if u else -1


def _authed(cookies) -> bool:
    return (not AUTH_ON) or _current_user(cookies) is not None


@api.middleware("http")
async def guard(request: Request, call_next):
    p = request.url.path
    if p.startswith("/api/") and p not in ("/api/health", "/api/login", "/api/register", "/api/logout") and not _authed(request.cookies):
        return JSONResponse({"detail": "Sign in required"}, status_code=401)
    return await call_next(request)


class LoginIn(BaseModel):
    email: str
    password: str


class RegisterIn(LoginIn):
    name: str


def _pub(u):
    return {"name": u["name"], "email": u["email"]} if u else None


@api.post("/api/register")
def register(body: RegisterIn, response: Response):
    name, email = body.name.strip(), body.email.strip().lower()
    if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "invalid_input")
    if len(body.password) < 8:
        raise HTTPException(400, "weak_password")
    u = db.create_user(name, email, body.password)
    if not u:
        raise HTTPException(409, "email_taken")
    response.set_cookie(COOKIE, _token(u["id"]), max_age=SESSION_SECONDS, httponly=True, samesite="lax")
    return {"ok": True, "user": _pub(u)}


@api.post("/api/login")
def login(body: LoginIn, response: Response):
    u = db.check_user(body.email.strip().lower(), body.password)
    if not u:
        time.sleep(0.6)
        raise HTTPException(401, "wrong_credentials")
    response.set_cookie(COOKIE, _token(u["id"]), max_age=SESSION_SECONDS, httponly=True, samesite="lax")
    return {"ok": True, "user": _pub(u)}


@api.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


class ChatIn(BaseModel):
    question: str
    lang: str = "en"
    conversation_id: int | None = None


@api.get("/api/health")
def health(request: Request):
    return {"mode": "live" if pipeline.is_live() else "demo", "auth_required": AUTH_ON, "authed": _authed(request.cookies), "user": _pub(_current_user(request.cookies)) if AUTH_ON else None}


@api.get("/api/state")
def state(request: Request):
    uid = _uid(request.cookies)
    s = db.stats(uid)
    s["conversations"] = db.list_conversations(uid)
    s["kb"] = db.list_documents(uid)
    return s


@api.post("/api/chat")
def chat(body: ChatIn, request: Request):
    try:
        return pipeline.ask(body.question, body.lang, body.conversation_id, _uid(request.cookies))
    except LookupError as e:
        raise HTTPException(404, str(e))
    except pipeline.NotConnected as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        raise HTTPException(500, f"Pipeline error: {e}")


@api.get("/api/conversations/{cid}")
def conversation(cid: int, request: Request):
    msgs = db.get_conversation(cid, _uid(request.cookies))
    if msgs is None:
        raise HTTPException(404, "Conversation not found")
    return {"messages": msgs}


@api.delete("/api/conversations/{cid}")
def conversation_delete(cid: int, request: Request):
    if not db.delete_conversation(cid, _uid(request.cookies)):
        raise HTTPException(404, "Conversation not found")
    return {"ok": True}


@api.post("/api/kb/upload")
async def kb_upload(request: Request, file: UploadFile = File(...)):
    try:
        name = kb.add(_uid(request.cookies), file.filename or "file", await file.read())
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"name": name}


@api.delete("/api/kb/{name}")
def kb_delete(name: str, request: Request):
    kb.remove(_uid(request.cookies), name)
    return {"ok": True}


@api.get("/api/status")
def system_status():
    return status.check()


def ask_fn(question: str, lang: str = "en", conversation_id: int = 0, request: gr.Request = None):
    """Same pipeline function, exposed through Gradio's own API as /ask."""
    if not _authed(request.cookies if request is not None else {}):
        raise gr.Error("Sign in required")
    return pipeline.ask(question, lang, conversation_id or None, _uid(request.cookies if request is not None else {}))


CSS = """
html,body,.gradio-container{margin:0!important;padding:0!important;max-width:none!important;background:#070b18!important}
html,body{overflow:hidden!important;height:100%}
footer,.built-with,#component-0>.prose{display:none!important}
.main,.wrap,.app{padding:0!important;max-width:none!important}
#vyra-frame{position:fixed;inset:0;width:100vw;height:100vh;border:0;display:block;z-index:10}
"""

with gr.Blocks(title="VYRA AI", fill_height=True, fill_width=True) as demo:
    gr.HTML('<style>' + CSS + '</style><iframe id="vyra-frame" src="/ui/index.html" title="VYRA AI"></iframe>', padding=False)
    gr.api(ask_fn, api_name="ask")

api.mount("/ui", StaticFiles(directory=str(WEB_DIR), html=True), name="ui")
app = gr.mount_gradio_app(api, demo, path="/")

if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "7860")))
