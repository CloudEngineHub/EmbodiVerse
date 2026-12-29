# Step 1 — Prerequisites, SDK Installation & Mock Protocol Check

This guide covers hardware and OS prerequisites, installing the lightweight **`embodiverse-client`** Python SDK, and running a 5-second CPU-only protocol check before downloading simulation assets.

> **Prefer automated setup?** Hand [`skills/embodiverse-quickstart/SKILL.md`](../skills/embodiverse-quickstart/SKILL.md) to your AI coding agent (Claude Code, Codex, Gemini CLI, Cursor, Antigravity, etc.) to run Steps 1–4 automatically.

---

## 1. Prerequisites & System Dependencies

- **OS & Architecture**: **Ubuntu 22.04 LTS or 24.04 LTS (`x86_64`, `GLIBC >= 2.35`)**. **No `sudo` / `root` privileges required**—works directly for regular Linux users as well as HPC/cloud containers (including Slurm + Enroot, Apptainer/Singularity, and rootless Docker).
- **GPU & NVIDIA Driver**: **NVIDIA RTX GPU** (RT Cores required for RTX ray-traced rendering; **>= 12 GB free VRAM** required, **16–24+ GB VRAM** recommended) with **NVIDIA Linux Driver `535.129+`** (`550+` recommended) supporting CUDA, Vulkan, and headless EGL (`nvidia-smi` must detect your GPU).
- **Disk space** — The 98 task archives total 111.2 GiB. If the downloads and installation share a disk, allow space for both copies, the runtime, temporary files and shader caches. For a smaller install, start with [one task](runtime-setup.md#1-download-task-packages--unpack-core-launcher).
- **Python Version Requirements**:
  - **Single Conda Environment (Simplest)**: Use **Python `3.12`** (`conda create -n embodiverse python=3.12 -y`), which supports both `embodiverse-client` and the **Isaac Sim + Newton** simulation wheels (`cp312`) in one environment.
  - **Separate Policy & Simulation Environments (Optional)**: Because your policy communicates with the simulator over local loopback HTTP (`127.0.0.1`), if your own VLM/VLA/RL model requires **Python `3.10` or `3.11`** or conflicting dependencies, you can run `embodiverse-client` inside your model's Conda environment (`Python 3.10–3.12`) while keeping **Isaac Sim + Newton** in a dedicated **Python `3.12`** environment (`conda create -n embodiverse-sim python=3.12 -y` or `~/.local/share/embodiverse-runtime`).
- **System Libraries (if not already present in your host or container image)**: Vulkan, EGL/OpenGL, X11, OpenMP, `xz-utils`, and `ffmpeg` (for `rollout.mp4` video encoding). On a bare Ubuntu machine with `sudo`, install them once with:

```bash
sudo apt-get update && sudo apt-get install -y \
  git curl ca-certificates xz-utils ffmpeg \
  libvulkan1 vulkan-tools libegl1 libgl1 libglu1-mesa \
  libgomp1 libatomic1 libx11-6 libxext6 libxi6 libxfixes3 libxrender1 libxkbcommon0 \
  libxrandr2 libxcursor1 libxxf86vm1 libsm6 libice6 \
  python3 python3-venv
```

*(On managed GPU clusters or Slurm/Enroot/Apptainer containers without `sudo`, skip this step if the base image already provides Vulkan/EGL/OpenGL and `ffmpeg`.)*

---

## 2. Clone & Install `embodiverse-client` (Conda or `venv`)

Create your Python environment and install the `embodiverse-client` SDK plus Hugging Face CLI (`hf`) for downloading task packages.

**Option A — Using Conda (Recommended):**

```bash
git clone https://github.com/MirroS-Lab/EmbodiVerse.git embodiverse-client
cd embodiverse-client

conda create -n embodiverse python=3.12 -y
conda activate embodiverse
pip install -U pip
pip install . huggingface_hub
```

**Option B — Using Python `venv`:**

```bash
git clone https://github.com/MirroS-Lab/EmbodiVerse.git embodiverse-client
cd embodiverse-client

python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install . huggingface_hub
```

---

## 3. Run a 5-Second Protocol Check (No GPU Required)

Verify your SDK installation right away using a built-in mock server and inspect the exact `describe → observe → image → act` closed-loop data format before downloading simulation assets:

```bash
python examples/minimal_example.py --mock
```

Expected output:

```text
[1/4] Connected to local task (http://127.0.0.1:...)
[2/4] Task spec loaded: E001-T201 | 8 control channels | control_dt=0.005s
[3/4] Running 5 closed-loop policy steps...
      action 1/5 -> control_step=10 | sim_time=0.05s | terminated=False
      ...
      action 5/5 -> control_step=50 | sim_time=0.25s | terminated=False
[4/4] Done! Saved rendered video (minimal_out/rollout.mp4), 6 frames (minimal_out/frames), and summary to minimal_out
```

Inspect `./minimal_out/` for:
- `rollout.mp4` — encoded H.264 rollout video
- `frames/frame_0000.png` … `frame_0005.png` — per-step camera frames
- `description.json` — task prompt & channel bounds
- `rollout_summary.json` — executed control steps, simulation time and request counts by operation

---

[Back to README](../README.md) · **Next: [Step 2 — Download Tasks & Install Runtime →](runtime-setup.md)**
