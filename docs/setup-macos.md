# Setup on a Mac: VM, Ubuntu, snap, ECC, first runs

Inference snaps run on Linux, so on a Mac the snap runs in an Ubuntu virtual machine. Claude Code with ECC runs on the Mac itself and works on the same repo folder.

Target machine (not run yet): MacBook Pro 16-inch (Nov 2023), Apple M3 Pro, 36 GB memory, macOS 26. Do the parts in order: A works without the VM, C needs the local model from B. Each step ends with what you should see. Write the actual output in the record table at the end.

```
macOS (36 GB)
│   Part A: Claude Code + ECC, now
│   Part B: VM and snap
│   Part C: Qwen Code + ECC on the local model, after B
├── Claude Code + ECC          works on ~/dev/qwencoder-inference-snap-lab
└── Multipass VM "qwen" (Ubuntu 26.04 LTS, arm64, 26 GB)
    ├── qwen3-coder snap        cpu engine, API on 127.0.0.1:8340
    └── lab scripts             read the repo through a mount
```

# Part A · Claude Code with ECC (now)

## 1. Copy the repo out of iCloud

Copy the repo out of iCloud first. iCloud files can be cloud-only, and the VM in part B cannot mount `~/Library` folders reliably.

On the Mac:

```bash
mkdir -p ~/dev
cp -R "$HOME/Library/Mobile Documents/com~apple~CloudDocs/Documents/GitHub Profile Development/qwencoder-inference-snap-lab" ~/dev/
cd ~/dev/qwencoder-inference-snap-lab && git init -b main && git add . && git commit -m "chore: initial import"
```

## 2. Install ECC

Requirements from the ECC README: Claude Code 2.1 or newer, Git, and Node.js 18 or newer.

```bash
claude --version
node --version
git --version
```

Install the plugin from inside the repo:

```bash
cd ~/dev/qwencoder-inference-snap-lab
claude
```

Then, in Claude Code:

```
/plugin marketplace add https://github.com/affaan-m/ECC
/plugin install ecc@ecc
```

Pick **project** scope if asked, so ECC applies to this repo only.

Without Terminal: in the Claude desktop app, **Settings → Plugins → Add marketplace**, enter `affaan-m/ECC`, then install `ecc` with **Add to this computer**. It then loads in every local session (Code tab or Cowork on this Mac), not in cloud sessions. Check by typing `/` in a new local session: ECC's commands start with `ecc:`. Do not also run ECC's `install.sh`: the README says the plugin and a full manual install should not be stacked.

Rules are a separate step, because plugins cannot ship rules. Copy only `common` and `python` into this repo:

```bash
git clone https://github.com/affaan-m/ECC.git ~/dev/ECC
mkdir -p .claude/rules/ecc
cp -R ~/dev/ECC/rules/common ~/dev/ECC/rules/python .claude/rules/ecc/
```

In Claude Code, `/plugin` lists `ecc@ecc`, and `/memory` shows the rule files. Then set the hook profile to `strict` as ECC's `hooks/README.md` describes, and record the ECC version from its `VERSION` file.

First ECC session (no VM needed): ask Claude Code to run the `verification-loop` skill on the repo, and add the result to the evidence log in `docs/ecc-usage.md`.

# Part B · VM, Ubuntu and the snap

## 3. Will it fit?

| Item | Size | Source |
|---|---|---|
| Model in the snap (Q4_K_M, the only quantisation it ships) | 18 GB on disk | snap `model.yaml` |
| Memory given to the VM | 26 GB, leaving about 10 GB for macOS | this guide |
| Disk given to the VM | 80 GB (snap, one sideloaded model, results) | this guide |
| Free disk on this Mac | 189 GB | About This Mac, 1 Dec 2026 |

The VM sees no Apple GPU, so the snap uses its `cpu` engine on arm64. The 8-bit model (Q8_0, 32.5 GB) does not fit: it needs more memory than a VM on a 36 GB Mac can be given. Section 9 covers the quantisations that do fit.

## 4. Install Multipass (Canonical's VM tool)

1. Download the macOS installer from https://canonical.com/multipass/download/macos and run it with an admin account. Multipass needs macOS 14 or later.
2. In Terminal:

```bash
multipass version
```

You should see a `multipass` and a `multipassd` version.

