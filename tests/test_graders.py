import json
import pathlib

import pytest

import reference_answers as ref
from graders import extract_code, grade, grade_code, pass_at_k, pass_pow_k

pytestmark = pytest.mark.usefixtures("trusted_code")

EVALS = pathlib.Path(__file__).resolve().parent.parent / "evals"


def load(name):
    return {t["id"]: t for t in map(json.loads, (EVALS / name).read_text().splitlines())}


TASKS = load("standards_tasks.jsonl")
HUMANEVAL = load("humaneval_subset.jsonl")


def test_every_standards_task_has_a_source_and_a_reference_answer():
    assert set(TASKS) == set(ref.STANDARDS)
    assert all(t.get("source") for t in TASKS.values())


@pytest.mark.parametrize("task_id", sorted(ref.STANDARDS))
def test_reference_answers_pass(task_id):
    result = grade(ref.STANDARDS[task_id], TASKS[task_id]["grader"], allow_exec=True)
    assert result["passed"] is True, result


def test_half_even_rounding_fails_the_cobol_task():
    result = grade(ref.INTEREST_HALF_EVEN, TASKS["cobol-decimal-interest"]["grader"], allow_exec=True)
    assert result["passed"] is False


def test_missing_value_error_fails():
    lax = "```python\ndef to_minor_units(amount, currency):\n    return 0\n```"
    assert grade(lax, TASKS["iso4217-minor-units"]["grader"], allow_exec=True)["passed"] is False


def test_wrong_answer_fails():
    wrong = "```python\ndef luhn_valid(number):\n    return True\n```"
    assert grade(wrong, TASKS["luhn-check"]["grader"], allow_exec=True)["passed"] is False


def test_crashing_answer_fails_without_breaking_the_run():
    crash = "```python\ndef is_valid_iban(iban):\n    raise RuntimeError('x')\n```"
    assert grade(crash, TASKS["iban-check"]["grader"], allow_exec=True)["passed"] is False


def test_infinite_loop_times_out():
    loop = "```python\ndef luhn_valid(number):\n    while True:\n        pass\n```"
    assert grade_code(loop, TASKS["luhn-check"]["grader"], timeout=2)["detail"] == "timeout"


def test_code_graders_do_not_run_without_permission():
    assert grade(ref.LUHN, TASKS["luhn-check"]["grader"])["passed"] is None


def test_no_code_block():
    assert extract_code("just prose") is None


def test_humaneval_subset_is_problems_0_to_19():
    assert sorted(HUMANEVAL, key=lambda i: int(i.split("-")[1])) == [f"humaneval-{n}" for n in range(20)]


@pytest.mark.parametrize("task_id", sorted(HUMANEVAL))
def test_humaneval_canonical_solution_passes(task_id):
    task = HUMANEVAL[task_id]
    body_only = "```python\n" + task["reference"] + "```"
    full = "```python\n" + task["grader"]["prompt"] + task["reference"] + "```"
    assert grade(body_only, task["grader"], allow_exec=True)["passed"] is True
    assert grade(full, task["grader"], allow_exec=True)["passed"] is True


def test_humaneval_wrong_answer_fails():
    task = HUMANEVAL["humaneval-13"]  # greatest_common_divisor
    wrong = "```python\ndef greatest_common_divisor(a, b):\n    return 1\n```"
    assert grade(wrong, task["grader"], allow_exec=True)["passed"] is False


def test_rule_grader():
    grader = {"type": "rule", "require_all": ["commit", "rerun|twice"], "require_any": ["lock|audit"]}
    assert grade("The COMMIT is inside. A rerun adds interest twice. It locks rows.", grader)["passed"] is True
    assert grade("Looks fine.", grader)["passed"] is False


def test_human_grader_needs_a_person():
    assert grade("anything", {"type": "human", "rubric": "r"})["passed"] is None


def test_pass_at_k():
    assert pass_at_k(5, 0, 3) == 0.0
    assert pass_at_k(5, 5, 3) == 1.0
    assert pass_at_k(5, 3, 3) == 1.0          # only 2 failures, so any 3 samples include a pass
    assert pass_at_k(5, 1, 1) == pytest.approx(0.2)


def test_pass_pow_k():
    assert pass_pow_k(5, 5, 3) == 1.0
    assert pass_pow_k(5, 2, 3) == 0.0
    assert pass_pow_k(5, 4, 2) == pytest.approx(6 / 10)


def test_k_larger_than_n():
    with pytest.raises(ValueError):
        pass_at_k(2, 1, 3)


SPEC = load("standards_spec_tasks.jsonl")


def test_spec_pack_keeps_the_tasks_and_test_cases():
    assert set(SPEC) == {f"{task_id}-spec" for task_id in TASKS}
    for task_id, task in TASKS.items():
        spec = SPEC[f"{task_id}-spec"]
        assert spec["grader"] == task["grader"] and spec["source"] and spec["prompt"] != task["prompt"]
        for args, _expected in task["grader"]["cases"]:          # no test input is given away in the prompt
            assert all(str(a) not in spec["prompt"] for a in args if len(str(a)) > 4)


@pytest.mark.parametrize("task_id", sorted(ref.STANDARDS))
def test_reference_answers_pass_the_spec_pack(task_id):
    result = grade(ref.STANDARDS[task_id], SPEC[f"{task_id}-spec"]["grader"], allow_exec=True)
    assert result["passed"] is True, result["detail"]
