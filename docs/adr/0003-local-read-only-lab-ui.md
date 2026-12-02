# ADR 0003: The lab UI is local, read-only, and publishes a static copy

**Decided:** 2 Dec 2026 by Hasan Guner, the maintainer. Drafted with Claude Code.

**Context.** An eval run on the `cpu` engine takes tens of minutes to hours, and until now its progress was visible only as lines in a terminal. A page that shows the run as it goes, and the finished results with the model's answers, makes the lab easier to follow and to show. The page must not weaken [ADR 0001](0001-local-only-and-isolated-model-code.md): prompts and answers stay on the machine, and nothing new may reach the network.

**Decision.**
1. `run_evals.py` writes its plan to `results/<run>/run.json` before the first request, flushes each answer to `answers.jsonl` as it arrives, and adds `started` and `finished` to `summary.json`. No existing field changes.
2. `scripts/lab_ui.py` serves the page from `ui/` and a JSON view of `results/`. It listens only on a loopback address (`127.0.0.0/8`, `::1` or `localhost`; any other `--host` exits with code 2), answers `GET` only, and reads only run folders whose names match `YYYYMMDD-HHMMSS`. It makes no network calls, and the page loads nothing from other hosts.
3. The page sets model output only as text (`textContent`), never as HTML.
4. `lab_ui.py --export DIR` writes one self-contained `index.html` with the finished runs embedded. The embedded JSON escapes `<`, `>` and `&`, so an answer cannot end its `<script>` element. A run counts as finished when it has `summary.json` or `snap_metrics.json`.
5. Standard library only, like the other scripts.

**Consequences.**
- On a Mac, the server runs on the Mac and reads `results/` through the VM mount, so a run inside the VM shows live without opening any port on the VM.
- A run counts as live while one of its files changed in the last 15 minutes. A run killed without a summary shows as stopped after that.
- The export contains the model's full answers. Publishing it publishes them; nothing else from the machine is included apart from the settings in `run.json` and `summary.json` and the readings in `snap_metrics.json`.
