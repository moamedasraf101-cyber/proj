"""MLflow tracking for VYRA. Optional and fail-safe: if mlflow is not installed, or
VYRA_MLFLOW=off, every function here does nothing. A tracking error never breaks the app.

Design
- Non-blocking. log_chat()/log_ingest() only put a small record on a bounded queue; ONE background
  worker thread talks to MLflow. A slow or dead MLflow server can never slow down a chat. If the queue
  is full the record is dropped and counted (see status()).
- Experiment "vyra-rag-chat" holds two kinds of data:
    * ONE long-lived "serving session" run per server process. It carries the system configuration as
      params (adapter, git sha, chunk size, python ...) and one point per question as step metrics, so the
      MLflow chart view shows latency / retrieval quality over time:
          latency_ms, n_sources, top_score, mean_score, answer_chars, error,
          latency_p95_ms_rolling, error_rate_rolling      (window = last 100 questions)
    * ONE TRACE per question (Traces tab): timing, status, user (hashed), conversation id, language.
      Question / answer / sources are inside the trace only when VYRA_MLFLOW_LOG_TEXT=on.
- Experiment "vyra-kb-ingest": one run per Knowledge Base upload (low volume, params differ per file):
    params : file_type, chunk_size, chunk_overlap
    metrics: file_bytes, n_chunks, ingest_ms, failed (0/1)
- Experiment "vyra-rag-eval" is written by evaluation/run_eval.py (offline evaluation, compare configs).

Privacy: question / answer text and document names are NOT logged unless VYRA_MLFLOW_LOG_TEXT=on.
Users appear only as a keyed hash (HMAC), never as id or email.

Environment variables
    VYRA_MLFLOW            on (default) | off
    VYRA_MLFLOW_TRACES     on (default) | off      per-question traces
    VYRA_MLFLOW_LOG_TEXT   off (default) | on      store question/answer/sources inside the traces
    VYRA_MLFLOW_QUEUE      max queued records, default 1000
    MLFLOW_TRACKING_URI    default sqlite:///<data dir>/mlflow.db   (or http://server:5000 for a shared server)
    VYRA_ENV               tag for the environment, e.g. dev | staging | prod (default dev)
    VYRA_VERSION           app version tag; default = git short sha if available
    VYRA_MLFLOW_SALT       secret used to hash user ids; default = the app's session key
"""
import atexit
import hashlib
import hmac
import os
import platform
import queue
import subprocess
import threading
import time
from collections import deque

from .config import DATA_DIR, ROOT


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() not in ("off", "0", "false", "no")


ENABLED = _flag("VYRA_MLFLOW", "on")
TRACES = _flag("VYRA_MLFLOW_TRACES", "on")
LOG_TEXT = os.environ.get("VYRA_MLFLOW_LOG_TEXT", "off").strip().lower() in ("on", "1", "true", "yes")
QUEUE_SIZE = int(os.environ.get("VYRA_MLFLOW_QUEUE", "1000"))
ENVIRONMENT = os.environ.get("VYRA_ENV", "dev")

CHAT_EXPERIMENT = "vyra-rag-chat"
KB_EXPERIMENT = "vyra-kb-ingest"
EVAL_EXPERIMENT = "vyra-rag-eval"
ROLLING_WINDOW = 100

_extra_params: dict = {}


def register_params(**params):
    """Other modules (e.g. kb.py) register static config here. Must happen before the first chat is logged."""
    _extra_params.update({k: str(v) for k, v in params.items()})


def tracking_uri() -> str:
    return os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{(DATA_DIR / 'mlflow.db').as_posix()}"


def _git_sha() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, timeout=2)
        return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else "unknown"
    except Exception:
        return "unknown"


def _salt() -> bytes:
    s = os.environ.get("VYRA_MLFLOW_SALT")
    if s:
        return s.encode()
    key = DATA_DIR / "session.key"  # created by app.py; the same secret that signs login cookies
    try:
        return key.read_bytes().strip() or b"vyra"
    except OSError:
        return b"vyra"


def _hash_user(uid) -> str:
    return hmac.new(_salt(), f"user:{uid}".encode(), hashlib.sha256).hexdigest()[:12]


def percentile(values, q):
    s = sorted(values)
    if not s:
        return None
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def ensure_experiment(client, name: str) -> str:
    """Return the id of experiment `name`, creating (or restoring) it. Also used by evaluation/run_eval.py."""
    exp = client.get_experiment_by_name(name)
    if exp is not None:
        if exp.lifecycle_stage == "deleted":
            client.restore_experiment(exp.experiment_id)
        return exp.experiment_id
    kw = {}
    if tracking_uri().startswith("sqlite:"):
        # keep artifacts next to the data instead of a stray ./mlruns in the current directory
        kw["artifact_location"] = (DATA_DIR / "mlartifacts" / name).resolve().as_uri()
    return client.create_experiment(name, **kw)


