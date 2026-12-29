---
name: embodiverse-quickstart
description: End-to-end automated setup and execution skill for EmbodiVerse local task packages on Ubuntu Linux + NVIDIA RTX GPUs. Guides an AI coding agent through system preflight checks, SDK installation, mock protocol check, downloading task shards from Hugging Face (MirroS-Lab/EmbodiVerse), installing the Isaac Sim + Newton + Blender 5.2.3 LTS runtime, registering the local task service, launching a GPU task, recording rollout.mp4, and plugging in a custom policy.
---

# EmbodiVerse End-to-End Quickstart Skill

Use this skill when a user asks you to install, configure, verify, or run **EmbodiVerse** local task environments on their Ubuntu Linux + NVIDIA RTX GPU machine.

## Agent Operating Rules

- **Pause for human confirmation** before:
  1. Running `sudo apt-get` if optional system libraries are missing on a bare Ubuntu host (all EmbodiVerse runtime, Blender, and task-service installation steps work without `sudo`);
  2. Accepting first-time **EmbodiVerse Asset Terms** and **NVIDIA Isaac Sim / Newton Runtime License** prompts (`I AGREE` in `ev_client.py start` or checkboxes in `console.py`). Never bypass or auto-accept legal license terms without the user's explicit consent.
- **Preserve existing user environments and data**: Never overwrite an existing Conda env, `./task_env`, or `~/.embodiverse/connection.json` unless requested.
- **Be patient during first-run GPU warmup**: First-time RTX shader & CUDA kernel compilation in `ev_client.py start` takes **~5–13 minutes**. Do not kill the process prematurely; poll status/logs calmly.
- **Always release GPU VRAM** with `ev_client.py stop` when the user finishes testing or asks to clean up.

---

## Step 0 — Preflight Environment Discovery

Run a read-only check first to detect the machine's capabilities and choose the right path:

```bash
uname -a
cat /etc/os-release | grep -E '^(NAME|VERSION_ID)='
ldd --version | head -n 1
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
df -h . /opt 2>/dev/null || df -h .
which conda uv python3 ffmpeg blender git curl || true
```

Verify the required baseline before proceeding:
- **OS & Arch**: Ubuntu 22.04 LTS or 24.04 LTS (`x86_64`, `GLIBC >= 2.35`). **No `sudo` required**—works for regular Linux users as well as Slurm/Enroot/Apptainer/Docker containers.
- **GPU & Driver**: NVIDIA RTX GPU (RT Cores required) with **>= 12 GB free VRAM** (16–24+ GB recommended) and NVIDIA Linux Driver **`535.129+`** (`550+` recommended).
- **Disk space** — Check both the download directory and the install destination. The full release contains 111.2 GiB of compressed task archives. Allow additional space for installed assets, the runtime, extraction and shader caches.

Confirm the download scope and Python runtime layout.
1. **Tasks** — Follow the user's requested scope. For the full release, check both volumes first. If space is limited, offer the starter task (`E001-T201`) or a larger disk.
2. **Python runtime layout**:
   - **Single Conda env (Default / Simplest)**: `conda create -n embodiverse python=3.12 -y` for both SDK and Isaac Sim + Newton (`cp312`).
   - **Separate policy & sim envs**: If the user's own model requires Python `3.10`/`3.11`, install `embodiverse-client` in their model env and Isaac Sim + Newton in a dedicated Python `3.12` Conda env (`embodiverse-sim`) or standalone `~/.local/share/embodiverse-runtime`.

---

## Step 1 — Verify / Install Required Ubuntu System Libraries

On a bare Ubuntu host with `sudo`, install Vulkan, EGL/OpenGL, X11, OpenMP, `xz-utils` (for Blender `.tar.xz` extraction), and `ffmpeg` (for `rollout.mp4` encoding) if missing. On managed HPC clusters or containers without `sudo`, skip this step if the base image already includes them:

```bash
sudo apt-get update && sudo apt-get install -y \
  git curl ca-certificates xz-utils ffmpeg \
  libvulkan1 vulkan-tools libegl1 libgl1 libglu1-mesa \
  libgomp1 libatomic1 libx11-6 libxext6 libxi6 libxfixes3 libxrender1 libxkbcommon0 \
  libxrandr2 libxcursor1 libxxf86vm1 libsm6 libice6 \
  python3 python3-venv
```

