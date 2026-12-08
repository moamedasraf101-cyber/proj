# VYRA AI

Gradio app (Python 3.12). Gradio Blocks hosts the interface; the interface itself
(HTML, CSS, JS in `web/`) is served by the same server and talks to `/api/*` routes.

## Run
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python app.py            # http://127.0.0.1:7860

## Two modes
- **Demo** (default, until you connect your pipeline): every page shows clearly labelled sample data. Nothing is written.
- **Live**: starts automatically once `backend/rag_adapter.py` has `is_configured()` returning True.

## Connect to the team's RAG service (FastAPI over HTTP)

`backend/rag_adapter.py` already calls a remote RAG endpoint. Set environment variables, then run `python app.py`:

    VYRA_RAG_URL=http://host:8000      # required, without it the app stays in DEMO mode
    VYRA_RAG_PATH=/chat                # endpoint path (default /chat)
    VYRA_RAG_API_KEY=...               # optional, sent as "Authorization: Bearer ..."
    VYRA_RAG_KEY_HEADER=X-API-Key      # optional, send the key in this header instead
    VYRA_RAG_TIMEOUT=120               # seconds

PowerShell: `$env:VYRA_RAG_URL="http://localhost:8000"; python app.py`

If their JSON differs, edit only `build_request()` (what is sent: question, lang, history, user_id) and `parse_response()` (answer and sources) in that file.
Knowledge Base uploads in this app go to VYRA's own ChromaDB, not to their service, unless their service exposes its own upload endpoint and this app is changed to call it.

## Or connect a local pipeline instead (one file)
Edit `backend/rag_adapter.py`:
1. `run_rag(question, lang, history)` calls your existing LangChain + ChromaDB + Llama 3 (Ollama) chain and returns
   `{"answer": str, "sources": [{"doc", "page", "excerpt", "score"}]}`.
2. `embedding_function()` returns the same embedding function (all-MiniLM-L6-v2) your pipeline uses, so uploaded documents match.
3. `is_configured()` returns True.
Set `VYRA_CHROMA_PATH` / `VYRA_CHROMA_COLLECTION` if your pipeline uses its own Chroma folder or collection.

## What is real in Live mode
- Chat -> `backend/pipeline.ask()` -> your `run_rag`. Each question and answer is logged to SQLite (`data/vyra.sqlite3`).
- Overview, Conversations, Analytics are computed from that SQLite log. Nothing is invented.
- Knowledge Base upload (PDF, TXT, MD, DOCX) is chunked and added to ChromaDB. Delete removes its chunks.
- System Status pings Ollama (`OLLAMA_URL`, default http://localhost:11434) and opens ChromaDB. LangChain/embeddings show "Unknown" when they cannot be checked.

## Swap the logo
Replace `web/logo.svg`. It is used in the sidebar, welcome screen, chat avatar and favicon.

## Tests
`tests/run_ui_tests.py` clicks through the app in Chrome (needs `pip install playwright`). `tests/mock_adapter.py` is a TEST-ONLY adapter, not a RAG pipeline.

## Accounts

Accounts are on by default: people register (name, email, password of 8+ characters) and sign in. Passwords are stored salted with PBKDF2-SHA256 in SQLite; sessions are a signed httpOnly cookie for 7 days. Set `VYRA_AUTH=off` to disable accounts. There is no password reset or email verification.

## Per-user data

Each account has its own conversations, analytics, Knowledge Base documents and ChromaDB chunks. Every API route checks the signed-in account on the server. Chunks are stored with `{"doc": ..., "user_id": ...}` metadata. Your `run_rag(question, lang, history, user_id)` must filter retrieval by `user_id` (see `backend/rag_adapter.py`). With `VYRA_AUTH=off` everything belongs to user 0. Run `python tests/run_isolation_test.py http://127.0.0.1:7860` against a server with accounts on to verify isolation.

## Experiment tracking (MLflow)

Optional: with `VYRA_MLFLOW=off`, or if `mlflow` is not installed, the app runs exactly as before. Tracking is
non-blocking (bounded queue + one background worker), so a slow or dead MLflow never slows or breaks a chat.

    pip install -r requirements.txt
    python app.py                                            # logs to data/mlflow.db
    mlflow ui --backend-store-uri sqlite:///data/mlflow.db   # http://127.0.0.1:5000   (run from this folder)

What you see in the UI
- Experiment `vyra-rag-chat`
  - **One run per server start** ("serving-..."): params = adapter, app_version (git sha), environment, chunk size,
    python. Metrics are logged per question as steps, so the chart view shows them over time: `latency_ms`,
    `n_sources`, `top_score`, `mean_score`, `answer_chars`, `error`, `latency_p95_ms_rolling`, `error_rate_rolling`.
  - **Traces tab**: one trace per question (duration, OK/ERROR, hashed user, conversation id, language).
- Experiment `vyra-kb-ingest`: one run per upload: `file_bytes`, `n_chunks`, `ingest_ms`, `failed`.
- Experiment `vyra-rag-eval`: written by the offline evaluation below.

Privacy: question/answer text and file names are NOT stored unless `VYRA_MLFLOW_LOG_TEXT=on` (then they appear
inside the traces). Users appear only as an HMAC hash. Set `VYRA_MLFLOW_SALT` to your own secret (default: the app's session key).

Settings: `VYRA_MLFLOW`, `VYRA_MLFLOW_TRACES`, `VYRA_MLFLOW_LOG_TEXT`, `VYRA_MLFLOW_QUEUE`, `VYRA_ENV`, `VYRA_VERSION`,
`MLFLOW_TRACKING_URI` (shared server: `mlflow server --host 0.0.0.0 --port 5000`, then `http://server:5000`).

### Offline evaluation (compare versions of your RAG)
    python -m evaluation.run_eval --dataset evaluation/eval_set.jsonl --run-name baseline
Reports `hit_rate`, `mrr`, `answer_f1_mean`, `keyword_recall_mean`, latency p50/p95, `error_rate`, and saves a per-question
table. Format and CI gate options: `evaluation/README.md`.

### Tests
    python tests/test_tracking.py
    python tests/test_eval.py
