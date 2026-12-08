"""Real health checks. Nothing is faked: unknown stays unknown."""
import json
import time
import urllib.request

from .config import CHROMA_PATH, OLLAMA_MODEL_HINT, OLLAMA_URL
from .pipeline import adapter


def _ollama():
    t0 = time.time()
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2) as r:
            models = [m.get("name", "") for m in json.load(r).get("models", [])]
        return models, int((time.time() - t0) * 1000), None
    except Exception as e:
        return None, None, str(e)[:120]


def check():
    models, ms, err = _ollama()
    out = {}
    if models is None:
        out["c_run"] = {"state": "down", "detail": f"Ollama not reachable at {OLLAMA_URL}"}
        out["c_llm"] = {"state": "down", "detail": "Needs Ollama"}
    else:
        out["c_run"] = {"state": "ok", "detail": f"{ms} ms"}
        hit = [m for m in models if OLLAMA_MODEL_HINT in m]
        out["c_llm"] = {"state": "ok", "detail": hit[0]} if hit else {"state": "down", "detail": f"No '{OLLAMA_MODEL_HINT}' model installed"}
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        names = [c.name if hasattr(c, "name") else str(c) for c in client.list_collections()]
        out["c_vec"] = {"state": "ok", "detail": f"{len(names)} collection(s)"}
    except Exception as e:
        out["c_vec"] = {"state": "down", "detail": str(e)[:120]}
    try:
        ef = adapter().embedding_function()
        out["c_emb"] = {"state": "ok", "detail": "Configured: " + type(ef).__name__} if ef is not None else {"state": "unknown", "detail": "Set embedding_function() in rag_adapter.py"}
    except Exception as e:
        out["c_emb"] = {"state": "down", "detail": str(e)[:120]}
    try:
        import langchain  # noqa: F401
        out["c_fw"] = {"state": "ok", "detail": "langchain " + getattr(langchain, "__version__", "")}
    except Exception:
        out["c_fw"] = {"state": "unknown", "detail": "langchain not installed in this environment"}
    out["c_dep"] = {"state": "ok", "detail": "VYRA server running"}
    return out
