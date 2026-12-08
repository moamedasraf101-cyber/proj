"""Tests for evaluation/ (metrics + a full run with a fake adapter). `python tests/test_eval.py` or pytest."""
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["VYRA_DATA"] = tempfile.mkdtemp(prefix="vyra-eval-test-")
os.environ["VYRA_ADAPTER"] = "tests.fake_adapter"

from evaluation import metrics as M  # noqa: E402


def test_token_f1_arabic_and_english():
    assert M.token_f1("Refunds within 30 days", "refunds within 30 days") == 1.0
    assert M.token_f1("مدة الاسترجاع ثلاثون يوما", "مدة الإسترجاع ثلاثون يوما") == 1.0  # alef variants
    assert M.token_f1("totally different", "refunds within 30 days") == 0.0
    assert 0 < M.token_f1("refunds in 30 days", "refunds within 30 days") < 1


def test_keyword_recall():
    assert M.keyword_recall("Refunds within 30 days.", ["30 days", "refund"]) == 1.0
    assert M.keyword_recall("nothing", ["30 days", "refund"]) == 0.0
    assert M.keyword_recall("x", []) == 0.0


def test_hit_rank_ignores_case_and_extension():
    src = [{"doc": "other.pdf"}, {"doc": "Policy.PDF"}]
    assert M.hit_rank(src, "policy", k=5) == 2
    assert M.hit_rank(src, "policy.pdf", k=1) is None
    assert M.hit_rank([], "policy") is None


def test_aggregate_uses_only_labelled_rows():
    rows = [
        dict(latency_ms=100, error=None, n_sources=2, top_score=0.9, has_expected_doc=True, hit_rank=1, f1=1.0, kw_recall=None),
        dict(latency_ms=300, error=None, n_sources=0, top_score=None, has_expected_doc=True, hit_rank=None, f1=None, kw_recall=None),
        dict(latency_ms=0, error="boom", n_sources=0, top_score=None, has_expected_doc=False, hit_rank=None, f1=None, kw_recall=None),
    ]
    a = M.aggregate(rows)
    assert a["n_examples"] == 3 and abs(a["error_rate"] - 1 / 3) < 1e-9
    assert a["hit_rate"] == 0.5 and a["mrr"] == 0.5
    assert a["answer_f1_mean"] == 1.0 and "keyword_recall_mean" not in a
    assert a["latency_p50_ms"] == 200  # errors are excluded from latency


def test_full_run_logs_to_mlflow_and_quality_gate():
    fake = Path(__file__).parent / "fake_adapter.py"
    fake.write_text(
        "def is_configured():\n    return True\n"
        "def run_rag(q, lang, history, user_id=0):\n"
        "    if 'boom' in q:\n        raise RuntimeError('boom')\n"
        "    return {'answer': 'Refunds within 30 days', 'sources': [{'doc': 'policy.pdf', 'score': 0.8}]}\n"
        "def embedding_function():\n    return None\n", encoding="utf-8")
    try:
        ds = Path(os.environ["VYRA_DATA"]) / "ds.jsonl"
        ds.write_text("\n".join(json.dumps(r) for r in [
            {"question": "refund?", "expected_doc": "policy.pdf", "reference": "Refunds within 30 days", "must_include": ["30 days"]},
            {"question": "other?", "expected_doc": "missing.pdf"},
            {"question": "boom"},
        ]), encoding="utf-8")
        ev = importlib.import_module("evaluation.run_eval")
        assert ev.main(["--dataset", str(ds), "--run-name", "t1"]) == 0
        assert ev.main(["--dataset", str(ds), "--min-hit-rate", "0.9"]) == 1  # hit_rate is 0.5 -> gate fails
        import mlflow
        mlflow.set_tracking_uri(f"sqlite:///{Path(os.environ['VYRA_DATA'], 'mlflow.db').as_posix()}")
        runs = mlflow.search_runs(experiment_names=["vyra-rag-eval"])
        assert len(runs) == 2
        r = runs[runs["tags.mlflow.runName"] == "t1"].iloc[0]
        assert r["metrics.hit_rate"] == 0.5 and r["metrics.answer_f1_mean"] == 1.0
        assert abs(r["metrics.error_rate"] - 1 / 3) < 1e-9
        assert r["params.dataset_sha"] and r["params.n_examples"] == "3"
    finally:
        fake.unlink(missing_ok=True)


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                import traceback
                traceback.print_exc()
                print("FAIL", name, "->", repr(e))
    print("\nALL PASSED" if not failed else f"\n{failed} FAILED")
    sys.exit(1 if failed else 0)
