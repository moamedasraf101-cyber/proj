"""Tests for backend/tracking.py. No network, no Ollama, no Chroma needed.

    python tests/test_tracking.py          (or: pytest tests/test_tracking.py)

Each test runs in a fresh temp directory with its own MLflow SQLite store.
"""
import importlib
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def fresh(**env):
    """Reload the tracking module against a new temp data dir and env."""
    tmp = tempfile.mkdtemp(prefix="vyra-mlflow-test-")
    for k in ("VYRA_MLFLOW", "VYRA_MLFLOW_TRACES", "VYRA_MLFLOW_LOG_TEXT", "MLFLOW_TRACKING_URI", "VYRA_MLFLOW_QUEUE"):
        os.environ.pop(k, None)
    os.environ["VYRA_DATA"] = tmp
    os.environ.update(env)
    for m in [m for m in sys.modules if m == "backend" or m.startswith("backend.")]:
        del sys.modules[m]
    tr = importlib.import_module("backend.tracking")
    return tr, tmp


def _chat(tr, **kw):
    base = dict(uid=7, conversation_id=1, question="secret question", lang="ar", history=[], answer="secret answer",
                sources=[{"doc": "a.pdf", "score": 0.9}, {"doc": "b.pdf", "score": 0.5}], latency_ms=250,
                adapter_name="backend.rag_adapter")
    base.update(kw)
    tr.log_chat(**base)


def _wait_worker_started(tr, timeout=10):
    """The worker sets MLflow's process-global tracking URI on its first record. Let it do that before the
    next test runs, otherwise a stale worker from this test could flip the global URI under the next one."""
    end = time.time() + timeout
    while tr._tracker._client is None and time.time() < end:
        time.sleep(0.05)


def _mlflow(tmp):
    import mlflow
    mlflow.set_tracking_uri(f"sqlite:///{Path(tmp, 'mlflow.db').as_posix()}")
    return mlflow


def test_session_run_has_step_metrics_and_params():
    tr, tmp = fresh()
    for i in range(3):
        _chat(tr, latency_ms=100 * (i + 1))
    _chat(tr, answer="", sources=[], latency_ms=50, error=RuntimeError("boom"))
    assert tr.flush(20), "worker did not finish"
    mlflow = _mlflow(tmp)
    runs = mlflow.search_runs(experiment_names=[tr.CHAT_EXPERIMENT])
    assert len(runs) == 1, "all chats must share ONE serving-session run"
    run_id = runs.iloc[0]["run_id"]
    client = mlflow.MlflowClient()
    hist = client.get_metric_history(run_id, "latency_ms")
    assert [m.step for m in hist] == [1, 2, 3, 4]
    assert [m.value for m in hist] == [100, 200, 300, 50]
    assert client.get_metric_history(run_id, "error")[-1].value == 1
    assert client.get_metric_history(run_id, "error_rate_rolling")[-1].value == 0.25
    run = client.get_run(run_id)
    assert run.data.params["adapter"] == "backend.rag_adapter"
    assert "app_version" in run.data.params and "python" in run.data.params
    tr.close()
    assert client.get_run(run_id).info.status == "FINISHED"


def test_trace_is_written_and_text_is_private_by_default():
    tr, tmp = fresh()
    _chat(tr)
    assert tr.flush(20)
    mlflow = _mlflow(tmp)
    exp = mlflow.get_experiment_by_name(tr.CHAT_EXPERIMENT)
    traces = mlflow.search_traces(locations=[exp.experiment_id], return_type="list")
    assert len(traces) == 1
    blob = str(traces[0].to_dict())
    assert "secret question" not in blob and "secret answer" not in blob and "a.pdf" not in blob
    assert traces[0].info.tags["vyra.lang"] == "ar"
    assert traces[0].info.tags["vyra.user"] != "7" and len(traces[0].info.tags["vyra.user"]) == 12


def test_log_text_on_stores_text_in_trace():
    tr, tmp = fresh(VYRA_MLFLOW_LOG_TEXT="on")
    _chat(tr)
    assert tr.flush(20)
    mlflow = _mlflow(tmp)
    exp = mlflow.get_experiment_by_name(tr.CHAT_EXPERIMENT)
    t = mlflow.search_traces(locations=[exp.experiment_id], return_type="list")[0]
    blob = str(t.to_dict())
    assert "secret question" in blob and "secret answer" in blob


def test_error_trace_status():
    tr, tmp = fresh()
    _chat(tr, answer="", sources=[], error=RuntimeError("boom"))
    assert tr.flush(20)
    mlflow = _mlflow(tmp)
    exp = mlflow.get_experiment_by_name(tr.CHAT_EXPERIMENT)
    t = mlflow.search_traces(locations=[exp.experiment_id], return_type="list")[0]
    assert t.info.state.value == "ERROR"
    assert t.info.tags["vyra.error_message"] == "boom"


def test_ingest_run():
    tr, tmp = fresh()
    tr.log_ingest(uid=1, name="x.pdf", file_type="pdf", file_bytes=1000, n_chunks=5, ingest_ms=300,
                  chunk_size=800, chunk_overlap=120)
    tr.log_ingest(uid=1, name="bad.pdf", file_type="pdf", file_bytes=10, n_chunks=0, ingest_ms=5,
                  chunk_size=800, chunk_overlap=120, error=ValueError("no text"))
    assert tr.flush(20)
    mlflow = _mlflow(tmp)
    runs = mlflow.search_runs(experiment_names=[tr.KB_EXPERIMENT])
    assert len(runs) == 2
    assert sorted(runs["metrics.failed"]) == [0.0, 1.0]
    assert "x.pdf" not in str(runs.to_dict())  # file names are not logged


def test_disabled_is_a_noop():
    tr, tmp = fresh(VYRA_MLFLOW="off")
    _chat(tr)
    tr.log_ingest(uid=1, name="x", file_type="pdf", file_bytes=1, n_chunks=1, ingest_ms=1, chunk_size=1, chunk_overlap=0)
    assert tr.flush(1)
    assert not Path(tmp, "mlflow.db").exists()
    assert tr.status()["enabled"] is False


def test_bad_tracking_uri_never_raises_and_never_blocks():
    tr, _ = fresh(MLFLOW_TRACKING_URI="http://127.0.0.1:9")  # nothing listens here
    t0 = time.time()
    for _ in range(5):
        _chat(tr)
    assert time.time() - t0 < 0.5, "log_chat must return immediately"
    _wait_worker_started(tr)


def test_queue_overflow_is_counted_not_raised():
    tr, _ = fresh(VYRA_MLFLOW_QUEUE="2", MLFLOW_TRACKING_URI="http://127.0.0.1:9")
    for _ in range(50):
        _chat(tr)
    assert tr.status()["dropped"] > 0
    _wait_worker_started(tr)


def test_user_hash_is_keyed():
    tr, _ = fresh(VYRA_MLFLOW_SALT="one")
    a = tr._hash_user(1)
    os.environ["VYRA_MLFLOW_SALT"] = "two"
    assert a != tr._hash_user(1)
    assert a == __import__("hmac").new(b"one", b"user:1", "sha256").hexdigest()[:12]


def testpercentile():
    tr, _ = fresh()
    assert tr.percentile([], 0.95) is None
    assert tr.percentile([10], 0.95) == 10
    assert abs(tr.percentile(list(range(1, 101)), 0.95) - 95.05) < 1e-9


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
