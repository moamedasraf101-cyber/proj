# Offline evaluation

`eval_set.sample.jsonl` is only a FORMAT EXAMPLE. Copy it to `eval_set.jsonl` and replace it with real
questions about documents that are in your Knowledge Base (20-50 questions is a good start).

| field          | required | meaning |
|----------------|----------|---------|
| `question`     | yes      | what the user asks |
| `lang`         | no       | `ar` or `en` (default `en`) |
| `expected_doc` | no       | file the answer should come from -> `hit_rate`, `mrr` |
| `reference`    | no       | a correct answer -> `answer_f1_mean` (word overlap) |
| `must_include` | no       | list of words/phrases the answer must contain -> `keyword_recall_mean` |

    python -m evaluation.run_eval --dataset evaluation/eval_set.jsonl --run-name baseline
    # change chunk size / model / prompt, run again with another --run-name, then Compare in the MLflow UI.

CI gate: `--min-hit-rate 0.7 --max-error-rate 0.05` makes the command exit with code 1 when quality drops.
