# QwenCoder Lab on Canonical Inference Snaps

Tests of **Qwen3 Coder** running locally through Canonical's **[qwen3-coder inference snap](https://snapcraft.io/qwen3-coder)**: what it needs on the machine, how fast it answers, and how often its code is correct on tasks with known answers.

Code sent to a local model stays on the machine. The lab records the cost of that in disk, memory and time, and the pass rate on two task packs: payment and banking standards with published examples, and a subset of the public HumanEval benchmark.

Independent project, not affiliated with or endorsed by Canonical. Canonical and Ubuntu are trademarks of Canonical Ltd.

## The model

| Item | Value | Source |
|---|---|---|
| Model | Qwen3-Coder-30B-A3B-Instruct: mixture of experts, 30B total and 3B active parameters | [`model.yaml`](https://github.com/canonical/qwen3-coder-snap/blob/main/models/qwen3-coder-30b-a3b/model.yaml) |
| Quantisation | Q4_K_M, GGUF, 4 shards | same |
| Disk | 18 GB | same |
| Runtime | llama.cpp | [`engines/cpu/engine.yaml`](https://github.com/canonical/qwen3-coder-snap/blob/main/engines/cpu/engine.yaml) |
| Engines | `cpu` (amd64, arm64), `nvidia-gpu` (CUDA), `amd-gpu` (ROCm), selected automatically | [snap README](https://github.com/canonical/qwen3-coder-snap) |
| API | OpenAI-compatible, `127.0.0.1:8340` by default | [network ports](https://documentation.ubuntu.com/inference-snaps/reference/network-ports/) |
| Licence | Apache 2.0 (model) | [Snap Store](https://snapcraft.io/qwen3-coder) |

## Quick start (Ubuntu)

```bash
time sudo snap install qwen3-coder   # note the download and install time
qwen3-coder status                   # service state, endpoint, engine
sudo qwen3-coder set env.llama-arg-ctx-size=32768   # needed on a 26 GB machine, see Known gaps
qwen3-coder chat                     # terminal chat

python3 scripts/smoke_test.py   --base-url http://localhost:8340/v1
python3 scripts/measure_snap.py --base-url http://localhost:8340/v1 --requests 5
python3 scripts/run_evals.py    --base-url http://localhost:8340/v1 --runs 5 --k 3 --allow-exec
```

Use the endpoint that `status` prints. The base path depends on the engine.

The endpoint speaks the OpenAI API, so tools that already use that API (editor plugins, coding agents such as Qwen Code, Open WebUI, the OpenAI Python library) can use the local model by changing only the base URL.

On a Mac, run the snap in an Ubuntu VM: see [docs/setup-macos.md](docs/setup-macos.md) for Multipass, the snap, ECC and the first runs.

## Lab UI

```bash
python3 scripts/lab_ui.py            # http://127.0.0.1:8350, refreshes every 2 s while a run is live
python3 scripts/lab_ui.py --export site/   # one static page of the finished runs
```

A page over `results/`: answers done of planned and the time left while a run goes, a cell per task and answer that turns green or red as each answer is graded, pass@1, pass@k and pass^k per pack once the run ends, every answer with its grader result, and the snap's disk, memory and speed from `measure_snap.py`. On a Mac, run it on the Mac: it reads `results/` through the VM mount. It listens on loopback only, answers `GET` only, and sets model output as text ([ADR 0003](docs/adr/0003-local-read-only-lab-ui.md)). The export inlines the page and the data into one file that needs no server.

## What is measured

| Measure | How | Script |
|---|---|---|
| Install time | `time sudo snap install qwen3-coder` | manual |
| Snap version and engine | `snap list`, `qwen3-coder status` | `measure_snap.py` |
| Disk use | size of `/snap/qwen3-coder` and `/var/snap/qwen3-coder` | `measure_snap.py` |
| Memory | resident memory of the server process, and machine total | `measure_snap.py` |
| Generation speed | completion tokens per second over repeated requests | `measure_snap.py`, `run_evals.py` |
| Correctness | pass@1, pass@k (at least one of k samples passes), pass^k (all k pass) | `run_evals.py` |

## Eval packs

### Standards pack: [`evals/standards_tasks.jsonl`](evals/standards_tasks.jsonl)

Each task names its source. Expected answers come from the published examples or follow directly from the published rule.

| Task | Standard | Test data |
|---|---|---|
| IBAN check | ISO 13616, ISO 7064 MOD 97-10 | DE, FR and NO examples from the SWIFT IBAN Registry (release 103, Sep 2026); GB82 WEST… from the Wikipedia IBAN article; one digit changed for the invalid case |
| Luhn check | ISO/IEC 7812-1 | 17893729974 from the Wikipedia Luhn article; last digit changed for the invalid case |
| Creditor reference | ISO 11649 | RF18 5390 0754 7034 and its 25-character form, from the Wikipedia Creditor Reference article |
| BIC format | ISO 9362, structure as stated by SWIFT | strings built from the 4 + 2 + 2 (+ 3) rule |
| Currency minor units | ISO 4217, SIX list one published 2026-09-17 | EUR, USD, JPY, ISK, BHD, KWD, TND, CLF, TRY; too many decimals must raise `ValueError` |
| COBOL interest to Python `Decimal` | Illustrative, written for this lab | COBOL `ROUNDED` rounds half away from zero; a half-even port fails the 182.5 × 1% × 1 day case (0.01) |

All six are graded by code: the model's function runs in a separate Python process (isolated mode, temporary folder, 10-second timeout, 2 GB memory limit), only when `--allow-exec` is given.

**Model code is meant to run inside the Ubuntu VM.** On any system other than Linux, `--allow-exec` is refused before a request is sent. `--memory-mb` changes the memory limit. This is not a full sandbox: the code has the file and network rights of the user who runs it, so use a VM without sensitive data. See [ADR 0001](docs/adr/0001-local-only-and-isolated-model-code.md).

### HumanEval subset: [`evals/humaneval_subset.jsonl`](evals/humaneval_subset.jsonl)

Problems HumanEval/0 to HumanEval/19 from [openai/human-eval](https://github.com/openai/human-eval) (MIT, licence in [`evals/HUMANEVAL_LICENSE`](evals/HUMANEVAL_LICENSE)), graded with each problem's own test function. A fixed public subset gives a reference point that does not depend on this lab's choices. Scores on 20 problems are not comparable with full 164-problem HumanEval results.

## Tests

```bash
python3 -m pytest -q
```

247 test cases, of which 4 run only on Linux. They check that all three scripts refuse a `--base-url` that is not on this machine; that model code is refused outside Linux and runs under a memory limit; that a known-correct answer passes every standards task and that the canonical solution passes every HumanEval problem; that wrong, half-even, crashing and looping answers fail; the pass@k and pass^k maths; the `/proc` and disk readings in `measure_snap.py`; a full run against a fake local server, with its plan and answers on disk while it runs; and that the lab UI follows a run, serves loopback only and read-only, refuses paths outside `results/`, and exports answers that cannot break out of the page.

## Results

### Snap on this machine

| Date | Machine | RAM | Engine | Install time | Disk | Server memory | Tokens/s |
|---|---|---|---|---|---|---|---|
| 2 Dec 2026 | Multipass VM (8 vCPUs) on an M3 Pro Mac, arm64, CPU only | 26 GB | `cpu`, rev 63, context capped at 32k | 30 min 23 s | 18.6 GB | 21.9 GB | 22.1 (short requests), 17.0 (eval run) |

### Eval packs

| Date | Engine | Runs | Standards pass@1 | HumanEval/0–19 pass@1 | Median latency |
|---|---|---|---|---|---|
| 2 Dec 2026 | `cpu`, Q4_K_M, temperature 0.2, one attempt | 5 | 0.50 (15 of 30) | 1.00 (100 of 100) | 9.5 s |
| 2 Dec 2026 | Second pass a: Qwen's sampling (temperature 0.7, top_p 0.8, top_k 20) | 5 | 0.43 (13 of 30) | Not rerun | 15.9 s |
| 2–3 Dec 2026 | Second pass b: as a, first try | 5 | 0.53 (16 of 30) | Not rerun | |
| 2–3 Dec 2026 | Second pass b: as a, after one repair round | 5 | 0.80 (24 of 30) | Not rerun | |
| 3 Dec 2026 | Second pass c: as a, rule and one worked example in the prompt | 5 | 0.97 (29 of 30) | Not rerun | 10.5 s |
| 3 Dec 2026 | Second pass d: as c, plus one repair round | 5 | 0.93 (28 of 30), the same after repair | Not rerun | 9.0 s |

Standards by task: Luhn, BIC format and ISO 4217 minor units 5 of 5 each; IBAN, RF creditor reference and COBOL interest 0 of 5 each, each from one wrong detail in otherwise sound code. Setup, the three failures, caveats and all 130 answers: [docs/results/2026-12-02-first-pass.md](docs/results/2026-12-02-first-pass.md). Second pass: [docs/results/2026-12-03-second-pass.md](docs/results/2026-12-03-second-pass.md).

### Qwen's published scores for this model

Qwen's own agent runs, from the chart on [its model card](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct), read on 2 Dec 2026, next to this lab's single-attempt runs. Browser and tool-use rows: [first-pass results](docs/results/2026-12-02-first-pass.md#published-scores-next-to-this-pass).

| Benchmark | Qwen3-Coder-30B-A3B (this model) | Qwen3-Coder-480B-A35B |
|---|---|---|
| SWE-bench Verified (500 turns) | 51.6 | 69.6 |
| SWE-bench Live | 20.7 | 26.3 |
| SWE-bench Multilingual | 34.7 | 54.7 |
| Multi-SWE-bench mini | 19.5 | 25.8 |
| Multi-SWE-bench flash | 19.3 | 27.0 |
| Terminal-Bench | 31.3 | 37.5 |
| Aider-Polyglot | 33.3 | 61.8 |
| Spider2 | 21.4 | 31.1 |
| **This lab, first pass: payment standards / HumanEval 0–19** | **50.0 / 100.0** pass@1 | Not run |

## Known gaps

- In a 26 GB VM the snap's `cpu` engine (rev 63) is killed for lack of memory while it loads the model: the server starts with `--fit-ctx 4096` and no upper limit, so llama.cpp sizes the context (260,096 tokens, 4 slots) to about 25.1 of 26 GB, and the kernel stops it, 10 times in a row on 2 Dec 2026. Workaround: `sudo qwen3-coder set env.llama-arg-ctx-size=32768`, after which it loads in under 4 minutes. A draft report for Canonical is in [docs/upstream/qwen3-coder-cpu-oom.md](docs/upstream/qwen3-coder-cpu-oom.md).
- The scripts refuse a `--base-url` that is not local, but `urllib` still follows HTTP redirects and uses proxy settings from the environment ([ADR 0001](docs/adr/0001-local-only-and-isolated-model-code.md)).
- Review findings on `scripts/graders.py` are open, listed in [`docs/ecc-usage.md`](docs/ecc-usage.md#4-evidence-log).
- One machine and one build so far: the snap's Q4_K_M on CPU. The comparisons in [IDEAS.md](IDEAS.md) are not run yet.

## Built with ECC

The workflow, hooks and checks used to build this repo are in [`docs/ecc-usage.md`](docs/ecc-usage.md). Ideas for next steps are in [`IDEAS.md`](IDEAS.md).

## Credits

- [canonical/inference-snaps](https://github.com/canonical/inference-snaps) and [canonical/qwen3-coder-snap](https://github.com/canonical/qwen3-coder-snap)
- [openai/human-eval](https://github.com/openai/human-eval) (MIT), problems 0 to 19
- [Nthingtech/qwen3-coder-canonical](https://github.com/Nthingtech/qwen3-coder-canonical) (MIT), a Quarkus and LangChain4j chat example using the snap on port 8340
- [ECC](https://github.com/affaan-m/ECC) (MIT)

MIT License.
