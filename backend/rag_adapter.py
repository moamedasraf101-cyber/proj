"""Connects VYRA to the team's RAG service (a FastAPI app) over HTTP.

Set these environment variables, then start app.py. With VYRA_RAG_URL unset, VYRA stays in DEMO mode.

    VYRA_RAG_URL        base URL, e.g. http://192.168.1.20:8000        (required to go live)
    VYRA_RAG_PATH       endpoint path, default /chat
    VYRA_RAG_API_KEY    optional. Sent as header "Authorization: Bearer <key>"
    VYRA_RAG_KEY_HEADER optional. Use another header name for the key, e.g. X-API-Key (key is sent as is)
    VYRA_RAG_TIMEOUT    seconds to wait for an answer, default 120 (LLM answers can be slow)

Windows PowerShell example:
    $env:VYRA_RAG_URL="http://localhost:8000"; $env:VYRA_RAG_PATH="/chat"; python app.py

Only two functions below are specific to the team's API: build_request() and parse_response().
Edit those two when you know the real JSON format. Everything else can stay as it is.
"""
import json
import os
import urllib.error
import urllib.request

BASE_URL = os.environ.get("VYRA_RAG_URL", "").strip().rstrip("/")
PATH = "/" + os.environ.get("VYRA_RAG_PATH", "/chat").strip().lstrip("/")
API_KEY = os.environ.get("VYRA_RAG_API_KEY", "").strip()
KEY_HEADER = os.environ.get("VYRA_RAG_KEY_HEADER", "").strip()
TIMEOUT = float(os.environ.get("VYRA_RAG_TIMEOUT", "120"))


# ---------------------------------------------------------------------------
# 1) REQUEST MAPPING. Change this to the JSON your RAG endpoint expects.
#    question: str, lang: "ar" | "en", history: [{"role": "user"|"assistant", "content": str}],
#    user_id: int (the signed-in VYRA account; 0 when accounts are off)
# ---------------------------------------------------------------------------
def build_request(question: str, lang: str, history: list, user_id: int) -> dict:
    return {
        "question": question,
        "lang": lang,
        "history": history,
        "user_id": user_id,
    }


# ---------------------------------------------------------------------------
# 2) RESPONSE MAPPING. Change this to match what your RAG endpoint returns.
#    Must return: {"answer": str, "sources": [{"doc": str, "page": int|None, "excerpt": str, "score": float|None}]}
#    The defaults below accept common names (answer/response/result, sources/documents/contexts).
# ---------------------------------------------------------------------------
def parse_response(data: dict) -> dict:
    answer = data.get("answer") or data.get("response") or data.get("result") or data.get("output") or ""
    raw = data.get("sources") or data.get("documents") or data.get("contexts") or data.get("source_documents") or []
    sources = []
    for s in raw:
        if isinstance(s, str):
            sources.append({"doc": s, "page": None, "excerpt": "", "score": None})
            continue
        meta = s.get("metadata") or {}
        sources.append({
            "doc": s.get("doc") or s.get("source") or s.get("file") or s.get("filename") or meta.get("doc") or meta.get("source") or "",
            "page": s.get("page") if s.get("page") is not None else meta.get("page"),
            "excerpt": s.get("excerpt") or s.get("text") or s.get("content") or s.get("page_content") or "",
            "score": s.get("score"),
        })
    return {"answer": str(answer), "sources": sources}


# ---------------------------------------------------------------------------
# Plumbing. No need to edit below.
# ---------------------------------------------------------------------------
def is_configured() -> bool:
    return bool(BASE_URL)


def run_rag(question: str, lang: str, history: list, user_id: int = 0) -> dict:
    if not BASE_URL:
        raise RuntimeError("VYRA_RAG_URL is not set")
    body = json.dumps(build_request(question, lang, history, user_id)).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if API_KEY:
        if KEY_HEADER:
            headers[KEY_HEADER] = API_KEY
        else:
            headers["Authorization"] = "Bearer " + API_KEY
    req = urllib.request.Request(BASE_URL + PATH, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:200]
        raise RuntimeError(f"RAG service returned HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Cannot reach the RAG service at {BASE_URL}: {e.reason}")
    except TimeoutError:
        raise RuntimeError(f"RAG service did not answer within {TIMEOUT:.0f} seconds")
    except ValueError:
        raise RuntimeError("RAG service did not return JSON")
    if not isinstance(data, dict):
        raise RuntimeError("RAG service returned unexpected JSON (expected an object)")
    out = parse_response(data)
    if not out["answer"]:
        raise RuntimeError("RAG service response had no answer text. Check parse_response() in backend/rag_adapter.py")
    return out


def embedding_function():
    """The team's service owns embeddings. Returning None makes VYRA's own Knowledge Base uploads
    use Chroma's default embeddings, which are NOT shared with the RAG service (see README)."""
    return None
