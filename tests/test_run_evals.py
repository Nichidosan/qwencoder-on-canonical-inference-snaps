"""End to end: run_evals.py against a fake OpenAI-compatible server on localhost."""
import json
import pathlib
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import reference_answers as ref
from run_evals import main, summarise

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


@pytest.fixture
def base_url():
    with HTTPServer(("127.0.0.1", 0), FakeSnap) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/v1"
        server.shutdown()


def test_end_to_end(base_url, tmp_path, monkeypatch, trusted_code):
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", base_url, "--runs", "3", "--k", "2",
                                      "--allow-exec", "--out-dir", str(tmp_path)])
    main()
    check_results(tmp_path)


@pytest.mark.skipif(sys.platform != "linux", reason="model code runs only on Linux")
def test_end_to_end_as_a_command(base_url, tmp_path):
    script = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "run_evals.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--base-url", base_url,
         "--runs", "3", "--k", "2", "--allow-exec", "--out-dir", str(tmp_path)],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    check_results(tmp_path)


def check_results(tmp_path):
    plan = json.loads(next(tmp_path.glob("*/run.json")).read_text())
    assert plan["planned_answers"] == 26 * 3 and plan["runs"] == 3
    assert plan["tasks"][0]["id"] == "iban-check" and plan["tasks"][0]["suite"] == "standards_tasks"
    assert plan["tasks"][-1]["suite"] == "humaneval_subset"
    summary = json.loads(next(tmp_path.glob("*/summary.json")).read_text())
    assert summary["started"] == plan["started"] and summary["finished"] >= summary["started"]
    rows = {r["id"]: r for r in summary["tasks"]}
    assert len(rows) == 26
    assert rows["bic-format"]["pass@1"] == 0.0
    assert all(r["pass@1"] == 1.0 for i, r in rows.items() if i != "bic-format")
    assert rows["humaneval-0"]["suite"] == "humaneval_subset"
    assert summary["median_completion_tokens_per_second"] > 0


@pytest.mark.parametrize("kind, status", [
    ("human", "needs human grading"),
    ("code", "not graded: run with --allow-exec"),
])
def test_summary_says_why_a_task_has_no_score(kind, status):
    row = summarise({"id": "t", "grader": {"type": kind}}, [None, None], 2)
    assert row["status"] == status
    assert row["n"] == 2
    assert "pass@1" not in row


def test_plan_and_answers_are_on_disk_while_the_run_goes(base_url, tmp_path, monkeypatch, trusted_code):
    """The UI follows a run live: run.json exists before the first answer, and each answer is
    on disk before the next request."""
    import run_evals
    seen = []
    real_ask = run_evals.ask

    def watching_ask(*args, **kwargs):
        run_dir = next(tmp_path.glob("*"))
        lines = (run_dir / "answers.jsonl").read_text().count("\n") if (run_dir / "answers.jsonl").exists() else 0
        seen.append(((run_dir / "run.json").exists(), lines))
        return real_ask(*args, **kwargs)

    monkeypatch.setattr(run_evals, "ask", watching_ask)
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", base_url, "--runs", "2", "--k", "2",
                                      "--tasks", str(EVALS / "standards_tasks.jsonl"), "--out-dir", str(tmp_path)])
    main()
    assert all(has_plan for has_plan, _ in seen)
    assert [lines for _, lines in seen] == list(range(len(seen)))
