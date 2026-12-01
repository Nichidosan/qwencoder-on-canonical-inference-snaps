"""End to end: run_evals.py against a fake OpenAI-compatible server on localhost."""
import json
import pathlib
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import reference_answers as ref

EVALS = pathlib.Path(__file__).resolve().parent.parent / "evals"
HUMANEVAL = [json.loads(line) for line in (EVALS / "humaneval_subset.jsonl").read_text().splitlines()]
# prompt -> known-good answer; the fake server returns it, except for one task it answers badly
ANSWERS = {t["prompt"]: "```python\n" + t["grader"]["prompt"] + t["reference"] + "```" for t in HUMANEVAL}
for t in map(json.loads, (EVALS / "standards_tasks.jsonl").read_text().splitlines()):
    ANSWERS[t["prompt"]] = ref.STANDARDS[t["id"]]
ANSWERS[next(p for p in ANSWERS if "is_valid_bic" in p)] = "No code, sorry."


class FakeSnap(BaseHTTPRequestHandler):
    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"data": [{"id": "fake-qwen3-coder"}]})

    def do_POST(self):
        prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][0]["content"]
        self._send({"choices": [{"message": {"content": ANSWERS.get(prompt, "No answer.")}}],
                    "usage": {"completion_tokens": 10}})

    def log_message(self, *args):
        pass


def test_end_to_end(tmp_path):
    server = HTTPServer(("127.0.0.1", 0), FakeSnap)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    script = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "run_evals.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--base-url", f"http://127.0.0.1:{server.server_port}/v1",
         "--runs", "3", "--k", "2", "--allow-exec", "--out-dir", str(tmp_path)],
        capture_output=True, text=True, timeout=120,
    )
    server.shutdown()
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(next(tmp_path.glob("*/summary.json")).read_text())
    rows = {r["id"]: r for r in summary["tasks"]}
    assert len(rows) == 26
    assert rows["bic-format"]["pass@1"] == 0.0
    assert all(r["pass@1"] == 1.0 for i, r in rows.items() if i != "bic-format")
    assert rows["humaneval-0"]["suite"] == "humaneval_subset"
    assert summary["median_completion_tokens_per_second"] > 0
