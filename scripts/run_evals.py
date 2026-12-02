#!/usr/bin/env python3
"""Run the eval packs against a local OpenAI-compatible endpoint.

Usage:
    python3 scripts/run_evals.py --base-url http://localhost:8340/v1 --runs 5 [--allow-exec]

By default both packs run: evals/standards_tasks.jsonl and evals/humaneval_subset.jsonl.
Pass --tasks one or more times to choose files. Each task runs --runs times. The plan (tasks and
settings) is saved first to results/<timestamp>/run.json, every answer is added to answers.jsonl as
it arrives, and a summary with pass@1, pass@k and pass^k per task goes to summary.json and stdout.
scripts/lab_ui.py shows these files, live while the run goes.
Code graders execute model output, so they run only with --allow-exec, and only on Linux
(the Ubuntu VM). --memory-mb limits the process that runs the code (default 2048).
Standard library only.
"""
import argparse
import datetime
import json
import pathlib
import statistics
import time
import urllib.error

from graders import MEMORY_LIMIT_BYTES, ExecRefused, grade, pass_at_k, pass_pow_k, require_linux
from smoke_test import call, local_url

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX_TOKENS = 2048          # longer answers are cut off by the server and usually fail their grader
REQUEST_TIMEOUT = 600      # seconds per answer; on the cpu engine 2048 tokens take about 3 minutes


def ask(base, model, prompt, temperature, max_tokens=MAX_TOKENS, timeout=REQUEST_TIMEOUT, sampling=None):
    """One chat request. prompt is the task text, or the whole conversation as a list of messages."""
    messages = [{"role": "user", "content": prompt}] if isinstance(prompt, str) else prompt
    start = time.perf_counter()
    resp = call(f"{base}/chat/completions", {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        **(sampling or {}),
    }, timeout=timeout)
    secs = time.perf_counter() - start
    return resp["choices"][0]["message"]["content"], secs, resp.get("usage", {})


