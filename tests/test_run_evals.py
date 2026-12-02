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


class SlowOrBrokenSnap(BaseHTTPRequestHandler):
    """Answers like FakeSnap, but sleeps past the timeout on the BIC task and fails the Luhn task."""
    seen = []

    def _send(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"data": [{"id": "fake-qwen3-coder"}]})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SlowOrBrokenSnap.seen.append(payload)
        prompt = payload["messages"][0]["content"]
        if "is_valid_bic" in prompt:
            import time
            time.sleep(2.5)                       # longer than --request-timeout 1
        if "luhn" in prompt.lower():
            return self._send({"error": {"message": "boom"}}, status=500)
        self._send({"choices": [{"message": {"content": ANSWERS.get(prompt, "No answer.")}}],
                    "usage": {"completion_tokens": 10}})

    def log_message(self, *args):
        pass


@pytest.fixture
def slow_url():
    from http.server import ThreadingHTTPServer
    SlowOrBrokenSnap.seen = []
    with ThreadingHTTPServer(("127.0.0.1", 0), SlowOrBrokenSnap) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/v1"
        server.shutdown()


def test_a_slow_or_failed_answer_is_recorded_and_the_run_goes_on(slow_url, tmp_path, monkeypatch, trusted_code):
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", slow_url, "--runs", "2", "--k", "2",
                                      "--tasks", str(EVALS / "standards_tasks.jsonl"), "--allow-exec",
                                      "--request-timeout", "1", "--max-tokens", "512", "--out-dir", str(tmp_path)])
    main()
    answers = [json.loads(line) for line in next(tmp_path.glob("*/answers.jsonl")).read_text().splitlines()]
    assert len(answers) == 6 * 2                                         # every planned answer is there
    by_id = {}
    for a in answers:
        by_id.setdefault(a["id"], []).append(a)
    assert all(a["passed"] is False and a["detail"] == "request failed: timeout" for a in by_id["bic-format"])
    assert all(a["passed"] is False and a["detail"].startswith("request failed: HTTP 500") for a in by_id["luhn-check"])
    assert all(a["answer"] == "" for a in by_id["bic-format"] + by_id["luhn-check"])
    assert all(a["passed"] is True for a in by_id["iban-check"])
    summary = json.loads(next(tmp_path.glob("*/summary.json")).read_text())
    rows = {r["id"]: r for r in summary["tasks"]}
    assert rows["bic-format"]["pass@1"] == 0.0 and rows["iban-check"]["pass@1"] == 1.0
    assert summary["failed_requests"] == 4


def test_answer_length_and_timeout_are_sent_and_recorded(slow_url, tmp_path, monkeypatch, trusted_code):
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", slow_url, "--runs", "1", "--k", "1",
                                      "--tasks", str(EVALS / "standards_tasks.jsonl"),
                                      "--request-timeout", "1", "--max-tokens", "512", "--out-dir", str(tmp_path)])
    main()
    assert {p["max_tokens"] for p in SlowOrBrokenSnap.seen} == {512}
    plan = json.loads(next(tmp_path.glob("*/run.json")).read_text())
    summary = json.loads(next(tmp_path.glob("*/summary.json")).read_text())
    for report in (plan, summary):
        assert report["max_tokens"] == 512 and report["request_timeout"] == 1


@pytest.mark.parametrize("option, value", [("--max-tokens", "0"), ("--max-tokens", "-5"), ("--request-timeout", "0")])
def test_limits_must_be_positive(option, value, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", "http://127.0.0.1:9/v1", option, value])
    with pytest.raises(SystemExit) as err:
        main()
    assert err.value.code == 2
    assert "unrecognized" not in capsys.readouterr().err                # refused for its value, not as unknown


# --- second pass: repair round and sampling settings --------------------------------------

from run_evals import feedback  # noqa: E402

BIC_TASK = next(t for t in map(json.loads, (EVALS / "standards_tasks.jsonl").read_text().splitlines())
                if t["id"] == "bic-format")
BAD_BIC = "```python\ndef is_valid_bic(bic):\n    return False\n```"


class RepairingSnap(BaseHTTPRequestHandler):
    """Answers BIC wrongly at first; after feedback (a third message) it answers correctly."""
    seen = []

    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"data": [{"id": "fake-qwen3-coder"}]})

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        RepairingSnap.seen.append(payload)
        msgs = payload["messages"]
        prompt = msgs[0]["content"]
        if "is_valid_bic" in prompt:
            content = ref.STANDARDS["bic-format"] if len(msgs) == 3 else BAD_BIC
        else:
            content = ANSWERS.get(prompt, "No answer.")
        self._send({"choices": [{"message": {"content": content}}], "usage": {"completion_tokens": 10}})

    def log_message(self, *args):
        pass


