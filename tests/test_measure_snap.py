"""measure_snap.py helpers, against a fake /proc tree and a fake local server."""
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import measure_snap
from measure_snap import command_output, generation_speed, meminfo_kib, process_rss_kib, tree_bytes


def fake_proc(tmp_path):
    (tmp_path / "meminfo").write_text("MemTotal:       32768000 kB\nMemFree: 1 kB\nMemAvailable:   20000000 kB\n")
    for pid, cmd, rss in (("101", b"/snap/qwen3-coder/x/llama-server\0--port\0008340", 19000000), ("102", b"bash", 4000)):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "cmdline").write_bytes(cmd)
        (tmp_path / pid / "status").write_text(f"Name: x\nVmRSS:\t{rss} kB\n")
    return tmp_path


def test_meminfo(tmp_path):
    assert meminfo_kib(str(fake_proc(tmp_path))) == {"MemTotal": 32768000, "MemAvailable": 20000000}


def test_process_rss_finds_only_the_server(tmp_path):
    found = process_rss_kib("llama", str(fake_proc(tmp_path)))
    assert [(f["pid"], f["rss_kib"]) for f in found] == [(101, 19000000)]


def test_tree_bytes(tmp_path):
    (tmp_path / "a").write_bytes(b"x" * 10)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b").write_bytes(b"y" * 5)
    assert tree_bytes(str(tmp_path)) == 15


class Fake(BaseHTTPRequestHandler):
    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"data": [{"id": "fake"}]})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self._send({"choices": [{"message": {"content": "x"}}], "usage": {"completion_tokens": 50}})

    def log_message(self, *args):
        pass


def test_generation_speed():
    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    result = generation_speed(f"http://127.0.0.1:{server.server_port}/v1", 3, 64)
    server.shutdown()
    assert len(result["requests"]) == 3
    assert result["median_tokens_per_second"] > 0


def test_meminfo_is_empty_when_proc_is_missing(tmp_path):
    assert meminfo_kib(str(tmp_path / "absent")) == {}


def test_process_rss_skips_a_process_that_has_gone(tmp_path):
    proc = fake_proc(tmp_path)
    (proc / "103").mkdir()  # listed, but its files are gone by the time they are read
    assert [f["pid"] for f in process_rss_kib("llama", str(proc))] == [101]


def test_command_output_returns_the_text():
    assert command_output([sys.executable, "-c", "print(' hello ')"]) == "hello"


def test_command_output_is_none_when_the_command_is_missing():
    assert command_output(["no-such-command-on-this-machine"]) is None


@pytest.mark.parametrize("error", [OSError("refused"), subprocess.TimeoutExpired("cmd", 30)])
def test_command_output_is_none_when_the_command_fails(monkeypatch, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(measure_snap.subprocess, "run", fail)
    assert command_output([sys.executable]) is None


@pytest.fixture
def run_main(monkeypatch, tmp_path):
    """Run main() on a machine without the snap; return the report it saved."""
    def start(*args):
        out = tmp_path / "results"
        monkeypatch.setattr(measure_snap, "command_output", lambda cmd: " ".join(cmd))
        monkeypatch.setattr(measure_snap, "process_rss_kib", lambda pattern: [{"cmd": pattern}])
        monkeypatch.setattr(sys, "argv", ["measure_snap.py", "--out-dir", str(out), *args])
        measure_snap.main()
        return json.loads(next(out.glob("*/snap_metrics.json")).read_text())

    return start


def test_main_without_a_base_url_skips_the_speed_test(run_main, tmp_path):
    snap = tmp_path / "snap"
    snap.mkdir()
    (snap / "file").write_bytes(b"x" * 12)
    report = run_main("--process", "llama", "--paths", str(snap), str(tmp_path / "absent"))
    assert "speed" not in report
    assert report["disk_bytes"] == {str(snap): 12}
    assert report["snap_list"] == "snap list qwen3-coder"
    assert report["server_processes"] == [{"cmd": "llama"}]


def test_main_with_a_base_url_records_the_speed(run_main, capsys):
    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    report = run_main("--base-url", f"http://127.0.0.1:{server.server_port}/v1/", "--requests", "2", "--paths")
    server.shutdown()
    assert report["speed"]["model"] == "fake"
    assert len(report["speed"]["requests"]) == 2
    assert "Saved to" in capsys.readouterr().out