Multipass is Canonical's command-line tool for Ubuntu VMs. On macOS it runs them with QEMU by default (`local.driver=qemu`); the other option is Apple's Virtualization framework (`applevz`, in preview since Multipass 1.17). Keep QEMU: `applevz` does not support native mounts, which section 7 uses. LXD and KVM are Linux-only and do not apply on a Mac.

## 5. Create the Ubuntu VM

```bash
multipass find
multipass launch 26.04 --name qwen --cpus 8 --memory 26G --disk 80G
multipass info qwen
```

`multipass find` should list 26.04. If it does not, use `24.04` in the launch line; everything else stays the same. You should see `State: Running`, `Release: Ubuntu 26.04 LTS`, 26 GB memory and about 80 GB disk. The M3 Pro has 11 or 12 CPU cores; 8 leaves some for macOS.

```bash
multipass shell qwen
sudo apt update && sudo apt -y upgrade
snap version
```

`snap version` shows snapd 2.68 or newer (the snap needs that for components). Ubuntu includes snapd.

## 6. Install the snap

Inside the VM:

```bash
time sudo snap install qwen3-coder
qwen3-coder status
```

`time` prints how long the download and install took: write it down. At 100 Mbit/s, 18 GB takes about 25 minutes to download. `status` should show the `cpu` engine and an endpoint on port 8340.

```bash
qwen3-coder chat
```

Ask a short coding question. The first answer is slower because the model loads into memory.

### Web UI in your Mac's browser

The snap also serves a chat web UI (port 8341), but only inside the VM. To open it from the Mac:

```bash
sudo qwen3-coder set webui.http.host=0.0.0.0
sudo snap restart qwen3-coder
qwen3-coder status          # shows the web UI port
```

Then on the Mac, `multipass info qwen` gives the VM's IPv4 address: open `http://<that address>:8341`. That address is on the private network between the Mac and the VM. Put the setting back with `sudo qwen3-coder unset webui.http.host`.

## 7. Mount the repo in the VM
On the Mac:

```bash
multipass mount ~/dev/qwencoder-inference-snap-lab qwen:/home/ubuntu/lab
```

In the VM, `ls ~/lab` shows the repo.

## 8. Tests and first runs

Inside the VM:

```bash
sudo apt install -y python3-pytest
cd ~/lab
python3 -m pytest -q
```

Expected in the VM: `184 passed` (on the Mac, 4 of them are skipped). Then:

```bash
python3 scripts/smoke_test.py   --base-url http://localhost:8340/v1
python3 scripts/measure_snap.py --base-url http://localhost:8340/v1 --requests 5
python3 scripts/run_evals.py    --base-url http://localhost:8340/v1 --runs 5 --k 3 --allow-exec
```

Use the endpoint that `qwen3-coder status` prints if it differs. Each script writes a folder under `results/`, which shows up on the Mac too through the mount. `--allow-exec` runs the model's code in a subprocess with a 10-second limit and a 2 GB memory limit, inside the VM; on the Mac it is refused.

## 9. Optional: another quantisation

The snap ships only Q4_K_M, but its documented sideload lets the `cpu` engine load another GGUF file. Sizes from Unsloth's repo:

| File | Size | Fits a 26 GB VM? |
|---|---|---|
| IQ4_XS | 16.4 GB | yes |
| UD-Q4_K_XL | 17.7 GB | yes |
| Q5_K_M / UD-Q5_K_XL | 21.7 GB | yes, with a small context |
| Q6_K | 25.1 GB | no: give the VM 30 GB or more and close other Mac apps |
| Q8_0 | 32.5 GB | no |

Steps (from the inference snaps "Sideload a model" guide), inside the VM:

```bash
mkdir -p ~/models && cd ~/models
wget https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF/resolve/main/Qwen3-Coder-30B-A3B-Instruct-UD-Q5_K_XL.gguf
sudo snap connect qwen3-coder:home
sudo qwen3-coder use-engine cpu
sudo qwen3-coder set env.model-file=$HOME/models/Qwen3-Coder-30B-A3B-Instruct-UD-Q5_K_XL.gguf env.model-name=qwen3-coder-ud-q5-k-xl
curl -s http://127.0.0.1:8340/v1/models
```

The model list shows the new name. Run section 8 again, then switch back with `sudo qwen3-coder unset env.model-file` and `sudo qwen3-coder unset env.model-name`.

