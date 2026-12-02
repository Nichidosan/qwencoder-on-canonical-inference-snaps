# Setup on a Mac: VM, Ubuntu, snap, ECC, first runs

Inference snaps run on Linux, so on a Mac the snap runs in an Ubuntu virtual machine. Claude Code with ECC runs on the Mac itself and works on the same repo folder.

Written for an Apple silicon Mac with 36 GB of memory and macOS 14 or later; scale the VM sizes for other machines. Each Mac step gives the app way first (GitHub Desktop, Finder, the Claude desktop app, the Multipass app, Activity Monitor) and the Terminal commands after it. Inside the VM there is no desktop, so those steps are commands typed into the VM's shell. The steps have not been run end to end yet: the record table at the end collects the real output. Do the parts in order: A works without the VM, C needs the local model from B. Each step ends with what you should see.

```
macOS (36 GB)
│   Part A: Claude Code + ECC, now
│   Part B: VM and snap
│   Part C: Qwen Code + ECC on the local model, after B
├── Claude Code + ECC          works on ~/dev/qwencoder-on-canonical-inference-snaps
└── Multipass VM "qwen" (Ubuntu 26.04 LTS, arm64, 26 GB)
    ├── qwen3-coder snap        cpu engine, API on 127.0.0.1:8340
    └── lab scripts             read the repo through a mount
```

# Part A · Claude Code with ECC (now)

## 1. Get the repo

Clone it into a local folder. Keep it out of iCloud Drive: iCloud files can be cloud-only, and the VM in part B mounts a local folder.

