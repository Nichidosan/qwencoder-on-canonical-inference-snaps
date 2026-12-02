#!/usr/bin/env python3
"""Lab UI: a page that shows the eval runs and snap measurements in results/, live while a run goes.

Usage:
    python3 scripts/lab_ui.py                      # serve on http://127.0.0.1:8350
    python3 scripts/lab_ui.py --export site/       # one static page of the finished runs

The server reads results/ and nothing else, answers GET only, and listens only on a loopback
address (ADR 0003). It makes no network calls. On a Mac, results/ is the folder the Ubuntu VM
writes to through the mount, so the page follows a run inside the VM.
The page itself is ui/index.html, ui/app.css and ui/app.js; the export inlines all three and the
data into one file that works without a server. Standard library only.
"""
import argparse
import datetime
import ipaddress
import json
import pathlib
import re
import socket
import statistics
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from smoke_test import LOOPBACK

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "ui"
RUN_ID = re.compile(r"\d{8}-\d{6}")     # the folder names that run_evals.py and measure_snap.py write
STALE_SECONDS = 900                     # an answer on the cpu engine can take minutes
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


# --- reading results ---------------------------------------------------------------------

def read_json(path):
    try:
        return json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError):
        return None


def read_jsonl(path):
    """Rows of a JSONL file. A line that does not parse (one still being written) is skipped."""
    rows = []
    try:
        lines = pathlib.Path(path).read_text().splitlines()
    except OSError:
        return rows
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _state(passed):
    return {True: "pass", False: "fail"}.get(passed, "ungraded")


def progress(manifest, answers):
    """Answers done of planned, a pass / fail / pending cell per task and run, and time left."""
    if manifest and manifest.get("tasks"):
        runs = int(manifest.get("runs") or 1)
        tasks = manifest["tasks"]
        planned = int(manifest.get("planned_answers") or len(tasks) * runs)
    else:                                   # older runs wrote no plan: show what is there
        counts = {}
        for a in answers:
            counts[a["id"]] = counts.get(a["id"], 0) + 1
        runs = max(counts.values(), default=0)
        tasks = [{"id": i, "suite": None, "grader": None, "category": None} for i in counts]
        planned = len(answers)

    rows = {t["id"]: {**t, "runs": ["pending"] * runs, "passes": 0, "graded": 0} for t in tasks}
    for a in answers:
        row = rows.setdefault(a["id"], {"id": a["id"], "suite": None, "grader": None, "category": None,
                                        "runs": ["pending"] * runs, "passes": 0, "graded": 0})
        run = a.get("run", 0)
        while run >= len(row["runs"]):
            row["runs"].append("pending")
        row["runs"][run] = _state(a.get("passed"))
        if a.get("passed") is not None:
            row["graded"] += 1
            row["passes"] += bool(a["passed"])

    secs = [a["seconds"] for a in answers if isinstance(a.get("seconds"), (int, float))]
    speeds = [a["completion_tokens"] / a["seconds"] for a in answers
              if isinstance(a.get("completion_tokens"), (int, float)) and isinstance(a.get("seconds"), (int, float))
              and a["seconds"] > 0]
    median = statistics.median(secs) if secs else None
    left = max(planned - len(answers), 0)
    states = [_state(a.get("passed")) for a in answers]
    return {
        "done": len(answers), "planned": planned,
        "passed": states.count("pass"), "failed": states.count("fail"), "ungraded": states.count("ungraded"),
        "median_seconds": median,
        "median_tokens_per_second": round(statistics.median(speeds), 1) if speeds else None,
        "eta_seconds": round(median * left) if median is not None else None,
        "tasks": list(rows.values()),
    }


def run_status(run_dir, now=None):
    """done (summary written), running (written to in the last STALE_SECONDS) or stopped."""
    d = pathlib.Path(run_dir)
    if (d / "summary.json").exists() or (d / "snap_metrics.json").exists():
        return "done"
    times = [f.stat().st_mtime for f in (d / "answers.jsonl", d / "run.json") if f.exists()]
    now = time.time() if now is None else now
    return "running" if times and now - max(times) <= STALE_SECONDS else "stopped"


def _kind(d):
    if any((d / f).exists() for f in ("run.json", "answers.jsonl", "summary.json")):
        return "evals"
    if (d / "snap_metrics.json").exists():
        return "snap"
    return None