# Part C · Qwen Code with ECC on the local model (after part B)

## 10. Qwen Code and ECC
Do this only after part B works: `qwen3-coder chat` answers and the evals ran.

Inside the VM, install Qwen Code (it needs Node.js 20 or newer) and point it at the snap's OpenAI-compatible endpoint:

```bash
sudo snap install node --classic
sudo npm install -g @qwen-code/qwen-code
export OPENAI_BASE_URL=http://localhost:8340/v1
export OPENAI_API_KEY=local
export OPENAI_MODEL=$(curl -s http://localhost:8340/v1/models | python3 -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
qwen extensions install https://github.com/affaan-m/ECC:ecc
cd ~/lab && qwen
```

Check the variable names against the Qwen Code README at this step. ECC's own guide marks its Qwen adapter as experimental, so record any rule warnings. Then run the same task through both harnesses, as in section 6 of `docs/ecc-usage.md`.

## If the Mac slows down
The VM is the only heavy part, and it is easy to shrink or switch off. In order of effort:

1. **Watch first.** Activity Monitor, Memory tab: memory pressure green or yellow is fine; red means the VM is too big.
2. **Let the model sleep.** The snap's `cpu` engine sets `sleep-idle-seconds: 600`, so the model should leave memory after 10 idle minutes. Check with `multipass info qwen`.
3. **Stop it when not in use.** `sudo snap stop --disable qwen3-coder` in the VM stops the model and keeps it from starting at boot (`sudo snap start --enable qwen3-coder` to undo). `multipass stop qwen` on the Mac frees all of the VM's memory at once.
4. **Shrink the VM.** `multipass stop qwen`, then `multipass set local.qwen.memory=22G` and `multipass set local.qwen.cpus=6`, then `multipass start qwen`. 22 GB still holds the Q4_K_M model.
5. **Smaller model file.** Sideload IQ4_XS (16.4 GB) as in section 9, and use fewer samples: `--runs 1 --k 1`.
6. **Remove everything.** `multipass delete --purge qwen` removes the VM and the 18 GB model. Uninstalling Multipass removes the rest. Nothing else on the Mac changes.
7. **Another machine.** Run part B on any Ubuntu 24.04 or 26.04 machine or cloud VM with 32 GB of memory. The steps from section 5 on are the same.

If Claude Code feels slow after ECC, use `/plugin` to disable `ecc@ecc`, or switch the hook profile from `strict` to `standard`. `/plugin uninstall ecc@ecc` and deleting `.claude/rules/ecc` remove it.

## Switching to another model

Keep the same VM. Each inference snap is a separate snap with its own port, so a second model installs next to the first (for example Qwen 3.6: `qwen3-6`, ports 8342 and 8343). Memory, not disk, is the limit, so run one model at a time:

```bash
sudo snap stop --disable qwen3-coder      # keeps it installed, frees its memory
time sudo snap install qwen3-6
qwen3-6 status
```

To go back: `sudo snap stop --disable qwen3-6` and `sudo snap start --enable qwen3-coder`. Point the scripts at the port that `status` prints.

| Snap | Model on the `cpu` engine | Disk | Fits a 26 GB VM? |
|---|---|---|---|
| `qwen3-coder` | Qwen3-Coder-30B-A3B, Q4_K_M | 18 GB | yes |
| `qwen3-6` | Qwen3.6-35B-A3B, Q4_K_M | 22 GB | tight: give the VM 28 GB or use a small context |

Disk: two models need about 40 GB of the VM's 80 GB. To free it, `sudo snap remove --purge qwen3-coder` removes a model for good. A new VM is only needed to compare Ubuntu releases or VM settings.

## 11. Stop or remove the VM

```bash
multipass stop qwen               # frees the memory, keeps everything
multipass delete --purge qwen     # removes the VM and the model
```

## Record

| Step | Value |
|---|---|
| `multipass version` | |
| `snap version` (snapd) | |
| `time sudo snap install qwen3-coder` | |
| `qwen3-coder status`: engine, endpoint | |
| pytest | |
| smoke test answer time | |
| `measure_snap.py`: disk, memory, tokens per second | |
| `run_evals.py`: pass@1 per pack | |
| ECC version, plugin scope, hook profile | |
| Qwen Code: connects to the snap? rule warnings? | |
| Memory pressure during an eval run | |

