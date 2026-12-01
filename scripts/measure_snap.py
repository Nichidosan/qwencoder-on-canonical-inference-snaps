#!/usr/bin/env python3
"""Record what the snap needs on this machine: version, disk, memory and generation speed.

Usage:
    python3 scripts/measure_snap.py --base-url http://localhost:8340/v1 [--requests 5]

Writes results/<timestamp>/snap_metrics.json and prints it. Run it while the snap's
server is up, after a few warm-up requests. Install time is not measured here:
time the install itself with `time sudo snap install qwen3-coder`.
Standard library only.
"""
import argparse
import datetime
import json
import os
import pathlib
import platform
import shutil
import statistics
import subprocess
import time

from smoke_test import call, local_url

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROMPT = "Write a Python function that returns the n-th Fibonacci number iteratively. Return only code."


def command_output(cmd):
    """Run a read-only command and return its output, or None if it is not available."""
    if shutil.which(cmd[0]) is None:
        return None
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


def tree_bytes(path):
    """Total size of the files under path, without following links. Unreadable files are skipped."""
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def meminfo_kib(proc="/proc"):
    """MemTotal and MemAvailable in KiB, from /proc/meminfo."""
    out = {}
    try:
        for line in open(f"{proc}/meminfo"):
            key, value = line.split(":", 1)
            if key in ("MemTotal", "MemAvailable"):
                out[key] = int(value.split()[0])
    except OSError:
        pass
    return out


def process_rss_kib(pattern, proc="/proc"):
    """Resident memory (VmRSS, KiB) of every process whose command line contains pattern."""
    found = []
    for pid in filter(str.isdigit, os.listdir(proc)):
        try:
            cmdline = open(f"{proc}/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
            if pattern not in cmdline:
                continue
            for line in open(f"{proc}/{pid}/status"):
                if line.startswith("VmRSS:"):
                    found.append({"pid": int(pid), "rss_kib": int(line.split()[1]), "cmd": cmdline.strip()[:120]})
        except OSError:
            continue
    return found


def generation_speed(base, requests, max_tokens):
    """Send the same prompt several times; return per-request seconds and completion tokens per second."""
    model = call(f"{base}/models")["data"][0]["id"]
    rows = []
    for _ in range(requests):
        start = time.perf_counter()
        resp = call(f"{base}/chat/completions", {
            "model": model, "messages": [{"role": "user", "content": PROMPT}],
            "temperature": 0, "max_tokens": max_tokens,
        })
        secs = time.perf_counter() - start
        tokens = resp.get("usage", {}).get("completion_tokens")
        rows.append({"seconds": round(secs, 2), "completion_tokens": tokens,
                     "tokens_per_second": round(tokens / secs, 1) if tokens and secs > 0 else None})
    speeds = [r["tokens_per_second"] for r in rows if r["tokens_per_second"]]
    return {"model": model, "requests": rows,
            "median_tokens_per_second": statistics.median(speeds) if speeds else None,
            "median_seconds": statistics.median(r["seconds"] for r in rows) if rows else None}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", type=local_url, help="API base URL from `qwen3-coder status`; omit to skip the speed test")
    p.add_argument("--requests", type=int, default=5)
    p.add_argument("--max-tokens", type=int, default=256)
    p.add_argument("--process", default="llama", help="text that appears in the server's command line")
    p.add_argument("--paths", nargs="*", default=["/snap/qwen3-coder", "/var/snap/qwen3-coder"])
    p.add_argument("--out-dir", default=str(ROOT / "results"))
    args = p.parse_args()

    report = {
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "machine": {"system": platform.platform(), "cpu": platform.processor() or platform.machine(),
                    "cpus": os.cpu_count(), "memory_kib": meminfo_kib()},
        "snap_list": command_output(["snap", "list", "qwen3-coder"]),
        "snap_status": command_output(["qwen3-coder", "status"]),
        "disk_bytes": {path: tree_bytes(path) for path in args.paths if os.path.exists(path)},
        "server_processes": process_rss_kib(args.process),
    }
    if args.base_url:
        report["speed"] = generation_speed(args.base_url.rstrip("/"), args.requests, args.max_tokens)

    out = pathlib.Path(args.out_dir) / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "snap_metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
