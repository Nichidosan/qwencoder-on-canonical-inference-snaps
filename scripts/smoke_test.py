#!/usr/bin/env python3
"""Smoke test for a local inference snap's OpenAI-compatible API.

Usage:
    python3 scripts/smoke_test.py --base-url http://localhost:<port>/<base-path>

Find the URL with `qwen3-coder status`. Standard library only.
"""
import argparse
import ipaddress
import json
import sys
import time
import urllib.request
from urllib.parse import urlsplit

LOOPBACK = (ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128"))


def _is_local_url(value):
    # urlsplit drops some control characters, and urllib.request unquotes the host,
    # so refuse both rather than check a different host from the one that gets called.
    if any(ch.isspace() or not ch.isprintable() for ch in value):
        return False
    try:
        parts = urlsplit(value)
        _ = parts.port  # raises ValueError unless it is a valid port
        host = parts.hostname or ""
        if parts.scheme not in ("http", "https") or "@" in parts.netloc or "%" in parts.netloc:
            return False
        return host == "localhost" or any(ipaddress.ip_address(host) in net for net in LOOPBACK)
    except ValueError:
        return False


def local_url(value):
    """argparse type for --base-url: accept only an http(s) URL on this machine (ADR 0001)."""
    if not _is_local_url(value):
        raise argparse.ArgumentTypeError(
            f"{value!r} is not a local URL; use http(s) with localhost, 127.0.0.0/8 or [::1]")
    return value


def call(url, payload=None, timeout=300):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", required=True, type=local_url, help="API base URL from `qwen3-coder status`, e.g. http://localhost:8340/v1")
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