@pytest.fixture
def repair_url():
    from http.server import ThreadingHTTPServer
    RepairingSnap.seen = []
    with ThreadingHTTPServer(("127.0.0.1", 0), RepairingSnap) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/v1"
        server.shutdown()


def run_standards(url, tmp_path, monkeypatch, *extra):
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", url, "--runs", "2", "--k", "2",
                                      "--tasks", str(EVALS / "standards_tasks.jsonl"), "--allow-exec",
                                      "--out-dir", str(tmp_path), *extra])
    main()
    answers = [json.loads(line) for line in next(tmp_path.glob("*/answers.jsonl")).read_text().splitlines()]
    summary = json.loads(next(tmp_path.glob("*/summary.json")).read_text())
    plan = json.loads(next(tmp_path.glob("*/run.json")).read_text())
    return answers, summary, plan


def test_a_repair_round_shows_one_failing_case_and_grades_the_new_answer(repair_url, tmp_path, monkeypatch, trusted_code):
    answers, summary, plan = run_standards(repair_url, tmp_path, monkeypatch, "--repair", "1")
    bic = [a for a in answers if a["id"] == "bic-format"]
    assert len(bic) == 2
    for a in bic:
        assert a["passed"] is True and a["attempts"] == 2
        assert a["first"]["passed"] is False and a["first"]["answer"] == BAD_BIC
    repairs = [p for p in RepairingSnap.seen if len(p["messages"]) == 3]
    assert len(repairs) == 2                                            # only the failed answers were repaired
    assert repairs[0]["messages"][1] == {"role": "assistant", "content": BAD_BIC}
    note = repairs[0]["messages"][2]["content"]
    assert "is_valid_bic('ABCDTR2A')" in note and "True" in note and "False" in note
    assert "ABCDTR2AXXX" not in note                                    # one failing case only
    rows = {r["id"]: r for r in summary["tasks"]}
    assert rows["bic-format"]["pass@1"] == 1.0 and rows["bic-format"]["first_pass@1"] == 0.0
    assert rows["iban-check"]["first_pass@1"] == 1.0
    assert summary["repair"] == 1 and plan["repair"] == 1
    assert all(a["attempts"] == 1 and "first" not in a for a in answers if a["id"] != "bic-format")


def test_no_repair_unless_asked(repair_url, tmp_path, monkeypatch, trusted_code):
    answers, summary, _ = run_standards(repair_url, tmp_path, monkeypatch)
    assert all(len(p["messages"]) == 1 for p in RepairingSnap.seen)
    assert {r["id"]: r for r in summary["tasks"]}["bic-format"]["pass@1"] == 0.0
    assert summary["repair"] == 0 and "first_pass@1" not in summary["tasks"][0]


def test_sampling_settings_are_sent_and_recorded(repair_url, tmp_path, monkeypatch, trusted_code):
    _, summary, plan = run_standards(repair_url, tmp_path, monkeypatch, "--temperature", "0.7", "--top-p", "0.8",
                                     "--top-k", "20", "--repeat-penalty", "1.05")
    sent = RepairingSnap.seen[0]
    assert (sent["temperature"], sent["top_p"], sent["top_k"], sent["repeat_penalty"]) == (0.7, 0.8, 20, 1.05)
    for report in (plan, summary):
        assert report["sampling"] == {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.05}


def test_unset_sampling_settings_are_left_to_the_server(repair_url, tmp_path, monkeypatch, trusted_code):
    run_standards(repair_url, tmp_path, monkeypatch)
    assert not {"top_p", "top_k", "repeat_penalty"} & set(RepairingSnap.seen[0])


def test_feedback_names_the_first_failing_case():
    detail = [{"case": ["ABCDTR2A"], "ok": True, "got": "True"},
              {"case": ["ABCD122A"], "ok": False, "got": "True"},
              {"case": ["ABCDTR2"], "ok": False, "got": "True"}]
    note = feedback(BIC_TASK, detail)
    assert "is_valid_bic('ABCD122A')" in note and "returned True" in note and "expected False" in note
    assert "ABCDTR2'" not in note


def test_feedback_for_an_expected_error():
    task = {"grader": {"type": "code", "entry": "to_minor_units",
                       "cases": [[["1.5", "JPY"], {"raises": "ValueError"}]]}}
    note = feedback(task, [{"case": ["1.5", "JPY"], "ok": False, "got": "150"}])
    assert "to_minor_units('1.5', 'JPY')" in note and "expected it to raise ValueError" in note


@pytest.mark.parametrize("detail, words", [
    ("no code block", "no Python code block"),
    ("timeout", "did not finish"),
    ([{"case": "humaneval", "ok": False, "got": "AssertionError"}], "AssertionError"),
])
def test_feedback_for_other_failures(detail, words):
    task = {"grader": {"type": "humaneval", "entry": "f"}}
    assert words in feedback(task, detail)