def request_error(exc):
    """A short reason for a request that produced no answer."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} {exc.reason}"
    if isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError):
        return "timeout"
    return f"{type(exc).__name__}: {exc}"


def feedback(task, detail):
    """What a repair round tells the model: the first failing case only, so it cannot hard-code them all."""
    entry = task["grader"].get("entry", "the function")
    if isinstance(detail, list) and detail and all(isinstance(c, dict) for c in detail):
        bad = next((c for c in detail if not c.get("ok")), None)
        if bad is None:
            msg = "Your code failed a test."
        elif bad.get("case") == "humaneval":
            msg = f"The function failed the problem's tests with {bad.get('got')}."
        else:
            args = ", ".join(repr(a) for a in bad["case"])
            expected = next((e for a, e in task["grader"].get("cases", []) if a == bad["case"]), None)
            if isinstance(expected, dict) and "raises" in expected:
                want = f"expected it to raise {expected['raises']}"
            else:
                want = f"expected {expected!r}"
            msg = f"{entry}({args}) returned {bad.get('got')}, {want}."
    elif detail == "no code block":
        msg = "Your answer had no Python code block."
    elif isinstance(detail, str) and "timeout" in detail:
        msg = "Your code did not finish within the time limit."
    elif isinstance(detail, list) and detail:
        msg = f"Your code raised an error: {detail[0]}"
    else:
        msg = f"Your code failed: {detail}"
    return msg + " Fix it and return only one Python code block with the whole corrected function."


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


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise ValueError
    return number


def non_negative_int(value):
    number = int(value)
    if number < 0:
        raise ValueError
    return number


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True, type=local_url, help="local API base URL, e.g. http://localhost:8340/v1")
    p.add_argument("--tasks", action="append", help="task file (JSONL); repeat for several. Default: both packs")
    p.add_argument("--runs", type=int, default=3, help="samples per task (n)")
    p.add_argument("--k", type=int, default=3, help="k for pass@k and pass^k")
    p.add_argument("--temperature", type=float, default=0.2)
    p.add_argument("--max-tokens", type=positive_int, default=MAX_TOKENS,
                   help="longest answer, in tokens (default: %(default)s)")
    p.add_argument("--request-timeout", type=positive_int, default=REQUEST_TIMEOUT,
                   help="seconds to wait for one answer; a timeout counts as a failed answer (default: %(default)s)")
    p.add_argument("--top-p", type=float, help="nucleus sampling; unset leaves the server's default")
    p.add_argument("--top-k", type=positive_int, help="top-k sampling; unset leaves the server's default")
    p.add_argument("--repeat-penalty", type=float, help="llama.cpp repetition penalty; unset leaves the server's default")
    p.add_argument("--repair", type=non_negative_int, default=0,
                   help="after a failed answer, show the model one failing case and let it try again, up to N times")
    p.add_argument("--allow-exec", action="store_true", help="run code graders (executes model output); Linux only")
    p.add_argument("--memory-mb", type=positive_int, default=MEMORY_LIMIT_BYTES // 1024 ** 2,
                   help="memory limit for the process that runs model code, in MiB (default: %(default)s)")
    p.add_argument("--out-dir", default=str(ROOT / "results"))
    args = p.parse_args()
    if args.allow_exec:
        try:
            require_linux()
        except ExecRefused as exc:
            p.error(f"--allow-exec: {exc}")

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
    started = datetime.datetime.now().isoformat(timespec="seconds")
    extra = {name: value for name, value in (("top_p", args.top_p), ("top_k", args.top_k),
                                             ("repeat_penalty", args.repeat_penalty)) if value is not None}
    settings = {
        "model": model, "base_url": base, "runs": args.runs, "k": args.k,
        "temperature": args.temperature, "sampling": {"temperature": args.temperature, **extra},
        "repair": args.repair, "max_tokens": args.max_tokens,
        "request_timeout": args.request_timeout, "allow_exec": args.allow_exec,
        "memory_mb": args.memory_mb,
        "task_files": [pathlib.Path(n).name for n in files],
    }
    # The plan is written first and each answer is flushed, so scripts/lab_ui.py can follow the run live.
    (out / "run.json").write_text(json.dumps({
        "started": started, **settings, "planned_answers": len(tasks) * args.runs,
        "tasks": [{"id": t["id"], "suite": t["_suite"], "grader": t["grader"]["type"],
                   "category": t.get("category")} for t in tasks],
    }, indent=2))
    summary, latencies, speeds, failed_requests = [], [], [], 0
    with open(out / "answers.jsonl", "w") as f:
        for task in tasks:
            graded, firsts = [], []
            for run in range(args.runs):
                messages = [{"role": "user", "content": task["prompt"]}]
                first, attempts = None, 0
                while True:
                    attempts += 1
                    start = time.perf_counter()
                    try:
                        answer, secs, usage = ask(base, model, messages, args.temperature, max_tokens=args.max_tokens,
                                                  timeout=args.request_timeout, sampling=extra)
                    except (OSError, ValueError, KeyError, IndexError) as exc:   # network, timeout, bad JSON or shape
                        # One slow or broken answer must not end a long run: it counts as failed.
                        failed_requests += 1
                        answer, secs, usage = "", time.perf_counter() - start, {}
                        result = {"passed": False, "detail": f"request failed: {request_error(exc)}"}
                        requested = False
                    else:
                        result = grade(answer, task["grader"], allow_exec=args.allow_exec,
                                       memory_bytes=args.memory_mb * 1024 ** 2)
                        latencies.append(secs)
                        tokens = usage.get("completion_tokens")
                        if tokens and secs > 0:
                            speeds.append(tokens / secs)
                        requested = True
                    if first is None:
                        first = {"passed": result["passed"], "detail": result["detail"], "answer": answer,
                                 "seconds": round(secs, 2), "completion_tokens": usage.get("completion_tokens")}
                    if not requested or result["passed"] is not False or attempts > args.repair:
                        break
                    messages = messages + [{"role": "assistant", "content": answer},
                                           {"role": "user", "content": feedback(task, result["detail"])}]
                graded.append(result["passed"])
                firsts.append(first["passed"])
                record = {
                    "id": task["id"], "run": run, "model": model, "seconds": round(secs, 2),
                    "completion_tokens": usage.get("completion_tokens"),
                    "passed": result["passed"], "detail": result["detail"], "answer": answer,
                    "attempts": attempts,
                }
                if attempts > 1:
                    record["first"] = first
                f.write(json.dumps(record, default=str) + "\n")
                f.flush()
            row = summarise(task, graded, args.k)
            if args.repair and "pass@1" in row:
                row["first_pass@1"] = summarise(task, firsts, args.k).get("pass@1")
            summary.append(row)
            print(json.dumps(row))

    report = {
        **settings,
        "started": started, "finished": datetime.datetime.now().isoformat(timespec="seconds"),
        "failed_requests": failed_requests,
        "median_seconds": round(statistics.median(latencies), 2) if latencies else None,
        "median_completion_tokens_per_second": round(statistics.median(speeds), 1) if speeds else None,
        "tasks": summary,
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
