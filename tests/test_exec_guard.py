"""Model code runs only on Linux, and under a memory limit (ADR 0001).

The tests marked `linux` run real code under the real limit, so they are skipped elsewhere.
The others replace the subprocess or the network call, and run on any OS.
"""
import json
import subprocess
import sys

import pytest

import graders
import run_evals
from graders import grade, grade_code

GIB = 1024 ** 3
GRADER = {"type": "code", "entry": "f", "cases": [[[1], True]]}
ANSWER = "```python\ndef f(x):\n    return True\n```"
NOT_LINUX = ["darwin", "win32", "freebsd14", "cygwin"]

linux = pytest.mark.skipif(sys.platform != "linux", reason="RLIMIT_AS can only be tested on Linux")


@pytest.fixture
def started(monkeypatch):
    """Replace the subprocess; return the list of command lines it would have run."""
    commands = []

    def fake_run(cmd, **kwargs):
        commands.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps([{"ok": True}]), stderr="")

    monkeypatch.setattr(graders.subprocess, "run", fake_run)
    return commands


def on_platform(monkeypatch, name):
    monkeypatch.setattr(graders, "HOST_PLATFORM", name, raising=False)


# --- Linux only

@pytest.mark.parametrize("platform", NOT_LINUX)
@pytest.mark.parametrize("kind", ["code", "humaneval"])
def test_model_code_is_refused_outside_linux(monkeypatch, started, platform, kind):
    on_platform(monkeypatch, platform)
    with pytest.raises(RuntimeError, match="Linux"):
        grade(ANSWER, {**GRADER, "type": kind}, allow_exec=True)
    assert started == []


def test_grade_code_cannot_be_called_around_the_check(monkeypatch, started):
    on_platform(monkeypatch, "darwin")
    with pytest.raises(RuntimeError, match="Linux"):
        grade_code(ANSWER, GRADER)
    assert started == []


def test_model_code_runs_on_linux(monkeypatch, started):
    on_platform(monkeypatch, "linux")
    assert grade(ANSWER, GRADER, allow_exec=True)["passed"] is True
    assert len(started) == 1


@pytest.mark.parametrize("answer, grader, passed", [
    (ANSWER, GRADER, None),
    ("a commit", {"type": "rule", "require_all": ["commit"]}, True),
    ("text", {"type": "human", "rubric": "r"}, None),
])
def test_grading_without_execution_works_on_any_os(monkeypatch, started, answer, grader, passed):
    on_platform(monkeypatch, "darwin")
    assert grade(answer, grader)["passed"] is passed
    assert started == []


# --- memory limit

def memory_limit_of(cmd):
    return int(cmd[cmd.index("-c") + 3])


def test_the_default_limit_is_2_gib(monkeypatch, started):
    on_platform(monkeypatch, "linux")
    grade(ANSWER, GRADER, allow_exec=True)
    assert memory_limit_of(started[0]) == 2 * GIB


def test_the_limit_can_be_overridden(monkeypatch, started):
    on_platform(monkeypatch, "linux")
    grade(ANSWER, GRADER, allow_exec=True, memory_bytes=GIB)
    assert memory_limit_of(started[0]) == GIB


@pytest.mark.parametrize("value", [0, -1])
def test_the_limit_cannot_be_switched_off(monkeypatch, started, value):
    on_platform(monkeypatch, "linux")
    with pytest.raises(ValueError):
        grade(ANSWER, GRADER, allow_exec=True, memory_bytes=value)
    assert started == []


def test_the_child_sets_soft_and_hard_limits_before_it_loads_model_code(monkeypatch, started):
    on_platform(monkeypatch, "linux")
    grade(ANSWER, GRADER, allow_exec=True, memory_bytes=GIB)
    source = started[0][started[0].index("-c") + 1]
    assert 0 <= source.find("setrlimit") < source.find("candidate.py")

    calls = []

    class FakeResource:
        RLIMIT_AS = "RLIMIT_AS"

        @staticmethod
        def setrlimit(which, limits):
            calls.append((which, limits))
            raise SystemExit  # stop the child program here, before it reads any file

    monkeypatch.setitem(sys.modules, "resource", FakeResource)
    monkeypatch.setattr(sys, "argv", ["-c", json.dumps(GRADER), str(GIB)])
    with pytest.raises(SystemExit):
        exec(source, {})
    assert calls == [("RLIMIT_AS", (GIB, GIB))]


