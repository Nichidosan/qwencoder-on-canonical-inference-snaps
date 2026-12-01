#!/usr/bin/env python3
"""Run the eval packs against a local OpenAI-compatible endpoint.

Usage:
    python3 scripts/run_evals.py --base-url http://localhost:8340/v1 --runs 5 [--allow-exec]

By default both packs run: evals/standards_tasks.jsonl and evals/humaneval_subset.jsonl.
Pass --tasks one or more times to choose files. Each task runs --runs times. Every answer is saved to results/<timestamp>/answers.jsonl,
and a summary with pass@1, pass@k and pass^k per task goes to summary.json and stdout.
Code graders execute model output, so they run only with --allow-exec.
Standard library only.
"""
import argparse
import datetime
import json
import pathlib
import statistics
import time

from graders import grade, pass_at_k, pass_pow_k
from smoke_test import call

ROOT = pathlib.Path(__file__).resolve().parent.parent


def ask(base, model, prompt, temperature):
    start = time.perf_counter()
    resp = call(f"{base}/chat/completions", {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
    })
    secs = time.perf_counter() - start
    return resp["choices"][0]["message"]["content"], secs, resp.get("usage", {})


DEFAULT_TASKS = [ROOT / "evals" / "standards_tasks.jsonl", ROOT / "evals" / "humaneval_subset.jsonl"]


def summarise(task, graded, k):
    n = len(graded)
    scored = [g for g in graded if g is not None]
    base = {"id": task["id"], "suite": task.get("_suite"), "grader": task["grader"]["type"]}
    if not scored:
        status = "needs human grading" if task["grader"]["type"] == "human" else "not graded: run with --allow-exec"
        return {**base, "n": n, "status": status}
    c = sum(scored)
    m = len(scored)
    return {
        **base, "n": m, "passes": c,
        "pass@1": round(c / m, 3),
        f"pass@{k}": round(pass_at_k(m, c, k), 3) if k <= m else None,
        f"pass^{k}": round(pass_pow_k(m, c, k), 3) if k <= m else None,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True)
    p.add_argument("--tasks", action="append", help="task file (JSONL); repeat for several. Default: both packs")
    p.add_argument("--runs", type=int, default=3, help="samples per task (n)")
    p.add_argument("--k", type=int, default=3, help="k for pass@k and pass^k")
    p.add_argument("--temperature", type=float, default=0.2)
    p.add_argument("--allow-exec", action="store_true", help="run code graders (executes model output)")
    p.add_argument("--out-dir", default=str(ROOT / "results"))
    args = p.parse_args()

    base = args.base_url.rstrip("/")
    model = call(f"{base}/models")["data"][0]["id"]
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = pathlib.Path(args.out_dir) / stamp
    out.mkdir(parents=True, exist_ok=True)

    files = args.tasks or [str(f) for f in DEFAULT_TASKS]
    tasks = []
    for name in files:
        suite = pathlib.Path(name).stem
        tasks += [{**json.loads(line), "_suite": suite} for line in open(name) if line.strip()]
    summary, latencies, speeds = [], [], []
    with open(out / "answers.jsonl", "w") as f:
        for task in tasks:
            graded = []
            for run in range(args.runs):
                answer, secs, usage = ask(base, model, task["prompt"], args.temperature)
                result = grade(answer, task["grader"], allow_exec=args.allow_exec)
                graded.append(result["passed"])
                latencies.append(secs)
                tokens = usage.get("completion_tokens")
                if tokens and secs > 0:
                    speeds.append(tokens / secs)
                f.write(json.dumps({
                    "id": task["id"], "run": run, "model": model, "seconds": round(secs, 2),
                    "completion_tokens": usage.get("completion_tokens"),
                    "passed": result["passed"], "detail": result["detail"], "answer": answer,
                }, default=str) + "\n")
            row = summarise(task, graded, args.k)
            summary.append(row)
            print(json.dumps(row))

    report = {
        "model": model, "base_url": base, "runs": args.runs, "k": args.k,
        "temperature": args.temperature, "allow_exec": args.allow_exec,
        "task_files": [pathlib.Path(n).name for n in files],
        "median_seconds": round(statistics.median(latencies), 2) if latencies else None,
        "median_completion_tokens_per_second": round(statistics.median(speeds), 1) if speeds else None,
        "tasks": summary,
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