---

## Step 2 — Clone Repository & Install `embodiverse-client`

Skip cloning if already inside the `embodiverse-client` checkout.

**Option A — Conda (Recommended, Python 3.12):**

```bash
git clone https://github.com/MirroS-Lab/EmbodiVerse.git embodiverse-client
cd embodiverse-client

conda create -n embodiverse python=3.12 -y
conda activate embodiverse
pip install -U pip
pip install . huggingface_hub
```

**Option B — Python `venv`:**

```bash
git clone https://github.com/MirroS-Lab/EmbodiVerse.git embodiverse-client
cd embodiverse-client

python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install . huggingface_hub
```

---

## Step 3 — Run the 5-Second CPU Protocol Check (`--mock`)

Verify the SDK contract (`describe → observe → image → act`) and `ffmpeg` video encoding immediately before downloading GPU assets:

```bash
python examples/minimal_example.py --mock
```

Confirm these artifacts are created in `./minimal_out/`:
- `rollout.mp4` (H.264 encoded video)
- `frames/frame_0000.png` … `frames/frame_0005.png`
- `description.json` and `rollout_summary.json`

---

## Step 4 — Download Task Packages & Unpack Core

Download the selected files from `MirroS-Lab/EmbodiVerse` into `./task_env`.

- **Full release (98 tasks)**

  ```bash
  hf download MirroS-Lab/EmbodiVerse --repo-type dataset --local-dir ./task_env
  ```

- **Starter task only**

  ```bash
  hf download MirroS-Lab/EmbodiVerse manifest.json embodiverse-core.tar.gz tasks/E001-T201.tar.gz \
    --repo-type dataset --local-dir ./task_env
  ```

*(If Hugging Face returns an authentication or gated-repo error, instruct the user to run `hf auth login` first.)*

Unpack the shared core launcher and pinned runtime requirements:

```bash
tar -xzf ./task_env/embodiverse-core.tar.gz -C ./task_env
```

Verify `./task_env/tooling/install_local.py`, `./task_env/tooling/install_blender.sh`, and `./task_env/requirements/task-runtime.txt` exist.

---

## Step 5 — Install Isaac Sim + Newton + Blender Runtime (One-Time, Python 3.12)

No `sudo`, no Omniverse Launcher, and no manual Isaac Sim archive download are needed. All Python wheels install from PyPI and NVIDIA's wheel index, and **Blender 5.2.3 LTS** (`~/.local/share/embodiverse-blender`) is configured up front so Blender-rendered tasks work out of the box before launching any task.

- **Option A — Inside active Python 3.12 Conda environment (Recommended)**:
  *(If separating policy and sim envs, run `conda create -n embodiverse-sim python=3.12 -y && conda activate embodiverse-sim` first.)*

  ```bash
  pip install uv==0.13.0
  uv pip install --python "$CONDA_PREFIX/bin/python" \
    --default-index https://pypi.org/simple \
    --index https://pypi.nvidia.com \
    --index-strategy unsafe-best-match \
    -r ./task_env/requirements/task-runtime.txt

  # Install portable Blender 5.2.3 LTS into ~/.local/share/embodiverse-blender (idempotent; skips download if already present)
  bash ./task_env/tooling/install_blender.sh
  ```

  *(If the host already has Blender 5.2+ at a custom location, you can skip `install_blender.sh` and pass `EMBODIVERSE_BLENDER=/path/to/blender python3 ./task_env/tooling/install_local.py` in Step 6.)*

- **Option B — Standalone runtime (Without Conda, installs to `~/.local/share/embodiverse-runtime` + `~/.local/share/embodiverse-blender`)**:

  ```bash
  bash ./task_env/tooling/install_runtime.sh
  ```

---

## Step 6 — Register Task Shards & Start Local Task Service

Register all downloaded `./task_env/tasks/*.tar.gz` shards, start the local task service (no `sudo` required; works on regular hosts and Slurm/Enroot/Apptainer containers), and auto-generate `~/.embodiverse/connection.json`:

```bash
python3 ./task_env/tooling/install_local.py
```

