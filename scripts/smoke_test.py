#!/usr/bin/env python3
"""Smoke test for a local inference snap's OpenAI-compatible API.

Usage:
    python3 scripts/smoke_test.py --base-url http://localhost:<port>/<base-path>

Find the URL with `qwen3-coder status`. Standard library only.
"""
import argparse
import json
import sys
import time
import urllib.request


def call(url, payload=None, timeout=300):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True, help="API base URL from `qwen3-coder status`, e.g. http://localhost:8340/v1")
    p.add_argument("--prompt", default="Write a Java method that checks an IBAN with the mod-97 rule.")
    args = p.parse_args()
    base = args.base_url.rstrip("/")

    models = call(f"{base}/models").get("data", [])
    if not models:
        sys.exit("No models served. Run `qwen3-coder status`.")
    model = models[0]["id"]
    print(f"Model: {model}")

    start = time.perf_counter()
    out = call(f"{base}/chat/completions", {
        "model": model,
        "messages": [{"role": "user", "content": args.prompt}],
        "temperature": 0.2,
    })
    secs = time.perf_counter() - start
    usage = out.get("usage", {})
    print(out["choices"][0]["message"]["content"])
    print(f"\n--- {secs:.1f}s, completion tokens: {usage.get('completion_tokens', 'n/a')}")


if __name__ == "__main__":
    main()
