# Step 2 — Download Task Packages, Install Isaac Sim + Newton + Blender & Register Service

Keep your `embodiverse` Conda environment (or `.venv`) active in your `embodiverse-client` directory. This guide downloads the released task shards from Hugging Face ([`MirroS-Lab/EmbodiVerse`](https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse)), performs the one-time **Isaac Sim + Newton + Blender 5.2.3 LTS** installation before launching tasks, and starts the local task service—**no `sudo` required** (encrypted task assets are decrypted on demand only after explicit license acceptance and automatically cleaned up on stop/exit).

---

## Release Package Layout

- **`embodiverse-core.tar.gz`** *(shared launcher)*: Contains the simulation bridge, pinned Isaac Sim + Newton dependency lockfiles (`requirements/task-runtime.txt`), portable Blender 5.2.3 LTS installer (`tooling/install_blender.sh`), and local control tools (`tooling/`). Unpacked once and shared across all tasks.
- **`tasks/<TaskID>.tar.gz`** *(per-task shard)*: Contains the 3D USD scene, robot model, and step-level verifier for one specific task (e.g., `tasks/E001-T201.tar.gz`). Download all [98 published tasks](tasks.md) or select individual shards.
- **`~/.embodiverse/connection.json`** *(auto-generated local link)*: Created automatically during registration with a random `127.0.0.1` port and local token so your Python scripts can talk to the local simulation service. **You never need to create or edit this file manually**—all SDK commands load it automatically.

---

## 1. Download Task Packages & Unpack Core Launcher

Download the shared core archive and task shards from Hugging Face (`MirroS-Lab/EmbodiVerse`) into `./task_env`, then extract `embodiverse-core.tar.gz` to expose `tooling/` and `requirements/`:

```bash
# Run `hf auth login` once first if downloading a private/gated release
hf download MirroS-Lab/EmbodiVerse --repo-type dataset --local-dir ./task_env

# Extract the shared launcher and runtime lockfiles
tar -xzf ./task_env/embodiverse-core.tar.gz -C ./task_env
```

> **Tip (Download a single task only)**: To download just one task shard (e.g., `E001-T201`) instead of the full dataset:
> ```bash
> hf download MirroS-Lab/EmbodiVerse manifest.json embodiverse-core.tar.gz tasks/E001-T201.tar.gz \
>   --repo-type dataset --local-dir ./task_env
> tar -xzf ./task_env/embodiverse-core.tar.gz -C ./task_env
> ```

---

## 2. Install Isaac Sim + Newton + Blender Runtime (One-Time Setup, Python 3.12)

The runtime lockfile pins Isaac Sim 6.1.0.0 and Newton 1.5.0 for Python 3.12. Both options install the Python packages from PyPI and NVIDIA’s wheel index—**no `sudo` required**. Tasks that use Blender require Blender 5.2.3 LTS or a compatible installation (`~/.local/share/embodiverse-blender` by default).

Choose **Option A (Conda)** or **Option B (Standalone Script)**:

### Option A — Install into Your Conda Environment (Recommended)

Uses `uv pip` as a fast parallel wheel installer to install all packages **directly inside your active `embodiverse` Conda environment** (`$CONDA_PREFIX`—no separate `uv` environment is created; if keeping your policy separate, run `conda create -n embodiverse-sim python=3.12 -y && conda activate embodiverse-sim` first), then installs portable **Blender `5.2.3 LTS`** into `~/.local/share/embodiverse-blender`:

```bash
pip install uv==0.13.0
uv pip install --python "$CONDA_PREFIX/bin/python" \
  --default-index https://pypi.org/simple \
  --index https://pypi.nvidia.com \
  --index-strategy unsafe-best-match \
  -r ./task_env/requirements/task-runtime.txt

# One-time portable Blender 5.2.3 LTS install (skipped automatically if already installed)
bash ./task_env/tooling/install_blender.sh
```

*(Already have Blender `5.2+` at a custom path? Skip `install_blender.sh` and run `EMBODIVERSE_BLENDER=/path/to/blender python3 ./task_env/tooling/install_local.py` in Step 3.)*

### Option B — Standalone Installer (Without Conda)

Automatically bootstraps standalone Python `3.12.14` + `uv`, installs all locked Isaac Sim + Newton packages into `~/.local/share/embodiverse-runtime` (or `/opt/embodiverse-runtime` if invoked as `root`), and installs portable **Blender `5.2.3 LTS`**:

```bash
bash ./task_env/tooling/install_runtime.sh
```

---

## 3. Register Task Shards & Start the Local Task Service

Auto-detect your `embodiverse` Conda runtime (or `~/.local/share/embodiverse-runtime`), register all downloaded `tasks/*.tar.gz` shards into `~/.local/share/embodiverse-task` (no `sudo` required; compatible with Slurm/Enroot/Apptainer single-UID containers), start the background local task service, and create `~/.embodiverse/connection.json`:

```bash
python3 ./task_env/tooling/install_local.py
```

> **Tips**:
> - **Adding more tasks later**: Download new `tasks/<TaskID>.tar.gz` files into `./task_env/tasks/` and re-run `python3 ./task_env/tooling/install_local.py`. Existing `~/.embodiverse/connection.json` credentials are preserved automatically.
> - **Custom Conda env or separate data disk**: Pass `--runtime "$CONDA_PREFIX"` to select a specific Conda environment explicitly, or `--install-root /data/embodiverse-task` if `$HOME` has limited free disk space. See [Headless GPU Servers & Runtime Options](local.md#3-advanced-install_localpy-options-multi-conda--custom-disks) for details.

---

**[← Step 1: Installation & Mock Check](installation.md)** · [Back to README](../README.md) · **Next: [Step 3 — Launch Tasks & Record Video →](running-tasks.md)**