With GitHub Desktop (https://desktop.github.com): **File → Clone Repository → URL**, paste `https://github.com/Nichidosan/qwencoder-on-canonical-inference-snaps`, set **Local Path** to a `dev` folder in your home folder, then **Clone**. In Finder, the folder appears under your home folder → `dev`.

Or in Terminal:

```bash
mkdir -p ~/dev
git clone https://github.com/Nichidosan/qwencoder-on-canonical-inference-snaps.git ~/dev/qwencoder-on-canonical-inference-snaps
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
cd ~/dev/qwencoder-on-canonical-inference-snaps
claude
```

Then, in Claude Code:

```
/plugin marketplace add https://github.com/affaan-m/ECC
/plugin install ecc@ecc
```

Pick **project** scope if asked, so ECC applies to this repo only.

Without Terminal: in the Claude desktop app, **Settings → Plugins → Add marketplace**, enter `affaan-m/ECC`, then install `ecc` with **Add to this computer**. It then loads in every local session (Code tab or Cowork on this Mac), not in cloud sessions. Check by typing `/` in a new local session: ECC's commands start with `ecc:`. Do not also run ECC's `install.sh`: the README says the plugin and a full manual install should not be stacked.

Rules are a separate step: the plugin does not install them. ECC's README says to start with `rules/common` plus one language pack, and to copy whole folders. Copy `common` and `python` into this repo.

With Finder: on https://github.com/affaan-m/ECC choose **Code → Download ZIP** and open the ZIP. In the repo folder, press **Cmd+Shift+.** to show hidden folders, open `.claude` (create it if missing), create `rules`, then `ecc` inside it, and drag the ZIP's `rules/common` and `rules/python` folders into `ecc`. The ZIP's `VERSION` file holds the ECC version. Cmd+Shift+. again hides the hidden folders.

Or in Terminal:

```bash
git clone https://github.com/affaan-m/ECC.git ~/dev/ECC
cd ~/dev/qwencoder-on-canonical-inference-snaps
mkdir -p .claude/rules/ecc
cp -R ~/dev/ECC/rules/common ~/dev/ECC/rules/python .claude/rules/ecc/
cat ~/dev/ECC/VERSION
```

In Claude Code, `/plugin` lists `ecc@ecc`, and `/context all` lists the rule files under Memory files. Record the version that `VERSION` prints.

Optional: ECC's hooks run in the `standard` profile by default. For `strict`, set `ECC_HOOK_PROFILE=strict` in the `env` block of `.claude/settings.json`, then start a new session.

First ECC session (no VM needed): ask Claude Code to run the `verification-loop` skill on the repo, and add the result to the evidence log in `docs/ecc-usage.md`.

# Part B · VM, Ubuntu and the snap

## 3. Will it fit?

| Item | Size | Source |
|---|---|---|
| Model in the snap (Q4_K_M, the only quantisation it ships) | 18 GB on disk | snap `model.yaml` |
| Memory given to the VM | 26 GB, leaving about 10 GB for macOS | this guide |
| Disk given to the VM | 80 GB (snap, one sideloaded model, results) | this guide |
| Free disk on the Mac | at least 100 GB | VM disk plus room for macOS |

The VM sees no Apple GPU, so the snap uses its `cpu` engine on arm64. The 8-bit model (Q8_0, 32.5 GB) does not fit: it needs more memory than a VM on a 36 GB Mac can be given. Section 9 covers the quantisations that do fit.

## 4. Install Multipass (Canonical's VM tool)

1. Download the macOS installer from https://canonical.com/multipass/download/macos and run it with an admin account. Multipass needs macOS 14 or later.
2. Open **Multipass** from Spotlight or Launchpad. Its window has a Catalogue of images and an Instances list, and an icon in the menu bar. The Multipass app is marked MVP in its documentation (added in 1.14), so the Terminal commands below stay as the fallback.
3. To check the version in Terminal:

```bash
multipass version
```

You should see a `multipass` and a `multipassd` version.

Multipass is Canonical's command-line tool for Ubuntu VMs. On macOS it runs them with QEMU by default (`local.driver=qemu`); the other option is Apple's Virtualization framework (`applevz`, in preview since Multipass 1.17). Keep QEMU: `applevz` does not support native mounts, which section 7 uses. LXD and KVM are Linux-only and do not apply on a Mac.

## 5. Create the Ubuntu VM

With the Multipass app: in **Catalogue**, pick Ubuntu 26.04 LTS (24.04 LTS if 26.04 is not listed) and open its launch settings. Set the name to `qwen`, 8 CPUs, 26 GB memory and 80 GB disk. Add a mount now: source `~/dev/qwencoder-on-canonical-inference-snaps` on the Mac, target `/home/ubuntu/lab` in the VM; that does section 7. Launch, then wait until `qwen` shows as running under **Instances**, and open a shell from there.

Or in Terminal:

```bash
multipass find
multipass launch 26.04 --name qwen --cpus 8 --memory 26G --disk 80G
multipass info qwen
```

`multipass find` should list 26.04. If it does not, use `24.04` in the launch line; everything else stays the same. You should see `State: Running`, `Release: Ubuntu 26.04 LTS`, 26 GB memory and about 80 GB disk. Leave a few CPU cores for macOS: on a 12-core Mac, 8 for the VM is a good start.

In the VM's shell (or `multipass shell qwen` in Terminal):

```bash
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

`time` prints how long the download and install took: write it down. At 100 Mbit/s, 18 GB takes about 25 minutes to download (30 min 23 s on 1 Dec 2026). `status` should show the `cpu` engine and an endpoint on port 8340.

In a 26 GB VM, cap the context before the first request, or the server is killed for lack of memory while it loads and restarts in a loop (`journalctl -u snap.qwen3-coder.server` shows `oom-kill`):

```bash
sudo qwen3-coder set --no-restart env.llama-arg-ctx-size=32768
sudo snap restart qwen3-coder
```

Loading then takes about 4 minutes; until it is done the API answers `503 Loading model`. Undo with `sudo qwen3-coder unset env.llama-arg-ctx-size`.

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

Then on the Mac, `multipass info qwen` gives the VM's IPv4 address: open `http://<that address>:8341`. That address is on the private network between the Mac and the VM. Put the setting back with `sudo qwen3-coder unset webui.http.host` and `sudo snap restart qwen3-coder`.

## 7. Mount the repo in the VM

Skip this if you added the mount when launching the VM in the Multipass app. To add it later in the app, stop `qwen`, edit its mounts, and start it again.

Or in Terminal on the Mac:

```bash
multipass stop qwen
multipass mount --type native ~/dev/qwencoder-on-canonical-inference-snaps qwen:/home/ubuntu/lab
multipass start qwen
```

In the VM, `ls ~/lab` shows the repo. A native mount needs the VM stopped while it is added. Without `--type native`, Multipass makes a classic mount, which first installs the `multipass-sshfs` snap from the Snap Store inside the VM; on 1 Dec 2026 that failed during a Snap Store outage.

## 8. Tests and first runs

Inside the VM:

```bash
sudo apt install -y python3-pytest
cd ~/lab
python3 -m pytest -q
```

Expected in the VM: `247 passed` (on the Mac, 4 of them are skipped). Then:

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

The `set` command asks for confirmation and restarts the snap. The model list then shows the new name. Run section 8 again, then switch back with `sudo qwen3-coder unset env.model-file` and `sudo qwen3-coder unset env.model-name`.

# Part C · Qwen Code with ECC on the local model (after part B)

## 10. Qwen Code and ECC
Do this only after part B works: `qwen3-coder chat` answers and the evals ran.

Inside the VM, install Node.js, Qwen Code and ECC's Qwen files, then point Qwen Code at the snap's OpenAI-compatible endpoint. Qwen Code needs Node.js 22 or newer; the `node` snap installs Node.js 24.

```bash
sudo snap install node --classic
npm config set prefix ~/.npm-global
echo 'export PATH=$HOME/.npm-global/bin:$PATH' >> ~/.bashrc && source ~/.bashrc
npm install -g @qwen-code/qwen-code@latest
qwen --version

git clone https://github.com/affaan-m/ECC.git ~/ECC
cd ~/ECC && ./install.sh --profile minimal --target qwen     # installs into ~/.qwen

export OPENAI_BASE_URL=http://localhost:8340/v1
export OPENAI_API_KEY=local
export OPENAI_MODEL=$(curl -s http://localhost:8340/v1/models | python3 -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
cd ~/lab && qwen
```

The npm prefix keeps global packages in your home folder, so no `sudo` is needed. The three variables come from Qwen Code's authentication guide; the local snap ignores the key, but the variable must be set. Checked on 1 Dec 2026 against a local test server on port 8340 (Qwen Code 0.29.1, ECC 2.2.3): Qwen Code used only these three variables, and ECC's Qwen install added about 10,800 tokens of always-loaded context, which Qwen Code flags with a warning. ECC lists its Qwen support as experimental. Then run the same task through both harnesses, as in the "Two harnesses" idea in `IDEAS.md`.

## 11. Free memory, shrink or remove

The VM holds its memory while it runs. Each step below uses commands from the snap and Multipass documentation.

| Goal | Where | Command |
|---|---|---|
| Stop the model, keep it installed | VM | `sudo snap stop --disable qwen3-coder` (back on with `sudo snap start --enable qwen3-coder`) |
| Free all of the VM's memory | Mac | Multipass app: stop `qwen` under Instances. Terminal: `multipass stop qwen` (back on with `multipass start qwen`) |
| Give the VM less memory or fewer CPUs | Mac | Multipass app: stop `qwen`, edit its resources to 22 GB and 6 CPUs, start it. Terminal: `multipass stop qwen`, then `multipass set local.qwen.memory=22G` and `multipass set local.qwen.cpus=6`, then `multipass start qwen`. 22 GB still holds the Q4_K_M model |
| Use a smaller model file | VM | Sideload IQ4_XS (16.4 GB) as in section 9 |
| Remove the VM and the model | Mac | Multipass app: delete `qwen` (permanent, same as the command). Terminal: `multipass delete --purge qwen` |

Uninstalling Multipass removes the rest. To run part B somewhere else, any Ubuntu 24.04 or 26.04 machine with 32 GB of memory works from section 6 on.

## 12. Switching to another model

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
| Qwen Code: connects to the snap? warnings? | |
| Memory pressure during an eval run (Activity Monitor → Memory tab, graph at the bottom) | |