def system_params() -> dict:
    """Static configuration of this deployment (adapter, version, chunking ...). Logged on every run."""
    return _tracker._system_params()


class _Tracker:
    def __init__(self):
        self._q: queue.Queue = queue.Queue(maxsize=QUEUE_SIZE)
        self._start_lock = threading.Lock()
        self._thread = None
        self._broken = False
        self.dropped = 0
        # everything below is touched only by the worker thread
        self._client = None
        self._exp_ids: dict = {}
        self._session_run_id = None
        self._step = 0
        self._window: deque = deque(maxlen=ROLLING_WINDOW)

    # ------------------------------------------------------------------ public
    def submit(self, fn, *args):
        if not ENABLED or self._broken:
            return
        self._ensure_thread()
        try:
            self._q.put_nowait((fn, args))
        except queue.Full:
            self.dropped += 1
            if self.dropped == 1 or self.dropped % 100 == 0:
                print(f"[vyra] MLflow queue full, dropped {self.dropped} record(s). Is the tracking server slow?")

    def flush(self, timeout: float = 5.0) -> bool:
        """Wait until queued records are written. True if everything was written in time."""
        end = time.time() + timeout
        while self._q.unfinished_tasks and time.time() < end:
            time.sleep(0.05)
        return self._q.unfinished_tasks == 0

    def status(self) -> dict:
        return {"enabled": ENABLED and not self._broken, "uri": tracking_uri(), "queued": self._q.qsize(),
                "dropped": self.dropped, "session_run_id": self._session_run_id, "traces": TRACES,
                "log_text": LOG_TEXT}

    def close(self):
        """Flush and end the serving-session run (called automatically at exit)."""
        self.flush(5.0)
        if self._client is not None and self._session_run_id:
            try:
                self._client.set_terminated(self._session_run_id, "FINISHED")
            except Exception:
                pass
            self._session_run_id = None

    # ------------------------------------------------------------------ worker
    def _ensure_thread(self):
        if self._thread is not None:
            return
        with self._start_lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, name="vyra-mlflow", daemon=True)
                self._thread.start()
                atexit.register(self.close)

    def _loop(self):
        while True:
            fn, args = self._q.get()
            try:
                fn(*args)
            except Exception as e:  # a bad record must never kill the worker
                print(f"[vyra] MLflow log failed (ignored): {e}")
            finally:
                self._q.task_done()

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import mlflow
            from mlflow.tracking import MlflowClient
            uri = tracking_uri()
            mlflow.set_tracking_uri(uri)
            self._client = MlflowClient(tracking_uri=uri)
        except Exception as e:  # not installed, or bad URI
            self._broken = True
            print(f"[vyra] MLflow tracking disabled: {e}")
        return self._client

    def _experiment_id(self, client, name):
        if name not in self._exp_ids:
            self._exp_ids[name] = ensure_experiment(client, name)
        return self._exp_ids[name]

    def _system_params(self) -> dict:
        from .config import ADAPTER_MODULE, OLLAMA_MODEL_HINT
        sha = _git_sha()
        p = {
            "adapter": ADAPTER_MODULE,
            "llm_hint": OLLAMA_MODEL_HINT,
            "app_version": os.environ.get("VYRA_VERSION") or sha,
            "environment": ENVIRONMENT,
            "python": platform.python_version(),
            "platform": platform.system(),
            "log_text": str(LOG_TEXT),
        }
        p.update(_extra_params)
        return p

    def _session_run(self, client):
        if self._session_run_id:
            return self._session_run_id
        from mlflow.entities import Param
        params = self._system_params()
        run = client.create_run(
            self._experiment_id(client, CHAT_EXPERIMENT),
            tags={
                "mlflow.runName": f"serving-{time.strftime('%Y%m%d-%H%M%S')}",
                "mlflow.source.git.commit": _git_sha(),
                "vyra.kind": "serving-session",
                "vyra.environment": ENVIRONMENT,
            },
        )
        client.log_batch(run.info.run_id, params=[Param(k, v) for k, v in params.items()])
        self._session_run_id = run.info.run_id
        return self._session_run_id

    # ------------------------------------------------------------------ records
    def write_chat(self, rec: dict):
        client = self._get_client()
        if client is None:
            return
        from mlflow.entities import Metric
        run_id = self._session_run(client)
        end_ns = rec["ended_ns"]
        sources = rec["sources"] or []
        scores = [s["score"] for s in sources if s.get("score") is not None]
        err = rec["error"]

        self._step += 1
        self._window.append((rec["latency_ms"], 1 if err else 0))
        lat = [w[0] for w in self._window]
        metrics = {
            "latency_ms": rec["latency_ms"],
            "n_sources": len(sources),
            "top_score": max(scores) if scores else None,
            "mean_score": (sum(scores) / len(scores)) if scores else None,
            "answer_chars": len(rec["answer"] or ""),
            "error": 1 if err else 0,
            "latency_p95_ms_rolling": percentile(lat, 0.95),
            "error_rate_rolling": sum(w[1] for w in self._window) / len(self._window),
        }
        ts = int(end_ns / 1e6)
        client.log_batch(run_id, metrics=[Metric(k, float(v), ts, self._step) for k, v in metrics.items() if v is not None])

        if TRACES:
            self._write_trace(client, rec, run_id, sources, scores, err)

    def _write_trace(self, client, rec, run_id, sources, scores, err):
        start_ns = rec["ended_ns"] - int(rec["latency_ms"] * 1e6)
        if LOG_TEXT:
            inputs = {"question": rec["question"], "lang": rec["lang"], "history_turns": rec["history_turns"]}
            outputs = {"answer": rec["answer"], "sources": sources, "error": str(err) if err else None}
        else:
            inputs = {"question_chars": rec["question_chars"], "lang": rec["lang"], "history_turns": rec["history_turns"]}
            outputs = {"answer_chars": len(rec["answer"] or ""), "n_sources": len(sources),
                       "top_score": max(scores) if scores else None, "error": bool(err)}
        tags = {
            "vyra.user": _hash_user(rec["uid"]),
            "vyra.conversation_id": str(rec["conversation_id"]),
            "vyra.lang": rec["lang"],
            "vyra.session_run_id": run_id,
        }
        if err:
            tags["vyra.error_message"] = str(err)[:250]
        span = client.start_trace(
            name="chat", span_type="CHAIN", inputs=inputs, tags=tags,
            attributes={"adapter": rec["adapter_name"], "environment": ENVIRONMENT},
            experiment_id=self._experiment_id(client, CHAT_EXPERIMENT), start_time_ns=start_ns,
        )
        client.end_trace(trace_id=span.trace_id, outputs=outputs, status="ERROR" if err else "OK",
                         end_time_ns=rec["ended_ns"])
        # MLflow exports traces asynchronously; flush here (we are already on the worker thread)
        # so the trace is durable and visible immediately instead of lost on a hard exit.
        import mlflow
        flush = getattr(mlflow, "flush_trace_async_logging", None)
        if flush:
            flush()

    def write_ingest(self, rec: dict):
        client = self._get_client()
        if client is None:
            return
        from mlflow.entities import Metric, Param, RunTag
        err = rec["error"]
        ts = int(time.time() * 1000)
        run = client.create_run(self._experiment_id(client, KB_EXPERIMENT), tags={"mlflow.runName": f"ingest-{rec['file_type']}"})
        client.log_batch(
            run.info.run_id,
            metrics=[Metric(k, float(v), ts, 0) for k, v in {
                "file_bytes": rec["file_bytes"], "n_chunks": rec["n_chunks"],
                "ingest_ms": rec["ingest_ms"], "failed": 1 if err else 0}.items()],
            params=[Param("file_type", rec["file_type"]), Param("chunk_size", rec["chunk_size"]),
                    Param("chunk_overlap", rec["chunk_overlap"])],
            tags=[RunTag("vyra.user", _hash_user(rec["uid"])), RunTag("vyra.kind", "kb-ingest")]
                 + ([RunTag("vyra.error_message", str(err)[:250])] if err else []),
        )
        client.set_terminated(run.info.run_id, "FINISHED" if not err else "FAILED")


