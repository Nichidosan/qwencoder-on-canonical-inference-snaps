"""smoke_test.py against a fake OpenAI-compatible server on localhost."""
import contextlib
import json
import sys
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import smoke_test


@contextlib.contextmanager
def fake_snap(models, usage):
    """Serve canned answers; yield the base URL and the list of requests received."""
    received = []

    class Fake(BaseHTTPRequestHandler):
        def _send(self, status, body):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            received.append(("GET", self.path, None))
            self._send(200, {"data": models})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append(("POST", self.path, body))
            self._send(200 if self.path.endswith("/chat/completions") else 404,
                       {"choices": [{"message": {"content": "the answer"}}], **usage})

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Fake) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", received
        finally:
            server.shutdown()


def run_main(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["smoke_test.py", *args])
    smoke_test.main()


def test_main_asks_the_served_model_and_prints_the_answer(monkeypatch, capsys):
    with fake_snap([{"id": "fake-qwen"}], {"usage": {"completion_tokens": 7}}) as (base, received):
        run_main(monkeypatch, "--base-url", base + "/", "--prompt", "hello")
    out = capsys.readouterr().out
    assert "Model: fake-qwen" in out
    assert "the answer" in out
    assert "completion tokens: 7" in out
    assert received[0] == ("GET", "/v1/models", None)
    method, path, body = received[1]
    assert (method, path) == ("POST", "/v1/chat/completions")
    assert body["model"] == "fake-qwen"
    assert body["messages"] == [{"role": "user", "content": "hello"}]


def test_main_reports_missing_usage(monkeypatch, capsys):
    with fake_snap([{"id": "fake-qwen"}], {}) as (base, _):
        run_main(monkeypatch, "--base-url", base)
    assert "completion tokens: n/a" in capsys.readouterr().out


def test_main_stops_when_no_model_is_served(monkeypatch):
    with fake_snap([], {}) as (base, received):
        with pytest.raises(SystemExit, match="No models served"):
            run_main(monkeypatch, "--base-url", base)
    assert [method for method, _, _ in received] == ["GET"]


def test_main_needs_a_base_url(monkeypatch, capsys):
    with pytest.raises(SystemExit) as exit_info:
        run_main(monkeypatch)
    assert exit_info.value.code == 2
    assert "--base-url" in capsys.readouterr().err


def test_call_raises_on_an_http_error():
    with fake_snap([], {}) as (base, _):
        with pytest.raises(urllib.error.HTTPError) as error:
            smoke_test.call(f"{base}/missing", {})
        error.value.close()
    assert error.value.code == 404