def load_run(results, run_id):
    """Everything about one run, or None for an unknown folder or anything that is not a run id."""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        return None
    d = pathlib.Path(results) / run_id
    kind = _kind(d) if d.is_dir() else None
    if kind is None:
        return None
    run = {"id": run_id, "kind": kind, "status": run_status(d)}
    if kind == "snap":
        run["metrics"] = read_json(d / "snap_metrics.json")
        return run
    run["manifest"] = read_json(d / "run.json")
    run["answers"] = read_jsonl(d / "answers.jsonl")
    run["summary"] = read_json(d / "summary.json")
    run["progress"] = progress(run["manifest"], run["answers"])
    return run


def list_runs(results):
    """Short entries for every run folder, newest first."""
    base = pathlib.Path(results)
    if not base.is_dir():
        return []
    out = []
    for d in sorted((p for p in base.iterdir() if p.is_dir() and RUN_ID.fullmatch(p.name)), reverse=True):
        run = load_run(base, d.name)
        if run is None:
            continue
        entry = {"id": run["id"], "kind": run["kind"], "status": run["status"]}
        if run["kind"] == "evals":
            meta = run["manifest"] or run["summary"] or {}
            p = run["progress"]
            entry.update(model=meta.get("model"), started=meta.get("started"), done=p["done"],
                         planned=p["planned"], passed=p["passed"], failed=p["failed"])
        else:
            metrics = run["metrics"] or {}
            entry.update(started=metrics.get("date"),
                         tokens_per_second=(metrics.get("speed") or {}).get("median_tokens_per_second"))
        out.append(entry)
    return out


# --- local server ------------------------------------------------------------------------

def loopback_host(value):
    """argparse type for --host: localhost or a loopback address only (ADR 0003)."""
    try:
        if value == "localhost" or any(ipaddress.ip_address(value) in net for net in LOOPBACK):
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(f"{value!r} is not a loopback address; use 127.0.0.1, ::1 or localhost")


def make_server(results, host, port):
    results = pathlib.Path(results)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, ctype):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data):
            self._send(200, json.dumps(data, default=str).encode(), "application/json")

        def _not_found(self):
            self._send(404, b'{"error": "not found"}', "application/json")

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path in STATIC:
                name, ctype = STATIC[path]
                return self._send(200, (UI_DIR / name).read_bytes(), ctype)
            if path == "/api/runs":
                return self._json({"runs": list_runs(results), "now": time.time()})
            if path.startswith("/api/runs/"):
                run = load_run(results, path[len("/api/runs/"):])
                return self._json(run) if run else self._not_found()
            return self._not_found()

        def _read_only(self):
            self._send(405, b'{"error": "read-only"}', "application/json")

        do_POST = do_PUT = do_PATCH = do_DELETE = _read_only

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        daemon_threads = True

    return Server((host, port), Handler)


# --- static export -----------------------------------------------------------------------

def _script_safe(text):
    """JSON that cannot end the <script> element it sits in."""
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def export_site(results, out_dir):
    """Write out_dir/index.html: the page, its CSS and JS, and every finished run, in one file."""
    runs = [load_run(results, r["id"]) for r in list_runs(results) if r["status"] == "done"]
    data = {"generated": datetime.datetime.now().isoformat(timespec="seconds"), "runs": runs}
    page = (UI_DIR / "index.html").read_text()
    page = page.replace('<link rel="stylesheet" href="app.css">',
                        "<style>\n" + (UI_DIR / "app.css").read_text() + "\n</style>")
    page = page.replace('<script src="app.js"></script>',
                        '<script id="lab-data" type="application/json">' + _script_safe(json.dumps(data, default=str))
                        + "</script>\n<script>\n" + (UI_DIR / "app.js").read_text() + "\n</script>")
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page)
    return out / "index.html"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--host", type=loopback_host, default="127.0.0.1", help="loopback address to listen on")
    p.add_argument("--port", type=int, default=8350)
    p.add_argument("--results", default=str(ROOT / "results"), help="results folder to show")
    p.add_argument("--export", metavar="DIR", help="write a static page of the finished runs to DIR and exit")
    args = p.parse_args(argv)

    if args.export:
        print(f"Wrote {export_site(args.results, args.export)}")
        return
    server = make_server(args.results, args.host, args.port)
    host = f"[{args.host}]" if ":" in args.host else args.host
    print(f"Lab UI on http://{host}:{server.server_port}  (results: {args.results}; Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
