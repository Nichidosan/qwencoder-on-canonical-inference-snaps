"""Every script must refuse a --base-url that is not on this machine, before it sends anything.

The network call is replaced by a stub, so these tests never contact another host,
even when a script lacks the check.
"""
import sys

import pytest

import measure_snap
import run_evals
import smoke_test

SCRIPTS = [smoke_test, run_evals, measure_snap]

LOCAL = [
    "http://localhost:8340/v1",
    "http://LOCALHOST:8340/v1",
    "https://localhost/v1",
    "http://127.0.0.1:8340/v1",
    "http://127.1.2.3:8340/v1",
    "http://[::1]:8340/v1",
    "http://localhost:8340/v1/",
]

NOT_LOCAL = [
    "https://api.example.com/v1",
    "http://192.0.2.10:8340/v1",               # RFC 5737 documentation address
    "http://0.0.0.0:8340/v1",
    "http://[2001:db8::1]:8340/v1",            # RFC 3849 documentation address
    "http://[::ffff:192.0.2.10]:8340/v1",
    "http://localhost.example.com/v1",
    "http://127.0.0.1.example.com/v1",
    "http://localhost@example.com/v1",         # userinfo, not the host
    "http://user:pw@localhost:8340/v1",        # credentials have no use here
    "http://example.com#@localhost/v1",
    "http://localhost\\@example.com/v1",       # parsers disagree on the backslash
    "http://local%68ost:8340/v1",              # urllib.request unquotes the host
    "http://[::1%25lo0]:8340/v1",              # scoped address: still contains a percent sign
    "http://local\thost:8340/v1",             # urlsplit drops tabs and newlines
    " http://localhost:8340/v1",
    "file:///etc/hosts",
    "ftp://localhost/v1",
    "localhost:8340/v1",
    "http:///v1",
    "http://[::1",
    "http://localhost:99999/v1",
    "http://localhost:port/v1",
    "",
]


class CallMade(Exception):
    """Raised by the stub in place of a real request."""


@pytest.fixture
def run(monkeypatch, tmp_path):
    def stub(url, *args, **kwargs):
        raise CallMade(url)

    def start(module, base_url):
        monkeypatch.setattr(module, "call", stub)
        argv = ["prog", f"--base-url={base_url}"]
        if module is not smoke_test:
            argv += ["--out-dir", str(tmp_path)]
        monkeypatch.setattr(sys, "argv", argv)
        # measure_snap reads this machine before it uses the URL; keep that out of these tests
        monkeypatch.setattr(measure_snap, "command_output", lambda cmd: None)
        monkeypatch.setattr(measure_snap, "process_rss_kib", lambda pattern: [])
        module.main()

    return start


@pytest.mark.parametrize("url", NOT_LOCAL)
@pytest.mark.parametrize("module", SCRIPTS, ids=lambda m: m.__name__)
def test_rejects_a_base_url_that_is_not_local(run, module, url, capsys, tmp_path):
    with pytest.raises(SystemExit) as exit_info:
        run(module, url)
    assert exit_info.value.code == 2
    assert "--base-url" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("url", LOCAL)
@pytest.mark.parametrize("module", SCRIPTS, ids=lambda m: m.__name__)
def test_accepts_a_local_base_url(run, module, url):
    with pytest.raises(CallMade) as call_info:
        run(module, url)
    assert str(call_info.value) == url.rstrip("/") + "/models"
