"""Pure metric functions for offline RAG evaluation. No MLflow, no network: easy to test.

Everything works for Arabic and English (tokens are Unicode word characters, case-folded)."""
import re
import unicodedata
from collections import Counter

from backend.tracking import percentile  # noqa: F401  (re-exported)

_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")


def normalize(text: str) -> str:
    """Casefold, strip Arabic diacritics/tatweel, unify alef/ya/ta-marbuta forms, collapse spaces."""
    t = unicodedata.normalize("NFKC", text or "").casefold()
    t = _AR_DIACRITICS.sub("", t)
    t = re.sub("[إأآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    return t


def tokens(text: str) -> list:
    return re.findall(r"\w+", normalize(text))


def token_f1(prediction: str, reference: str) -> float:
    """Word-overlap F1 between the answer and a reference answer (0..1)."""
    p, r = tokens(prediction), tokens(reference)
    if not p or not r:
        return 0.0
    common = sum((Counter(p) & Counter(r)).values())
    if common == 0:
        return 0.0
    prec, rec = common / len(p), common / len(r)
    return 2 * prec * rec / (prec + rec)


def keyword_recall(answer: str, keywords) -> float:
    """Fraction of required keywords/phrases that appear in the answer (0..1)."""
    kws = [k for k in (keywords or []) if str(k).strip()]
    if not kws:
        return 0.0
    a = normalize(answer)
    return sum(1 for k in kws if normalize(str(k)) in a) / len(kws)


def _stem(name: str) -> str:
    n = normalize(name).strip()
    return re.sub(r"\.[a-z0-9]{1,5}$", "", n)


def hit_rank(sources, expected_doc: str, k: int = 5):
    """1-based rank of the first retrieved source from `expected_doc` within the top k, else None.
    File extensions and case are ignored ('Policy.PDF' == 'policy')."""
    want = _stem(expected_doc)
    for i, s in enumerate((sources or [])[:k], start=1):
        if _stem(str(s.get("doc", ""))) == want:
            return i
    return None


def aggregate(rows: list) -> dict:
    """rows: dicts with latency_ms, error, n_sources, top_score and optional hit_rank/has_expected_doc,
    f1, kw_recall. Returns one flat dict of run-level metrics. Quality metrics are averaged only over the
    examples that have the matching label, so a partly labelled dataset still gives honest numbers."""
    n = len(rows)
    ok = [r for r in rows if not r["error"]]
    out = {"n_examples": n, "error_rate": (n - len(ok)) / n if n else 0.0}
    lat = [r["latency_ms"] for r in ok]
    if lat:
        out.update(latency_mean_ms=sum(lat) / len(lat), latency_p50_ms=percentile(lat, 0.5),
                   latency_p95_ms=percentile(lat, 0.95))
    top = [r["top_score"] for r in ok if r["top_score"] is not None]
    if top:
        out["top_score_mean"] = sum(top) / len(top)
    out["n_sources_mean"] = (sum(r["n_sources"] for r in ok) / len(ok)) if ok else 0.0
    labelled = [r for r in rows if r.get("has_expected_doc")]
    if labelled:
        out["n_with_expected_doc"] = len(labelled)
        out["hit_rate"] = sum(1 for r in labelled if r["hit_rank"]) / len(labelled)
        out["mrr"] = sum(1 / r["hit_rank"] for r in labelled if r["hit_rank"]) / len(labelled)
    f1 = [r["f1"] for r in rows if r.get("f1") is not None]
    if f1:
        out["answer_f1_mean"] = sum(f1) / len(f1)
    kw = [r["kw_recall"] for r in rows if r.get("kw_recall") is not None]
    if kw:
        out["keyword_recall_mean"] = sum(kw) / len(kw)
    return out
