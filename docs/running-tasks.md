# Step 3 — Launch GPU Tasks, Record Rollout Videos & Switch/Stop

Once your task shards and runtime are registered ([Step 2](runtime-setup.md)), launch any installed task on your NVIDIA RTX GPU, run closed-loop rollouts with automatic `rollout.mp4` recording, and switch or stop sessions cleanly.

---

## 1. Launch a Task on GPU (CLI or Interactive Browser Console)

Select an installed task, accept the EmbodiVerse asset terms and NVIDIA runtime terms on first launch, and wait until GPU warmup reaches **`READY`** (first-time RTX shader & CUDA kernel compilation takes **~5–13 minutes**; cached subsequent launches are significantly faster).

Choose either **Option A (Terminal CLI)** or **Option B (Browser Console)**:

### Option A — Launch via Terminal CLI (`ev_client.py`)

```bash
# 1) List all locally installed task IDs
python ./task_env/tooling/ev_client.py tasks

# 2) Launch task E001-T201 on GPU and wait until READY (type `I AGREE` on first-time prompt)
python ./task_env/tooling/ev_client.py start --task E001-T201
```

### Option B — Launch & Preview via Interactive Browser Console (`console.py`)

Prefer a visual web panel with a task selector dropdown, seed & lighting controls, warmup progress, and live RGB camera preview? Start the local browser console:

```bash
python ./task_env/tooling/console.py --port 8878
```

Open **http://127.0.0.1:8878** in your browser, choose a task from the dropdown, check both license boxes, and click **Accept & Launch Task**. Once it shows **Task ready**, you can inspect live camera observations in the browser and run your Python policy in another terminal.

*(Working on a remote headless GPU server? Forward port `8878` over SSH with `ssh -N -L 127.0.0.1:8878:127.0.0.1:8878 user@gpu-server` or VS Code Remote-SSH port forwarding; see [Headless GPU Servers & Browser Console](local.md).)*

---

## 2. Run the Closed-Loop Demo & Save Rendered Video (`rollout.mp4`)

Run closed-loop control against the active GPU task (`~/.embodiverse/connection.json` is loaded automatically) and save both per-step RGB camera PNGs and an encoded H.264 MP4 video:

```bash
# Run 15 policy steps and save rendered video + frames to ./gpu_eval_out/
python examples/minimal_example.py --steps 15 --fps 5 --out ./gpu_eval_out

# Optional: record a specific public camera ID listed in ./gpu_eval_out/description.json
python examples/minimal_example.py --steps 15 --camera camera_0 --fps 5 --out ./gpu_eval_cam0
```

Saved outputs inside `./gpu_eval_out/`:
- **`rollout.mp4`**: H.264 (`yuv420p`) rendered video compiled automatically via `ffmpeg` from every step's camera frame.
- **`frames/frame_0000.png` … `frame_0015.png`**: The initial RGB frame and one frame per completed policy action. An early termination produces fewer frames.
- **`description.json` & `rollout_summary.json`**: Public task instruction, camera IDs, anonymous channel bounds, and rollout step summary. When the task service provides usage statistics, the summary includes the latest [usage snapshot](interface.md#checking-episode-usage).

---

## 3. Switch to Another Task or Stop the Simulation

To evaluate a different task, pass the new `--task <TaskID>` to `ev_client.py start` (or select another task in the browser console)—`start` automatically stops the previous session, cleans its temporary workspace, and launches the new task. Run `stop` when finished to free GPU VRAM.

```bash
# Switch to another task by changing `--task <TaskID>`
python ./task_env/tooling/ev_client.py start --task E086-T301
python examples/minimal_example.py --steps 15 --out ./gpu_eval_E086

# Stop the active GPU simulation when done
python ./task_env/tooling/ev_client.py stop
```

---

**[← Step 2: Download Tasks & Install Runtime](runtime-setup.md)** · [Back to README](../README.md) · **Next: [Step 4 — Plug In Your Agent / Policy →](interface.md)**
