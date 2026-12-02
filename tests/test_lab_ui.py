"""Lab UI: reads results/ and shows eval runs, live while they run (ADR 0003).

Journeys:
- As the person running a long CPU eval, I want answers done of planned, pass and fail per task
  as they arrive, and the time left, so I can follow the run live.
- As a reader of the published lab, I want a static page of finished runs that shows the model's
  answers safely, without a server.
- As the maintainer, I want the UI server to stay on this machine and read-only: loopback only,
  and only result files reached through validated run ids.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

import pytest

import lab_ui

TASKS = [
    {"id": "iban-check", "suite": "standards_tasks", "grader": "code", "category": "payments"},
    {"id": "humaneval-0", "suite": "humaneval_subset", "grader": "humaneval", "category": None},
]


def write_run(results, run_id, answers, runs=3, summary=None, manifest=True, age=0):
    d = results / run_id
    d.mkdir(parents=True)
    if manifest:
        (d / "run.json").write_text(json.dumps({
            "started": "2026-12-02T10:00:00", "model": "qwen3-coder-30b-a3b", "runs": runs, "k": 3,
            "tasks": TASKS, "planned_answers": len(TASKS) * runs,
        }))
    (d / "answers.jsonl").write_text("".join(json.dumps(a) + "\n" for a in answers))
    if summary is not None:
        (d / "summary.json").write_text(json.dumps(summary))
    if age:
        old = time.time() - age
        for f in d.iterdir():
            os.utime(f, (old, old))
    return d


def answer(task_id, run, passed, seconds=10.0, text="```python\ndef f():\n    return 1\n```"):
    return {"id": task_id, "run": run, "passed": passed, "seconds": seconds,
            "completion_tokens": 100, "detail": [], "answer": text}


# --- reading results ---------------------------------------------------------------------

def test_read_jsonl_skips_a_line_that_is_still_being_written(tmp_path):
    f = tmp_path / "answers.jsonl"
    f.write_text(json.dumps({"id": "a"}) + "\n" + '{"id": "b", "ans')
    assert lab_ui.read_jsonl(f) == [{"id": "a"}]


def test_read_jsonl_of_a_missing_file_is_empty(tmp_path):
    assert lab_ui.read_jsonl(tmp_path / "nope.jsonl") == []


def test_progress_counts_answers_against_the_plan():
    answers = [answer("iban-check", 0, True), answer("iban-check", 1, False),
               answer("iban-check", 2, True), answer("humaneval-0", 0, None)]
    p = lab_ui.progress({"tasks": TASKS, "runs": 3, "planned_answers": 6}, answers)
    assert (p["done"], p["planned"]) == (4, 6)
    assert (p["passed"], p["failed"], p["ungraded"]) == (2, 1, 1)
    rows = {t["id"]: t for t in p["tasks"]}
    assert rows["iban-check"]["runs"] == ["pass", "fail", "pass"]
    assert rows["humaneval-0"]["runs"] == ["ungraded", "pending", "pending"]
    assert rows["iban-check"]["suite"] == "standards_tasks"


def test_progress_estimates_time_left_from_the_median_answer_time():
    answers = [answer("iban-check", r, True, seconds=s) for r, s in enumerate([10, 20, 90])]
    p = lab_ui.progress({"tasks": TASKS, "runs": 3, "planned_answers": 6}, answers)
    assert p["median_seconds"] == 20
    assert p["eta_seconds"] == 60          # 3 answers left x 20 s


def test_progress_of_an_old_run_without_a_plan_uses_its_answers():
    answers = [answer("iban-check", 0, True), answer("iban-check", 1, True)]
    p = lab_ui.progress(None, answers)
    assert (p["done"], p["planned"]) == (2, 2)
    assert p["tasks"][0]["runs"] == ["pass", "pass"]


@pytest.mark.parametrize("summary, age, status", [
    ({"tasks": []}, 0, "done"),
    (None, 0, "running"),
    (None, lab_ui.STALE_SECONDS + 60, "stopped"),
])
def test_run_status(tmp_path, summary, age, status):
    d = write_run(tmp_path, "20261202-100000", [answer("iban-check", 0, True)], summary=summary, age=age)
    assert lab_ui.run_status(d) == status


def test_list_runs_newest_first_with_snap_measurements(tmp_path):
    write_run(tmp_path, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": []})
    write_run(tmp_path, "20261202-110000", [answer("iban-check", 0, True)])
    m = tmp_path / "20261202-090000"
    m.mkdir()
    (m / "snap_metrics.json").write_text(json.dumps({"date": "2026-12-02T09:00:00"}))
    (tmp_path / "notes").mkdir()                      # not a run id: ignored
    runs = lab_ui.list_runs(tmp_path)
    assert [r["id"] for r in runs] == ["20261202-110000", "20261202-100000", "20261202-090000"]
    assert [r["kind"] for r in runs] == ["evals", "evals", "snap"]
    assert runs[0]["status"] == "running"
    assert runs[0]["done"] == 1 and runs[0]["planned"] == 6


def test_list_runs_of_a_missing_folder_is_empty(tmp_path):
    assert lab_ui.list_runs(tmp_path / "results") == []


def test_load_run_returns_plan_answers_summary_and_progress(tmp_path):
    write_run(tmp_path, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": [{"id": "x"}]})
    run = lab_ui.load_run(tmp_path, "20261202-100000")
    assert run["manifest"]["model"] == "qwen3-coder-30b-a3b"
    assert run["answers"][0]["id"] == "iban-check"
    assert run["summary"] == {"tasks": [{"id": "x"}]}
    assert run["progress"]["done"] == 1
    assert run["status"] == "done"


@pytest.mark.parametrize("run_id", ["..", "../outside", "../20261202-100000", "20261202-100000/../../outside",
                                    "", "abc", "20261202-1000000", "20261202-100000/"])
def test_load_run_refuses_anything_but_a_run_id(tmp_path, run_id):
    results = tmp_path / "results"
    write_run(results, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": []})
    write_run(tmp_path, "outside", [answer("iban-check", 0, True)], summary={"tasks": []})            # looks like a run
    write_run(tmp_path, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": []})    # same id, outside results/
    assert lab_ui.load_run(results, run_id) is None


def test_load_run_of_an_unknown_id_is_none(tmp_path):
    assert lab_ui.load_run(tmp_path, "20261202-100000") is None


# --- local server ------------------------------------------------------------------------

@pytest.fixture
def server(tmp_path):
    write_run(tmp_path, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": []})
    srv = lab_ui.make_server(tmp_path, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def get(url):
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read()


def test_server_serves_the_page_and_its_files(server):
    status, ctype, body = get(server + "/")
    assert status == 200 and ctype.startswith("text/html") and b"app.js" in body
    assert get(server + "/app.js")[1].startswith("text/javascript")
    assert get(server + "/app.css")[1].startswith("text/css")


def test_server_api_lists_and_returns_runs(server):
    _, ctype, body = get(server + "/api/runs")
    assert ctype.startswith("application/json")
    assert json.loads(body)["runs"][0]["id"] == "20261202-100000"
    run = json.loads(get(server + "/api/runs/20261202-100000")[2])
    assert run["progress"]["done"] == 1


@pytest.mark.parametrize("path", ["/api/runs/..%2F..%2Fetc", "/api/runs/nope", "/README.md",
                                  "/../scripts/lab_ui.py", "/api/other"])
def test_server_answers_404_outside_its_files(server, path):
    with pytest.raises(urllib.error.HTTPError) as err:
        get(server + path)
    assert err.value.code == 404


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_server_is_read_only(server, method):
    req = urllib.request.Request(server + "/api/runs/20261202-100000", data=b"{}", method=method)
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(req, timeout=10)
    assert err.value.code == 405                                       # refused on purpose, not just unknown


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.10", "example.com", "::"])
def test_cli_refuses_a_host_that_is_not_loopback(tmp_path, host):
    with pytest.raises(SystemExit) as err:
        lab_ui.main(["--host", host, "--results", str(tmp_path)])
    assert err.value.code == 2


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_hosts_are_accepted(host):
    assert lab_ui.loopback_host(host) == host


# --- static export -----------------------------------------------------------------------

HOSTILE = "</script><script>alert(1)</script>"
DATA_TAG = '<script id="lab-data" type="application/json">'


def test_export_writes_one_self_contained_page(tmp_path):
    results = tmp_path / "results"
    write_run(results, "20261202-100000", [answer("iban-check", 0, False, text=HOSTILE)], summary={"tasks": []})
    out = lab_ui.export_site(results, tmp_path / "site")
    html = out.read_text()
    assert out.name == "index.html"
    assert '<script src="app.js">' not in html and "<style>" in html   # inlined, no extra files
    assert HOSTILE not in html                                          # cannot close the data block
    start = html.index(DATA_TAG) + len(DATA_TAG)
    data = json.loads(html[start:html.index("</script>", start)])
    assert data["runs"][0]["answers"][0]["answer"] == HOSTILE           # but the answer is intact


def test_export_skips_unfinished_runs(tmp_path):
    results = tmp_path / "results"
    write_run(results, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": []})
    write_run(results, "20261202-110000", [answer("iban-check", 0, True)])          # still running
    html = lab_ui.export_site(results, tmp_path / "site").read_text()
    assert "20261202-100000" in html and "20261202-110000" not in html


def test_cli_export(tmp_path, capsys):
    results = tmp_path / "results"
    write_run(results, "20261202-100000", [answer("iban-check", 0, True)], summary={"tasks": []})
    lab_ui.main(["--results", str(results), "--export", str(tmp_path / "site")])
    assert (tmp_path / "site" / "index.html").exists()
    assert "index.html" in capsys.readouterr().out
