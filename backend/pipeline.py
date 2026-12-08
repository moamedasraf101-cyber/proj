"""One function the chat calls. Wraps your RAG adapter and logs to SQLite."""
import importlib
import time

from . import db, tracking
from .config import ADAPTER_MODULE


def adapter():
    return importlib.import_module(ADAPTER_MODULE)


def is_live() -> bool:
    try:
        return bool(adapter().is_configured())
    except Exception:
        return False


class NotConnected(Exception):
    pass


def _normalize(res):
    if not isinstance(res, dict) or not isinstance(res.get("answer"), str):
        raise ValueError("run_rag must return a dict with an 'answer' string")
    src = []
    for s in res.get("sources") or []:
        sc = s.get("score")
        pg = s.get("page")
        src.append({"doc": str(s.get("doc", "")), "page": pg if isinstance(pg, int) else None,
                    "excerpt": str(s.get("excerpt", "")), "score": float(sc) if sc is not None else None})
    return res["answer"], src


def _track(**kw):
    """Queue a record for MLflow. Non-blocking by design (see tracking.py); never raises."""
    try:
        tracking.log_chat(adapter_name=ADAPTER_MODULE, **kw)
    except Exception:
        pass


def ask(question: str, lang: str = "en", conversation_id=None, uid: int = 0) -> dict:
    question = (question or "").strip()
    if not question:
        raise ValueError("Empty question")
    if not is_live():
        raise NotConnected("The RAG pipeline is not connected. Edit backend/rag_adapter.py.")
    if conversation_id and not db.owns_conversation(uid, conversation_id):
        raise LookupError("Conversation not found")
    cid = conversation_id or db.create_conversation(question, lang, uid)
    hist = db.history(cid)
    db.add_message(cid, "user", question)
    t0 = time.time()
    try:
        answer, sources = _normalize(adapter().run_rag(question, lang, hist, uid))
    except Exception as e:  # logged, then re-raised to the UI
        ms = int((time.time() - t0) * 1000)
        db.add_message(cid, "assistant", f"Error: {e}", [], ms, error=True)
        _track(uid=uid, conversation_id=cid, question=question, lang=lang, history=hist,
               answer="", sources=[], latency_ms=ms, error=e)
        raise
    ms = int((time.time() - t0) * 1000)
    db.add_message(cid, "assistant", answer, sources, ms)
    _track(uid=uid, conversation_id=cid, question=question, lang=lang, history=hist,
           answer=answer, sources=sources, latency_ms=ms)
    return {"answer": answer, "sources": sources, "conversation_id": cid, "latency_ms": ms}
