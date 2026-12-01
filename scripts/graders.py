"""Graders and reliability metrics for the eval packs.

Grader types, following the eval-driven approach of ECC's eval-harness skill:
  code       runs the model's Python in a separate process and checks it against fixed cases
             (an expected value of {"raises": "ValueError"} means the call must raise that error)
  humaneval  runs the model's function against the HumanEval test for that problem
  rule       checks that an answer covers required points (regular expressions)
  human      saves the answer and a rubric for a person to score

Code graders execute model output. They run only with --allow-exec, only on Linux (the
Ubuntu VM), in a subprocess with isolated mode (-I), a temporary working directory,
a timeout and a memory limit (ADR 0001).
Standard library only.
"""
import json
import math
import re
import subprocess
import sys
import tempfile

CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)

HOST_PLATFORM = sys.platform
MEMORY_LIMIT_BYTES = 2 * 1024 ** 3


class ExecRefused(RuntimeError):
    """Model code may not run on this operating system."""


# Runs first inside the child process. Soft and hard limits are equal, so model code cannot raise them.
_LIMITER = r'''
import resource, sys
_limit = int(sys.argv[2])
resource.setrlimit(resource.RLIMIT_AS, (_limit, _limit))
'''

# Runs inside the child process: loads the candidate code, then evaluates the check.
_HARNESS = r'''
import json, sys
spec = json.loads(sys.argv[1])
ns = {}
code = open("candidate.py").read()
results = []
if spec["type"] == "humaneval":
    try:
        exec(code, ns)
    except SyntaxError:                  # an indented body on its own does not compile
        pass
    if spec["entry"] not in ns:          # answer gave only the body: run it after the given signature
        ns = {}
        exec(spec["prompt"] + code, ns)
    try:
        exec(spec["test"], ns)
        ns["check"](ns[spec["entry"]])
        results.append({"case": "humaneval", "ok": True})
    except Exception as exc:
        results.append({"case": "humaneval", "ok": False, "got": type(exc).__name__})
else:
    exec(code, ns)
    fn = ns[spec["entry"]]
    for args, expected in spec["cases"]:
        want_error = expected.get("raises") if isinstance(expected, dict) else None
        try:
            got = fn(*args)
            results.append({"case": args, "ok": want_error is None and got == expected, "got": repr(got)})
        except Exception as exc:  # a crash fails the case, not the run
            results.append({"case": args, "ok": type(exc).__name__ == want_error, "got": type(exc).__name__})
print(json.dumps(results))
'''


def extract_code(answer):
    """Return the first Python code block in a model answer, or None."""
    match = CODE_BLOCK.search(answer or "")
    return match.group(1) if match else None


def require_linux():
    """Raise ExecRefused unless this is Linux, the only place model code may run."""
    if HOST_PLATFORM != "linux":
        raise ExecRefused(f"model code runs only on Linux, in the Ubuntu VM; this is {HOST_PLATFORM}")


def grade_code(answer, grader, timeout=10, memory_bytes=None):
    require_linux()
    limit = MEMORY_LIMIT_BYTES if memory_bytes is None else memory_bytes
    if limit <= 0:
        raise ValueError("memory_bytes must be positive")
    code = extract_code(answer)
    if code is None:
        return {"passed": False, "detail": "no code block"}
    with tempfile.TemporaryDirectory() as tmp:
        with open(f"{tmp}/candidate.py", "w") as f:
            f.write(code)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", _LIMITER + _HARNESS, json.dumps(grader), str(limit)],
                cwd=tmp, capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"passed": False, "detail": "timeout"}
    if proc.returncode != 0:
        return {"passed": False, "detail": proc.stderr.strip().splitlines()[-1:] or "error"}
    cases = json.loads(proc.stdout)
    return {"passed": all(c["ok"] for c in cases), "detail": cases}


def grade_rule(answer, grader):
    text = (answer or "").lower()
    missing = [p for p in grader.get("require_all", []) if not re.search(p, text)]
    any_ok = not grader.get("require_any") or any(re.search(p, text) for p in grader["require_any"])
    return {"passed": not missing and any_ok, "detail": {"missing": missing, "any_matched": any_ok}}


def grade(answer, grader, allow_exec=False, memory_bytes=None):
    """Grade one answer. Returns passed True/False, or None when a person must grade it.

    memory_bytes limits the process that runs model code (default MEMORY_LIMIT_BYTES)."""
    kind = grader["type"]
    if kind == "rule":
        return grade_rule(answer, grader)
    if kind in ("code", "humaneval"):
        if not allow_exec:
            return {"passed": None, "detail": "skipped: run with --allow-exec"}
        return grade_code(answer, grader, memory_bytes=memory_bytes)
    return {"passed": None, "detail": {"rubric": grader.get("rubric", "")}}


def pass_at_k(n, c, k):
    """Chance that at least one of k samples passes, given c passes in n runs (unbiased estimator)."""
    if k > n:
        raise ValueError("k must be <= n")
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def pass_pow_k(n, c, k):
    """Chance that all k samples pass, given c passes in n runs (pass^k)."""
    if k > n:
        raise ValueError("k must be <= n")
    return math.comb(c, k) / math.comb(n, k)
