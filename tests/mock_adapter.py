"""TEST ONLY adapter. Used by tests/run_ui_tests.py to exercise the live plumbing
(SQLite logging, KB ingest, retrieval from Chroma) without Ollama.
It is NOT a RAG pipeline: the 'answer' just quotes the best retrieved passage."""
import hashlib
import re

import chromadb
from chromadb import Documents, EmbeddingFunction, Embeddings

from backend.config import CHROMA_COLLECTION, CHROMA_PATH


class HashEF(EmbeddingFunction):
    def __init__(self):
        pass

    def __call__(self, input: Documents) -> Embeddings:
        out = []
        for d in input:
            v = [0.0] * 128
            for w in re.findall(r"\w+", d.lower()):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 128] += 1.0
            n = sum(x * x for x in v) ** 0.5 or 1.0
            out.append([x / n for x in v])
        return out

    @staticmethod
    def name():
        return "vyra-test-hash"

    def get_config(self):
        return {}

    @staticmethod
    def build_from_config(config):
        return HashEF()


def is_configured():
    return True


def embedding_function():
    return HashEF()


def run_rag(question, lang, history, user_id=0):
    if "boom" in question:
        raise RuntimeError("simulated pipeline failure")
    col = chromadb.PersistentClient(path=str(CHROMA_PATH)).get_or_create_collection(CHROMA_COLLECTION, embedding_function=HashEF())
    r = col.query(query_texts=[question], n_results=2, where={"user_id": user_id})
    if not r["documents"] or not r["documents"][0]:
        return {"answer": "[TEST ADAPTER] The knowledge base is empty.", "sources": []}
    src = [{"doc": m["doc"], "page": m.get("page"), "excerpt": d, "score": round(1 / (1 + dist), 3)}
           for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])]
    return {"answer": "[TEST ADAPTER] Best passage: " + src[0]["excerpt"][:160], "sources": src}