@linux
def test_code_that_needs_too_much_memory_fails():
    hungry = "```python\ndef f(x):\n    return len(bytearray(512 * 1024 ** 2)) > 0\n```"
    result = grade(hungry, GRADER, allow_exec=True, memory_bytes=256 * 1024 ** 2)
    assert result["passed"] is False
    assert "MemoryError" in str(result["detail"])


@linux
def test_the_same_code_passes_under_the_default_limit():
    hungry = "```python\ndef f(x):\n    return len(bytearray(512 * 1024 ** 2)) > 0\n```"
    assert grade(hungry, GRADER, allow_exec=True)["passed"] is True


@linux
def test_model_code_cannot_raise_its_own_limit():
    raises_limit = ("```python\nimport resource\ndef f(x):\n"
                    "    resource.setrlimit(resource.RLIMIT_AS, (resource.RLIM_INFINITY,) * 2)\n"
                    "    return True\n```")
    result = grade(raises_limit, GRADER, allow_exec=True)
    assert result["passed"] is False
    assert "ValueError" in str(result["detail"])


# --- run_evals.py

class CallMade(Exception):
    """Raised in place of a real request."""


@pytest.fixture
def run_main(monkeypatch, tmp_path):
    def start(*args):
        def stub(url, *rest, **kwargs):
            raise CallMade(url)

        monkeypatch.setattr(run_evals, "call", stub)
        monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", "http://localhost:8340/v1",
                                          "--out-dir", str(tmp_path), *args])
        run_evals.main()

    return start


@pytest.mark.parametrize("platform", NOT_LINUX)
def test_allow_exec_stops_before_any_request_outside_linux(monkeypatch, run_main, capsys, tmp_path, platform):
    on_platform(monkeypatch, platform)
    with pytest.raises(SystemExit) as exit_info:
        run_main("--allow-exec")
    assert exit_info.value.code == 2
    assert "Linux" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_without_allow_exec_any_os_is_fine(monkeypatch, run_main):
    on_platform(monkeypatch, "darwin")
    with pytest.raises(CallMade):
        run_main()


def test_allow_exec_goes_ahead_on_linux(monkeypatch, run_main):
    on_platform(monkeypatch, "linux")
    with pytest.raises(CallMade):
        run_main("--allow-exec")


@pytest.mark.parametrize("value", ["0", "-1", "lots"])
def test_memory_mb_must_be_a_positive_number(run_main, capsys, value):
    with pytest.raises(SystemExit) as exit_info:
        run_main(f"--memory-mb={value}")
    assert exit_info.value.code == 2
    assert "argument --memory-mb:" in capsys.readouterr().err


@pytest.mark.parametrize("args, expected", [([], 2 * GIB), (["--memory-mb", "512"], GIB // 2)])
def test_run_evals_passes_the_limit_on_and_records_it(monkeypatch, run_main, tmp_path, args, expected):
    on_platform(monkeypatch, "linux")
    task = tmp_path / "tasks.jsonl"
    task.write_text(json.dumps({"id": "t", "prompt": "p", "grader": GRADER}) + "\n")
    used = []

    def fake_call(url, payload=None, timeout=None):
        if payload is None:
            return {"data": [{"id": "fake"}]}
        return {"choices": [{"message": {"content": ANSWER}}]}

    def fake_grade(answer, grader, allow_exec=False, memory_bytes=None):
        used.append(memory_bytes)
        return {"passed": True, "detail": []}

    monkeypatch.setattr(run_evals, "grade", fake_grade)
    monkeypatch.setattr(sys, "argv", ["run_evals.py", "--base-url", "http://localhost:8340/v1", "--allow-exec",
                                      "--runs", "1", "--k", "1", "--tasks", str(task),
                                      "--out-dir", str(tmp_path / "out"), *args])
    monkeypatch.setattr(run_evals, "call", fake_call)
    run_evals.main()
    assert used == [expected]
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["memory_mb"] == expected // 1024 ** 2
