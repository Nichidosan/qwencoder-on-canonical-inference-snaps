# Second pass on the snap: 2–3 Dec 2026

The same six payment-standard tasks and test cases as the [first pass](2026-12-02-first-pass.md), five answers each, on the same machine and snap. Stating the rule in the prompt with one worked example raised the pack from 15 to 29 of 30. One repair round raised it to 24 of 30. Both together gave 28 of 30. Qwen's recommended sampling alone gave 13 of 30.

Data: [`2026-12-03-second-pass/`](2026-12-03-second-pass/) holds one folder per run with `run.json` (plan and settings), `summary.json` (scores) and `answers.jsonl` (every answer with its grader result). Run b is in three parts: `b-part1` (24 answers, stopped on 2 Dec, so no summary), `b-part2` (COBOL) and `b-part3` (one ISO 4217 answer).

## Runs

| Run | What changed from the first pass |
|---|---|
| a | Qwen's recommended sampling: temperature 0.7, top_p 0.8, top_k 20, repetition penalty 1.05 |
| b | As a, plus one repair round: after a failed answer the model sees one failing case and answers once more |
| c | As a, with prompts that state the rule and give one worked example ([`standards_spec_tasks.jsonl`](../../evals/standards_spec_tasks.jsonl)) |
| d | As c, plus one repair round |

Each answer was still graded against the same cases with published expected values. HumanEval 0–19 was not rerun.

## Results

Passes out of 5 answers per task.

| Task | First pass | a | b, first try | b, after repair | c | d, first try | d, after repair |
|---|---|---|---|---|---|---|---|
| `is_valid_iban` (ISO 13616) | 0 | 0 | 1 | 5 | 5 | 5 | 5 |
| `is_valid_rf` (ISO 11649) | 0 | 1 | 1 | 1 | 4 | 4 | 4 |
| `accrued_interest` (COBOL to `Decimal`) | 0 | 1 | 0 | 3 | 5 | 5 | 5 |
| `luhn_valid` (ISO/IEC 7812-1) | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| `is_valid_bic` (ISO 9362) | 5 | 3 | 5 | 5 | 5 | 4 | 4 |
| `to_minor_units` (ISO 4217) | 5 | 3 | 4 | 5 | 5 | 5 | 5 |
| **Pack, of 30** | **15** | **13** | **16** | **24** | **29** | **28** | **28** |

1. **The rule in the prompt fixes the three failing tasks.** IBAN and COBOL pass 5 of 5 and RF 4 of 5. The one RF miss rejected valid references such as `RF18 5390 0754 7034`. The first-pass failures came from one missing detail of each standard; once it is written down, the model codes it correctly.
2. **One repair round fixes IBAN and most of COBOL.** Seeing one failing case is enough to drop the wrong letter check in IBAN and the extra division by 100 in COBOL (3 of 5). RF stays at 1 of 5: a single failing case does not show the model where "RF" and the check digits belong.
3. **With the rule in the prompt, the repair round adds nothing.** Run d's two misses (one RF, one BIC answer) failed their retry as well. Runs c and d differ by one answer, which is within the spread of five samples.
4. **Qwen's sampling alone moves answers in both directions.** The hard tasks pass now and then (RF and COBOL 1 of 5), and the easy ones fail now and then (BIC and ISO 4217 3 of 5).

Speed: run a 15.9 s median per answer at 18.7 tokens/s; run c 10.5 s at 21.5 tokens/s; run d 9.0 s (first pass 9.5 s, 17.0 tokens/s). No request failed. Run b was stopped after 24 answers on 2 Dec and its last 6 answers ran on 3 Dec with the same settings.

## Solutions

Correct versions of the three functions the first pass got wrong, from the lab's tested reference answers ([`tests/reference_answers.py`](../../tests/reference_answers.py)). Each one passes every case in the pack.

```python
def is_valid_iban(iban: str) -> bool:
    s = iban.replace(" ", "").upper()
    if not 15 <= len(s) <= 34 or not s.isalnum():
        return False
    moved = s[4:] + s[:4]                                  # country and check digits to the end
    return int("".join(str(int(ch, 36)) for ch in moved)) % 97 == 1   # A=10 ... Z=35
```

```python
def is_valid_rf(ref: str) -> bool:
    s = ref.replace(" ", "").upper()
    if not (5 <= len(s) <= 25 and s.startswith("RF") and s[2:4].isdigit() and s[4:].isalnum()):
        return False
    moved = s[4:] + s[:4]                                  # "RF" and check digits to the end, as for IBAN
    return int("".join(str(int(ch, 36)) for ch in moved)) % 97 == 1
```

```python
from decimal import Decimal, ROUND_HALF_UP

def accrued_interest(balance: str, rate_pct: str, days: int) -> str:
    # 36500 = 365 days x 100, so the percent needs no other division
    value = Decimal(balance) * Decimal(rate_pct) / Decimal(36500) * Decimal(days)
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))   # COBOL ROUNDED
```

## What to do next time

The model can write all six functions: with the rule in the prompt it passed 29 of 30. The first-pass prompts only named each standard and left the details to the model's memory. It recalled the method and got one detail wrong per task, and at temperature 0.2 it repeated that detail in all five answers.

1. **Write the rule in the prompt.** Give the exact steps of the standard and one worked example. This alone took the pack from 15 to 29 of 30.
2. **Test the code with published examples.** The wrong answers read as correct code; only the tests caught them.
3. **Show the model a failing case.** Without the rule in the prompt, one repair round took the pack from 16 to 24 of 30.

## Published scores next to this pass

Qwen's own agent runs, from the chart on [its model card](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct), read on 2 Dec 2026. All rows: [first-pass results](2026-12-02-first-pass.md#published-scores-next-to-this-pass).

| Benchmark | Qwen3-Coder-30B-A3B (this model) | Qwen3-Coder-480B-A35B |
|---|---|---|
| SWE-bench Verified (500 turns) | 51.6 | 69.6 |
| SWE-bench Live | 20.7 | 26.3 |
| Terminal-Bench | 31.3 | 37.5 |
| Aider-Polyglot | 33.3 | 61.8 |

This lab's payment-standards pack, pass@1 in percent, one column per run:

| Model | First pass | a: Qwen's sampling | b: first try | b: after 1 repair | c: rule in the prompt | d: rule and 1 repair |
|---|---|---|---|---|---|---|
| Qwen3-Coder-30B-A3B, Q4_K_M on CPU | 50.0 | 43.3 | 53.3 | 80.0 | 96.7 | 93.3 |
| Qwen3-Coder-480B-A35B | Not run | Not run | Not run | Not run | Not run | Not run |
