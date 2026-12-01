"""measure_snap.py helpers, against a fake /proc tree and a fake local server."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from measure_snap import generation_speed, meminfo_kib, process_rss_kib, tree_bytes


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