_tracker = _Tracker()


# ---------------------------------------------------------------------- public API
def log_chat(*, uid, conversation_id, question, lang, history, answer, sources, latency_ms, adapter_name, error=None):
    """Queue one chat record. Returns immediately."""
    if not ENABLED:
        return
    _tracker.submit(_tracker.write_chat, {
        "uid": uid, "conversation_id": conversation_id, "lang": lang, "adapter_name": adapter_name,
        "question": question if LOG_TEXT else None, "question_chars": len(question or ""),
        "history_turns": len(history or []), "answer": answer or "",
        "sources": sources, "latency_ms": latency_ms, "error": error, "ended_ns": time.time_ns(),
    })


def log_ingest(*, uid, name, file_type, file_bytes, n_chunks, ingest_ms, chunk_size, chunk_overlap, error=None):
    """Queue one Knowledge Base upload record. Returns immediately. (`name` is intentionally not logged.)"""
    if not ENABLED:
        return
    _tracker.submit(_tracker.write_ingest, {
        "uid": uid, "file_type": file_type, "file_bytes": file_bytes, "n_chunks": n_chunks,
        "ingest_ms": ingest_ms, "chunk_size": chunk_size, "chunk_overlap": chunk_overlap, "error": error,
    })


def flush(timeout: float = 5.0) -> bool:
    return _tracker.flush(timeout)


def status() -> dict:
    return _tracker.status()


def close():
    _tracker.close()
