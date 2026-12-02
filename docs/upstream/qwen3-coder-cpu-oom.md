# Draft issue for canonical/qwen3-coder-snap: cpu engine is OOM-killed while loading in a 26 GB VM

Status: draft, not posted. To be filed by the maintainer at https://github.com/canonical/qwen3-coder-snap/issues after review.

---

**Title:** cpu engine: server is OOM-killed in a loop on a 26 GB machine (context sized to fill memory; no upper bound)

### Summary

On an arm64 Ubuntu VM with 26 GB of memory, the `cpu` engine's server never becomes ready. `llama-server` is started with `--fit-ctx 4096` and no maximum context, so llama.cpp's fit step sizes the context to 260,096 tokens with 4 slots and projects 25,135 MiB of 25,981 MiB. While the model loads, the kernel OOM-kills the process (anonymous RSS about 25.9 GB) and systemd restarts it, again and again. The API only ever answers `503 Loading model`.

Capping the context through the snap's own `env.*` configuration avoids it: with `env.llama-arg-ctx-size=32768` the server loads in under 4 minutes and serves normally.

### Environment

| Item | Value |
|---|---|
| Snap | `qwen3-coder` 2.0.0-beta.14+7e755bd, revision 63, `latest/stable` |
| Engine | `cpu` (selected automatically) |
| llama.cpp | `llama-server --version`: 9611 (02182fc5b), GNU 14.2.0, Linux aarch64 |
| OS | Ubuntu 26.04.1 LTS, kernel 7.0.0-43 and 7.0.0-44, arm64 |
| snapd | 2.78+ubuntu26.04 |
| Machine | Multipass 1.17.2 VM (QEMU) on an Apple M3 Pro Mac: 8 vCPUs, 26 GB memory (`MemTotal` 26,604,724 kB), no swap, no GPU |
| Snap config | defaults: `min-context-size: 4096`, `sleep-idle-seconds: 600` |

### Steps to reproduce

1. `sudo snap install qwen3-coder` on a machine as above.
2. Send any request to `http://127.0.0.1:8340/v1/models`, or wait.
3. Watch `journalctl -u snap.qwen3-coder.server`.

### What happens

The engine script runs:

```
exec llama-server --model /tmp/model-qwen3-coder-30b-a3b-q4-k-m-gguf-shards/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M-00001-of-00004.gguf \
  --alias qwen3-coder-30b-a3b --port 8340 --host 127.0.0.1 --no-warmup --sleep-idle-seconds 600 --fit-ctx 4096
```

and llama.cpp logs:

```
srv  llama_server: n_parallel is set to auto, using n_parallel = 4 and kv_unified = true
common_params_fit_impl: projected to use 25135 MiB of host memory vs. 25981 MiB of total host memory
W llama_context: n_ctx_seq (260096) < n_ctx_train (262144) -- the full capacity of the model will not be utilized
```

About 4 to 5 minutes later the kernel kills it:

```
kernel: Out of memory: Killed process 1510 (llama-server) total-vm:60782748kB, anon-rss:25871588kB, file-rss:16kB, shmem-rss:0kB
systemd: snap.qwen3-coder.server.service: Failed with result 'oom-kill'.
systemd: snap.qwen3-coder.server.service: Consumed 3min 31.233s CPU time over 4min 9.041s wall clock time, 24.7G memory peak.
```

systemd restarts the service and the same happens again: 10 times between 10:27 and 10:55 on 2 Dec 2026, until the service was stopped by hand. Each attempt reads the model again and keeps 8 cores busy.

The projection leaves about 850 MiB for everything else on the machine, and the process alone exceeds it.

### Workaround that works

The engine script passes `env.*` settings to `llama-server` as environment variables, and `llama-server` reads `LLAMA_ARG_CTX_SIZE`. Its fit step only adjusts unset arguments, so a fixed context size is kept:

```bash
sudo qwen3-coder set --no-restart env.llama-arg-ctx-size=32768
sudo snap restart qwen3-coder
```

Result on the same VM:

```
common_params_fit_impl: projected to use 3407 MiB of host memory vs. 25981 MiB of total host memory
slot load_model: id 0 | task -1 | new slot, n_ctx = 32768      (4 slots)
srv  llama_server: server is listening on http://127.0.0.1:8340
```

Ready after 3 min 47 s, no OOM kill. Server resident memory afterwards 21.9 GB, with about 4.5 GB of the VM still available; generation about 22 tokens/s (median of 5 short requests).

### Suggestions

Any one of these would avoid the loop:

1. A `max-context-size` setting next to `min-context-size`, passed as `--ctx-size`, with a default the engine knows fits (for example 32768 on `cpu`).
2. A larger fit margin by default on the `cpu` engine (`--fit-target`), so the projection leaves room for the OS and the KV growth.
3. Stop restarting after repeated `oom-kill` (systemd `StartLimitBurst`), and say so in `qwen3-coder status`, so the failure is visible instead of an endless "Loading model".
4. Document that `env.*` keys reach the engine as environment variables (`env.llama-arg-ctx-size` → `LLAMA_ARG_CTX_SIZE`), as the sideload guide already does for `env.model-file`.

### Notes

- Found while setting up the public lab at https://github.com/Nichidosan/qwencoder-on-canonical-inference-snaps (eval packs and measurements for this snap).
- Not tested: an amd64 machine, a bare-metal arm64 machine, or other memory sizes.
