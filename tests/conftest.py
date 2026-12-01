import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import graders  # noqa: E402


@pytest.fixture
def trusted_code(monkeypatch):
    """Let tests run the answers stored in this repo on any OS.

    Model code runs only on Linux, under a memory limit. The answers in reference_answers.py and
    the HumanEval solutions are known code, so off Linux, where RLIMIT_AS is not usable, these
    tests lift both guards. On Linux nothing is lifted. test_exec_guard.py tests the guards.
    """
    if sys.platform != "linux":
        monkeypatch.setattr(graders, "HOST_PLATFORM", "linux")
        monkeypatch.setattr(graders, "_LIMITER", "")