Optional flags when needed:
- Specific Conda runtime: `--runtime "$CONDA_PREFIX"` (or `--runtime "$HOME/miniconda3/envs/embodiverse-sim"`)
- Separate data disk when `$HOME` is tight: `mkdir -p /data/$USER/embodiverse-task && python3 ./task_env/tooling/install_local.py --install-root /data/$USER/embodiverse-task`

Verify registration:

```bash
ls -l ~/.embodiverse/connection.json
python ./task_env/tooling/ev_client.py tasks
```

---

## Step 7 — Launch a Task on GPU & Run Closed-Loop Rollout

### 7.1 Start the Task on GPU

Ask the user to confirm acceptance of the EmbodiVerse asset terms and NVIDIA Isaac Sim / Newton runtime terms before running the first launch (`ev_client.py start` prompts `I AGREE` on first launch):

```bash
python ./task_env/tooling/ev_client.py start --task E001-T201
```

Wait until the task phase reports **`READY`** (first launch compiles RTX shaders & CUDA kernels: ~5–13 min; subsequent launches are much faster).

*(Optional visual console: `python ./task_env/tooling/console.py --port 8878` and open `http://127.0.0.1:8878`; on remote headless servers, forward port `8878` with `ssh -N -L 127.0.0.1:8878:127.0.0.1:8878 user@gpu-server`.)*

### 7.2 Execute Live GPU Closed-Loop Rollout & Save `rollout.mp4`

```bash
python examples/minimal_example.py --steps 15 --fps 5 --out ./gpu_eval_out
```

Verify completion by checking:
- `./gpu_eval_out/rollout.mp4` exists and is non-empty
- Check that the frame count matches `frames_saved` in the summary. An episode may terminate before the fifteenth action.
- `./gpu_eval_out/description.json` and `./gpu_eval_out/rollout_summary.json` are valid JSON

### 7.3 Switch Tasks, Stop Service, or Plug In a Custom Policy

- **Switch task** (automatically stops previous session and cleans workspace):
  ```bash
  python ./task_env/tooling/ev_client.py start --task E086-T301
  ```
- **Stop active GPU simulation & free VRAM**:
  ```bash
  python ./task_env/tooling/ev_client.py stop
  ```
- **Plug in a custom agent/policy**: Use `LocalClient.from_connection()` (`describe()`, `observe()`, `image(camera=...)`, `act({"targets": targets}, steps=1, reasoning=...)`, `model_files()` / `read_model()` on L1). Full API details and templates are in `docs/interface.md` and `examples/policy.py`.

---

## Troubleshooting Quick Reference

| Symptom | Likely Cause & Fix |
| :--- | :--- |
| `nvidia-smi` fails or driver `< 535.129` | Install/upgrade NVIDIA Linux Driver (`550+` recommended) on an NVIDIA RTX GPU host. |
| Vulkan / EGL / `libGL` errors on launch | Re-run Step 1 `apt-get install` for `libvulkan1`, `libegl1`, `libgl1`, and X11 libraries. |
| `uv pip install` fails on Python version | Isaac Sim + Newton wheels require **Python `3.12`** (`cp312`). Use a dedicated `python=3.12` Conda env or `install_runtime.sh`. |
| Blender-rendered task fails to start | Run `bash ./task_env/tooling/install_blender.sh` (or `EMBODIVERSE_BLENDER=/path/to/blender python3 ./task_env/tooling/install_local.py`) and restart the service. |
| Out of disk space under `$HOME` | Re-run `install_local.py` with `--install-root /path/to/larger_disk` (any user-writable directory). |
| `hf download` unauthorized / 401 | Run `hf auth login` and verify access to `MirroS-Lab/EmbodiVerse`. |
| First `ev_client.py start` seems slow | Normal on first launch (~5–13 min RTX shader compilation); check logs instead of aborting. |
| `rollout.mp4` not generated | Install `ffmpeg` (`sudo apt-get install -y ffmpeg`); PNG frames are still saved in `frames/`. |

---

## Completion Report Format

When finished, report back concisely to the user:
- Verified environment (OS, GPU, driver, Python env, install root)
- Downloaded shards & registered task count (`ev_client.py tasks`)
- Mock check result (`./minimal_out/rollout.mp4`)
- Live GPU task tested (`E001-T201` or user-specified task), rollout video path (`./gpu_eval_out/rollout.mp4`), and whether the GPU task is still running or stopped via `ev_client.py stop`.
