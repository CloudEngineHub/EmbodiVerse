# Headless GPU Servers, Browser Console & Runtime Options

EmbodiVerse task packages run headlessly on **Ubuntu 22.04 / 24.04 LTS (`x86_64`)** machines equipped with an **NVIDIA RTX GPU** (`>= 12 GB` free VRAM, NVIDIA Driver `535.129+`). For initial installation steps, start with [Step 1: Installation](installation.md) or the [README Quick Start](../README.md#-quick-start).

---

## 1. Interactive Local Browser Console (`console.py`)

Alongside the CLI (`ev_client.py`), every unpacked `./task_env/tooling/` directory includes a lightweight loopback web console (`console.py`) that reads `~/.embodiverse/connection.json` automatically:

```bash
python ./task_env/tooling/console.py --port 8878
```

Open **http://127.0.0.1:8878** (or **http://localhost:8878**) in your browser to:
- Select any installed task shard (`E001-T201`, `E025-T202`, `E078-T404`, `E086-T301`, `E103-T101`, etc.) from a dropdown;
- Configure initial random seed and lighting scale (for tasks supporting adjustable lighting);
- Accept the EmbodiVerse asset terms and NVIDIA runtime license checkboxes and click **Accept & Launch Task**;
- Monitor Isaac Sim + Newton warmup progress, view live RGB camera observations, step a 1-tick hold-pose action, or click **Stop Task & Clean Workspace**.

> **Note**: Closing the browser tab or pressing `Ctrl+C` on `console.py` stops only the web UI—an already launched GPU task stays active so your Python policy can interact with it. Click **Stop Task & Clean Workspace** in the UI or run `python ./task_env/tooling/ev_client.py stop` when finished to release GPU VRAM.

---

## 2. Working on a Remote Headless Linux GPU Server (SSH)

If your RTX GPU machine is a remote server in a lab rack or cloud cluster:

### Option A — Run CLI & Python Policy Directly over SSH (Simplest)

Run `ev_client.py start --task <TaskID>` and `python examples/minimal_example.py --out ./gpu_eval_out` directly in your SSH terminal on the GPU server, then download `./gpu_eval_out/rollout.mp4` via `scp` or VS Code's file explorer to watch the rendered rollout video locally.

### Option B — Forward the Browser Console (`8878`) over SSH

To use the visual browser console (`console.py`) from your laptop while simulation runs on the remote GPU server:

1. On the **remote GPU server**, start the console:
   ```bash
   python ./task_env/tooling/console.py --port 8878
   ```
2. On your **local laptop** (or automatically via VS Code Remote-SSH **Ports** tab), forward port `8878` keeping the same port number on both ends:
   ```bash
   ssh -N -L 127.0.0.1:8878:127.0.0.1:8878 user@YOUR_GPU_SERVER
   ```
3. Open **http://127.0.0.1:8878** in your laptop browser.

### Option C — Run Your Policy on a Separate Workstation over SSH

If your VLM/VLA policy runs on a local workstation while the task service runs on a remote Linux RTX host, copy `~/.embodiverse/connection.json` (`chmod 600`) to your workstation and forward the exact loopback service port:

```bash
mkdir -p "$HOME/.embodiverse" && chmod 700 "$HOME/.embodiverse"
scp user@YOUR_GPU_SERVER:~/.embodiverse/connection.json "$HOME/.embodiverse/connection.json"
chmod 600 "$HOME/.embodiverse/connection.json"

EV_PORT=$(python3 -c 'import json,pathlib,urllib.parse; p=pathlib.Path.home()/".embodiverse/connection.json"; print(urllib.parse.urlsplit(json.loads(p.read_text())["endpoint"]).port)')
ssh -N -L "127.0.0.1:$EV_PORT:127.0.0.1:$EV_PORT" user@YOUR_GPU_SERVER
```

Keep the local and remote port numbers identical (`$EV_PORT:$EV_PORT`), as the loopback service validates the HTTP `Host` header. Always run `ev_client.py stop` before closing the session to release GPU memory and temporary runtime workspaces.

---

## 3. Advanced `install_local.py` Options (Multi-Conda, Custom Disks & Containers)

`python3 ./task_env/tooling/install_local.py` runs without `sudo` (including inside Slurm + Enroot, Apptainer/Singularity, and rootless Docker containers) and supports optional flags for custom server layouts:

- **Separate Policy & Simulation Conda Environments (`--runtime`)**:
  If your policy uses `Python 3.10` or `3.11` while Isaac Sim + Newton (`cp312`) is installed in a dedicated Conda environment (e.g., `embodiverse-sim`), pass its path explicitly:
  ```bash
  python3 ./task_env/tooling/install_local.py --runtime "$HOME/miniconda3/envs/embodiverse-sim"
  ```
- **Custom Installation Disk (`--install-root`)**:
  If `$HOME` has limited disk space, store installed task shards and runtime caches on any user-writable mounted volume (e.g., `/data/$USER/embodiverse-task` or `$SCRATCH/embodiverse-task`):
  ```bash
  mkdir -p /data/$USER/embodiverse-task
  python3 ./task_env/tooling/install_local.py --install-root /data/$USER/embodiverse-task
  ```
- **Installing Additional or Updated Packages**:
  Download new `tasks/<TaskID>.tar.gz` shards (or an updated `embodiverse-core.tar.gz` extracted with `tar -xzf ./task_env/embodiverse-core.tar.gz -C ./task_env`) and re-run `python3 ./task_env/tooling/install_local.py`. Existing `~/.embodiverse/connection.json` credentials are preserved automatically.

[Python SDK & Video Recording](interface.md) · [Tasks, Leaderboard & Evaluation](tasks.md) · [Back to README](../README.md)
