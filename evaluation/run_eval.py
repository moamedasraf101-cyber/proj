"""Offline RAG evaluation, logged to MLflow (experiment "vyra-rag-eval").

Run it from the project folder, after every change you want to measure (new chunk size, new model, new prompt):

    python -m evaluation.run_eval --dataset evaluation/eval_set.jsonl --run-name chunk800-llama3
    python -m evaluation.run_eval --dataset evaluation/eval_set.jsonl --k 5 --min-hit-rate 0.7

Then open the MLflow UI, select the runs in "vyra-rag-eval" and click Compare.

Dataset: JSON Lines, one example per line (see evaluation/README.md).
    {"question": "...", "lang": "ar", "expected_doc": "policy.pdf", "reference": "...", "must_include": ["30 days"]}
Only "question" is required. Quality metrics are computed only from the labels you provide.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from backend import tracking
from backend.pipeline import _normalize, adapter

from .metrics import aggregate, hit_rank, keyword_recall, token_f1


def load_dataset(path: Path) -> list:
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as e:
            raise SystemExit(f"{path}:{n}: invalid JSON ({e})")
        if not isinstance(row.get("question"), str) or not row["question"].strip():
            raise SystemExit(f"{path}:{n}: every line needs a non-empty \"question\"")
        rows.append(row)
    if not rows:
        raise SystemExit(f"{path}: no examples found")
    return rows


def evaluate(examples: list, k: int, uid: int) -> list:
    mod = adapter()
    if not mod.is_configured():
        raise SystemExit("RAG pipeline is not configured (set VYRA_RAG_URL, or edit backend/rag_adapter.py).")
    out = []
    for i, ex in enumerate(examples, start=1):
        t0 = time.time()
        err, answer, sources = None, "", []
        try:
            answer, sources = _normalize(mod.run_rag(ex["question"], ex.get("lang", "en"), [], uid))
        except Exception as e:  # one bad example must not stop the whole evaluation
            err = str(e)[:300]
        ms = (time.time() - t0) * 1000
        scores = [s["score"] for s in sources if s.get("score") is not None]
        row = {"question": ex["question"], "lang": ex.get("lang", "en"), "answer": answer, "error": err,
               "latency_ms": ms, "n_sources": len(sources), "top_score": max(scores) if scores else None,
               "has_expected_doc": bool(ex.get("expected_doc")), "hit_rank": None, "f1": None, "kw_recall": None,
               "retrieved_docs": ", ".join(dict.fromkeys(s["doc"] for s in sources))}
        if row["has_expected_doc"]:
            row["hit_rank"] = hit_rank(sources, ex["expected_doc"], k)
        if ex.get("reference") and not err:
            row["f1"] = token_f1(answer, ex["reference"])
        if ex.get("must_include") and not err:
            row["kw_recall"] = keyword_recall(answer, ex["must_include"])
        row["expected_doc"] = ex.get("expected_doc", "")
        out.append(row)
        print(f"[{i}/{len(examples)}] {ms:7.0f} ms  hit_rank={row['hit_rank']}  {'ERROR ' + err if err else 'ok'}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, type=Path)
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--k", type=int, default=5, help="top-k sources that count for hit_rate / mrr (default 5)")
    ap.add_argument("--limit", type=int, default=0, help="only the first N examples (quick smoke test)")
    ap.add_argument("--user-id", type=int, default=0, help="account whose Knowledge Base is queried (default 0)")
    ap.add_argument("--tag", action="append", default=[], metavar="KEY=VALUE", help="extra run tag, repeatable")
    ap.add_argument("--min-hit-rate", type=float, default=None, help="exit code 1 if hit_rate is below this (CI gate)")
    ap.add_argument("--max-error-rate", type=float, default=None, help="exit code 1 if error_rate is above this")
    args = ap.parse_args(argv)

    examples = load_dataset(args.dataset)
    if args.limit:
        examples = examples[: args.limit]
    rows = evaluate(examples, args.k, args.user_id)
    metrics = aggregate(rows)

    import mlflow
    import pandas as pd
    from mlflow.tracking import MlflowClient

    uri = tracking.tracking_uri()
    mlflow.set_tracking_uri(uri)
    client = MlflowClient(tracking_uri=uri)
    exp_id = tracking.ensure_experiment(client, tracking.EVAL_EXPERIMENT)
    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()[:12]
    tags = dict(t.split("=", 1) for t in args.tag if "=" in t)
    with mlflow.start_run(experiment_id=exp_id, run_name=args.run_name or f"eval-{time.strftime('%Y%m%d-%H%M%S')}") as run:
        mlflow.set_tags({"vyra.kind": "offline-eval", **tags})
        mlflow.log_params({**tracking.system_params(), "dataset": args.dataset.name, "dataset_sha": digest,
                           "n_examples": len(rows), "k": args.k})
        mlflow.log_metrics({k: float(v) for k, v in metrics.items()})
        mlflow.log_table(pd.DataFrame(rows), "eval_results.json")  # per-question view: Artifacts tab -> Evaluation
        mlflow.log_artifact(str(args.dataset), "dataset")
        print(f"\nMLflow run: {run.info.run_id}  (experiment {tracking.EVAL_EXPERIMENT})")
    print(json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items()}, indent=2))

    failed = []
    if args.min_hit_rate is not None and metrics.get("hit_rate", 0.0) < args.min_hit_rate:
        failed.append(f"hit_rate {metrics.get('hit_rate', 0.0):.3f} < {args.min_hit_rate}")
    if args.max_error_rate is not None and metrics["error_rate"] > args.max_error_rate:
        failed.append(f"error_rate {metrics['error_rate']:.3f} > {args.max_error_rate}")
    if failed:
        print("QUALITY GATE FAILED: " + "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
