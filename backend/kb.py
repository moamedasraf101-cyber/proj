"""Knowledge Base ingestion into ChromaDB. Runs in a background thread.

CSV support: every row becomes ONE chunk ("Question: ... Answer: ..."), so a Q&A pair is never split.
For Bitext-style files the columns instruction/response are used; any other CSV falls back to "column: value".
Env: VYRA_CSV_MAX_ROWS (default 1500, 0 = no limit). Embedding every row is slow on a local machine.
"""
import csv
import os
import threading
import time
from pathlib import Path

from . import db, tracking
from .config import CHROMA_COLLECTION, CHROMA_PATH, UPLOAD_DIR
from .pipeline import adapter

ALLOWED = {".pdf", ".txt", ".md", ".docx", ".csv"}
CHUNK, OVERLAP = 800, 120
CSV_MAX_ROWS = int(os.environ.get("VYRA_CSV_MAX_ROWS", "1500"))
BATCH = 100
tracking.register_params(chunk_size=CHUNK, chunk_overlap=OVERLAP)


_col_lock = threading.Lock()
_col = None


def collection():
    """One shared client and collection. Creation is locked: concurrent first uploads must not race."""
    global _col
    with _col_lock:
        if _col is None:
            import chromadb
            client = chromadb.PersistentClient(path=str(CHROMA_PATH))
            ef = adapter().embedding_function()
            kw = {"embedding_function": ef} if ef is not None else {}
            _col = client.get_or_create_collection(CHROMA_COLLECTION, **kw)
        return _col


def extract(path: Path):
    """Return a list of (page_or_None, text)."""
    ext = path.suffix.lower()
    if ext in (".txt", ".md"):
        return [(None, path.read_text(encoding="utf-8", errors="ignore"))]
    if ext == ".pdf":
        from pypdf import PdfReader
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(PdfReader(str(path)).pages)]
    if ext == ".docx":
        from docx import Document
        return [(None, "\n".join(p.text for p in Document(str(path)).paragraphs))]
    raise ValueError("Unsupported file type")


def chunks(pages):
    for page, text in pages:
        text = " ".join(text.split())
        i = 0
        while i < len(text):
            yield page, text[i:i + CHUNK]
            i += CHUNK - OVERLAP


def csv_rows(path: Path):
    """One (None, text) item per CSV row. If the file has more than CSV_MAX_ROWS rows, rows are sampled
    EVENLY across the whole file (not just the first N), so every topic in a sorted dataset is covered."""
    csv.field_size_limit(10 ** 7)
    with open(path, newline="", encoding="utf-8-sig", errors="ignore") as f:
        rd = csv.DictReader(f)
        cols = {(c or "").strip().lower(): c for c in (rd.fieldnames or [])}
        rows = list(rd)
    if CSV_MAX_ROWS and len(rows) > CSV_MAX_ROWS:
        step = len(rows) / CSV_MAX_ROWS
        rows = [rows[int(i * step)] for i in range(CSV_MAX_ROWS)]
    q = cols.get("instruction") or cols.get("question") or cols.get("prompt")
    a = cols.get("response") or cols.get("answer")
    cat, intent = cols.get("category"), cols.get("intent")
    out = []
    for row in rows:
        if q and a:
            qt, at = (row.get(q) or "").strip(), (row.get(a) or "").strip()
            if not qt and not at:
                continue
            head = " / ".join(x for x in [(row.get(cat) or "").strip() if cat else "",
                                          (row.get(intent) or "").strip() if intent else ""] if x)
            text = (f"[{head}]\n" if head else "") + f"Question: {qt}\nAnswer: {at}"
        else:
            text = "\n".join(f"{k}: {(v or '').strip()}" for k, v in row.items() if k and (v or "").strip())
        if text.strip():
            out.append((None, text[:2000]))
    return out


def _where(uid, name=None):
    w = [{"user_id": uid}]
    if name is not None:
        w.append({"doc": name})
    return {"$and": w}


def _ingest(uid: int, path: Path, name: str):
    t0 = time.time()
    n_chunks, err = 0, None
    try:
        col = collection()
        col.delete(where=_where(uid, name))
        if path.suffix.lower() == ".csv":
            items = csv_rows(path)
        else:
            items = [(p, t) for p, t in chunks(extract(path)) if t.strip()]
        if not items:
            raise ValueError("No extractable text in this file")
        ids = [f"{uid}::{name}::{i}" for i in range(len(items))]
        metas = [{"doc": name, "user_id": uid, **({"page": p} if p is not None else {})} for p, _ in items]
        docs = [t for _, t in items]
        for i in range(0, len(items), BATCH):  # batches: one huge add() can exceed Chroma / Ollama limits
            col.add(ids=ids[i:i + BATCH], documents=docs[i:i + BATCH], metadatas=metas[i:i + BATCH])
        db.upsert_document(uid, name, path.suffix[1:], path.stat().st_size, "ready", len(items))
        n_chunks = len(items)
    except Exception as e:
        err = e
        db.upsert_document(uid, name, path.suffix[1:], path.stat().st_size if path.exists() else 0, "failed", 0, str(e)[:300])
    finally:
        try:
            tracking.log_ingest(uid=uid, name=name, file_type=path.suffix[1:],
                                file_bytes=path.stat().st_size if path.exists() else 0,
                                n_chunks=n_chunks, ingest_ms=int((time.time() - t0) * 1000),
                                chunk_size=CHUNK, chunk_overlap=OVERLAP, error=err)
        except Exception:
            pass


def add(uid: int, filename: str, data: bytes):
    name = Path(filename).name
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError(f"Unsupported file type {ext or '(none)'}. Allowed: PDF, TXT, MD, DOCX, CSV")
    udir = UPLOAD_DIR / str(uid)
    udir.mkdir(parents=True, exist_ok=True)
    path = udir / name
    path.write_bytes(data)
    db.upsert_document(uid, name, ext[1:], len(data), "processing")
    threading.Thread(target=_ingest, args=(uid, path, name), daemon=True).start()
    return name


def remove(uid: int, name: str):
    name = Path(name).name
    try:
        collection().delete(where=_where(uid, name))
    except Exception:
        pass
    (UPLOAD_DIR / str(uid) / name).unlink(missing_ok=True)
    db.delete_document(uid, name)
