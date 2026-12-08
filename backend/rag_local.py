"""Self-contained RAG adapter for VYRA: files uploaded in the UI -> ChromaDB -> Ollama answers.

Put this file in backend/ and start the app with:

    set VYRA_ADAPTER=backend.rag_local        (CMD)     |   $env:VYRA_ADAPTER="backend.rag_local"   (PowerShell)
    python app.py

Optional environment variables:
    OLLAMA_URL         default http://localhost:11434
    VYRA_LLM_MODEL     chat model name, default = VYRA_LLM_HINT or llama3
    VYRA_EMBED_MODEL   embedding model, default bge-m3
    VYRA_TOP_K         passages retrieved, default 4
    VYRA_REL_SCORE     keep only passages scoring >= this fraction of the best one, default 0.8
    VYRA_MIN_SCORE     absolute minimum score (0..1) to keep a passage, default 0 (off). Tune it by looking
                       at the scores the UI shows for off-topic questions.
    VYRA_LLM_TIMEOUT   seconds, default 180

Embeddings must match between ingest and search: if you change VYRA_EMBED_MODEL, delete data/chroma and re-upload.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from chromadb import Documents, EmbeddingFunction, Embeddings

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
LLM_MODEL = os.environ.get("VYRA_LLM_MODEL") or os.environ.get("VYRA_LLM_HINT") or "llama3"
EMBED_MODEL = os.environ.get("VYRA_EMBED_MODEL", "bge-m3")
TOP_K = int(os.environ.get("VYRA_TOP_K", "4"))
REL_SCORE = float(os.environ.get("VYRA_REL_SCORE", "0.8"))
MIN_SCORE = float(os.environ.get("VYRA_MIN_SCORE", "0"))
TIMEOUT = float(os.environ.get("VYRA_LLM_TIMEOUT", "180"))


def _post(path: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        OLLAMA_URL + path, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Ollama HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Cannot reach Ollama at {OLLAMA_URL}: {e.reason}")


class OllamaEF(EmbeddingFunction):
    """Chroma embedding function backed by Ollama (used for BOTH ingest and search)."""

    def __init__(self):
        pass

    def __call__(self, input: Documents) -> Embeddings:
        docs, out = list(input), []
        for i in range(0, len(docs), 32):
            data = _post("/api/embed", {"model": EMBED_MODEL, "input": docs[i:i + 32]}, 120)
            out.extend(data["embeddings"])
        return out

    @staticmethod
    def name():
        return "vyra-ollama-embed"

    def get_config(self):
        return {}

    @staticmethod
    def build_from_config(config):
        return OllamaEF()


_ok_until = 0.0


def is_configured() -> bool:
    """Live mode = Ollama reachable. Cached for 10 seconds."""
    global _ok_until
    if time.time() < _ok_until:
        return True
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=2):
            _ok_until = time.time() + 10
            return True
    except Exception:
        return False


def embedding_function():
    return OllamaEF()


# ---------------------------------------------------------------------------
# Small talk: greetings / thanks are answered directly, WITHOUT searching the knowledge base.
# (Retrieval always returns the "closest" rows, even for "hello", and the LLM then pastes them.)
# ---------------------------------------------------------------------------
_GREET = {"hi", "hello", "hey", "hola", "مرحبا", "مرحبًا", "اهلا", "أهلا", "أهلاً", "اهلاً", "هلا", "هاي",
          "السلام", "سلام", "صباح", "مساء", "ازيك", "إزيك", "ازيكم", "اهلين", "أهلين"}
_THANKS = {"thanks", "thank", "thx", "شكرا", "شكراً", "تسلم", "ميرسي", "متشكر"}
_FILLER = {"عليكم", "ورحمة", "الله", "وبركاته", "وعليكم", "كيف", "حالك", "حالكم", "كل", "خير", "يا", "بوت", "فيرا",
           "الخير", "النور", "how", "are", "you", "there", "good", "morning", "evening", "afternoon", "a", "lot",
           "very", "much", "so", "bot", "vyra", "u", "again", "بالخير", "جزيلا", "جزيلاً", "كتير", "جدا", "جداً"}

_SMALLTALK = {
    "greet": {"ar": "أهلًا بك! أنا مساعد VYRA. اسألني عن أي شيء في مستنداتك وسأجيبك من قاعدة المعرفة.",
              "en": "Hello! I'm the VYRA assistant. Ask me anything about the documents in your knowledge base."},
    "thanks": {"ar": "العفو! أنا هنا لو احتجت أي مساعدة أخرى.",
               "en": "You're welcome! I'm here if you need anything else."},
}


def _smalltalk_kind(q: str):
    toks = re.findall(r"\w+", q.lower())
    if not toks or len(toks) > 6 or not all(t in _GREET | _THANKS | _FILLER for t in toks):
        return None
    if any(t in _THANKS for t in toks):
        return "thanks"
    return "greet" if any(t in _GREET for t in toks) else None


_NO_DATA = {
    "ar": "لا توجد معلومات كافية في قاعدة المعرفة للإجابة عن هذا السؤال. ارفع الملفات المتعلقة به من صفحة قاعدة المعرفة.",
    "en": "The knowledge base has no information to answer this question. Upload the relevant documents first.",
}
_NOT_FOUND = {
    "ar": "لم أجد في قاعدة المعرفة ما يجيب عن هذا السؤال.",
    "en": "I could not find an answer to this question in the knowledge base.",
}

_PLACEHOLDER = re.compile(r"\{\{\s*([^}]*?)\s*\}\}")
_JUNK_SCRIPTS = re.compile(r"[\u0370-\u03FF\u0400-\u04FF\u3040-\u30FF\u4E00-\u9FFF]")  # Greek, Cyrillic, Japanese, Chinese


def run_rag(question: str, lang: str, history: list, user_id: int = 0) -> dict:
    kind = _smalltalk_kind(question)
    if kind:
        return {"answer": _SMALLTALK[kind].get(lang, _SMALLTALK[kind]["en"]), "sources": []}

    from . import kb  # lazy import: kb imports pipeline, which imports this module

    col = kb.collection()
    r = col.query(query_texts=[question], n_results=TOP_K, where={"user_id": user_id})
    docs = (r.get("documents") or [[]])[0]
    if not docs:
        return {"answer": _NO_DATA.get(lang, _NO_DATA["en"]), "sources": []}
    metas, dists = r["metadatas"][0], r["distances"][0]

    sources = [{"doc": m.get("doc", ""), "page": m.get("page"), "excerpt": d, "score": round(1 / (1 + dist), 3)}
               for d, m, dist in zip(docs, metas, dists)]
    best = max(s["score"] for s in sources)
    # keep only passages close to the best one (drops off-topic extras that make the LLM mix answers)
    sources = [s for s in sources if s["score"] >= best * REL_SCORE and s["score"] >= MIN_SCORE]
    if not sources:
        return {"answer": _NOT_FOUND.get(lang, _NOT_FOUND["en"]), "sources": []}

    context = "\n\n".join(
        f"[{i}] ({s['doc']}{', p.' + str(s['page']) if s['page'] else ''})\n{_PLACEHOLDER.sub(r'[\1]', s['excerpt'])}"
        for i, s in enumerate(sources, start=1))
    reply_lang = "Arabic" if lang == "ar" else "English"
    extra = ("Write clear Modern Standard Arabic using Arabic letters only (product or technical names may stay in "
             "English). Never use Greek, Cyrillic or Chinese characters. " if lang == "ar" else "")
    system = (
        "You are a customer-support assistant. Use ONLY the context passages below. "
        "Answer the user's question with the single most relevant passage. Do NOT combine unrelated passages "
        "and do NOT answer things the user did not ask. "
        "If no passage answers the question, say you do not have that information. "
        "Keep [placeholders] such as [Order Number] as they are, or tell the user to enter that information; never invent values. "
        f"Reply in {reply_lang}. {extra}Be concise: 2 to 4 sentences. "
        "Never mention 'context' or 'passages'.\n\nContext:\n" + context)
    messages = [{"role": "system", "content": system}] + list(history or [])[-6:] + [
        {"role": "user", "content": question}]

    data = _post("/api/chat", {"model": LLM_MODEL, "messages": messages, "stream": False,
                               "options": {"temperature": 0.1}}, TIMEOUT)
    answer = (data.get("message") or {}).get("content", "").strip()
    if lang == "ar":
        answer = _JUNK_SCRIPTS.sub("", answer)
    if not answer:
        raise RuntimeError(f"Ollama returned an empty answer. Is the model '{LLM_MODEL}' installed?")
    return {"answer": answer, "sources": sources}
