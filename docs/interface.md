# Step 4 — Python SDK, Custom Policies & Rollout Video Recording

`embodiverse-client` depends only on the Python standard library (`Python 3.10–3.12`), imports no simulator modules, and communicates with the isolated local task service over `127.0.0.1` HTTP/JSON. For first-time installation and launching a GPU task, complete [Step 1: Installation](installation.md), [Step 2: Runtime Setup](runtime-setup.md), and [Step 3: Launching Tasks](running-tasks.md) first (or run the automated agent skill [`skills/embodiverse-quickstart/SKILL.md`](../skills/embodiverse-quickstart/SKILL.md)).

---

## 1. Connecting via `LocalClient`

Once a released task shard has been started via `ev_client.py start --task <TaskID>` or the browser console (`console.py`), `LocalClient.from_connection()` automatically loads `~/.embodiverse/connection.json`:

```python
from pathlib import Path
from embodiverse_client import LocalClient

env = LocalClient.from_connection()  # Defaults to ~/.embodiverse/connection.json

# 1. Inspect installed task shards & current service status
print(env.tasks())
print(env.status())

# 2. Read public task instruction, control clock, channel bounds, and camera IDs
spec = env.describe()

# 3. Fetch current control step, simulation clock, joint state, and termination flag
obs = env.observe()
Path("camera_0.png").write_bytes(env.image())

# 4. Under nominal conditions, list and read public robot URDF / mesh files
for rel_path in env.model_files().get("files", []):
    raw_bytes = env.read_model(rel_path)

# 5. Command channel targets for `steps` control ticks (omitted channels hold reference target)
obs = env.act(
    {"targets": {"control_0": 0.0}},
    steps=10,
    reasoning="Hold current joint pose while inspecting initial state",
)

# 6. Optionally end the episode early with an explicit reason
if False:
    env.give_up(reason="Target out of workspace")
```

---

## 2. Action, Observation & Termination Contract

- **Anonymous Control Channels**: Channels are exposed in `spec["task"]["action"]["channels"]` as `control_0`, `control_1`, etc., with `unit`, `lower`, `upper`, and `kind`.
  - **Continuous channels** (joint position in `rad`/`m`, velocity in `rad/s`/`m/s`, effort, or thrust) accept finite floats within `[lower, upper]`.
  - **Discrete / binary switch channels** (such as welding arc or tool triggers exposing `allowed_values: [0, 1]`) accept only values in `allowed_values`.
- **Multi-Camera RGB Observations**:
  - `env.image()` returns PNG bytes from the primary public camera.
  - `env.image(camera="<camera_id>")` fetches a specific public camera listed in `spec["task"]["cameras"]` or `obs["observation"]["images"]`.
- **Step-Level Private Verification**: The simulation checks task goal and safety predicates after every control tick. There is no manual "declare success" call—`obs["terminated"]` becomes `True` automatically when goal criteria are met, an irreversible safety constraint fails, or the simulated time budget expires.
- **Episode Budget & Usage**: An episode ends only when the goal is reached, a frozen task rule fails, the simulated control-step budget (advanced solely by `act`) is used up, the host episode time limit expires, or you call `give_up`. `describe`, `observe`, `image`, `model_files` and `read_model` never consume the episode budget, and each SDK call reaches the task exactly once. Every response carries a `usage` snapshot (`control_steps_used`, `max_control_steps`, `control_steps_remaining`, `requests_total`, per-operation `request_counts`); `env.usage()` and `env.status()` return it without being counted. Requests are counted for transparency only (`request_limit_enforced: false`).
- **Host Episode Time Limit**: Each episode has a fixed host (real-time) limit of **12 hours (43,200 s)**, counted from the episode reset during task start-up (start-up after the reset, typically a few minutes, is included). It covers all agent thinking, SDK calls and simulation time. When it expires the episode ends as `budget_exhausted` with reason `wall_timeout`, scored as `failure`. The limit is enforced by the local task service and is intentionally not exposed in `describe`, observations or `usage`.
- **Switching Tasks**: Switch tasks from the terminal with `python ./task_env/tooling/ev_client.py start --task <TaskID>`, in the browser console (`console.py`), or programmatically via `env.stop()` followed by `env.start(task_id="<TaskID>", ...)`.

---

## 3. Episode Outcomes & Scoring

Each finished episode is reported with one `rollout_result`; the native outcome and reason are kept alongside it.

| `rollout_result` | When | Scoring |
| --- | --- | --- |
| `success` | Goal reached within the simulated time budget | 1 |
| `failure` | Simulated time budget used up (`simulation_deadline`), a frozen failure rule triggered, the 12-hour host episode time limit expired (`wall_timeout`), or `give_up` | 0, counted in the success-rate denominator, not re-run |
| `interrupted` | System fault (renderer/GPU/process crash, lost connection) | Fix the fault and re-run the latest episode; when reporting a fixed snapshot with unresolved interruptions, report their count and use all tasks as the denominator |

Request counts never produce `interrupted` or `failure`.

---

## 4. Recording Per-Step Frames & Rendered Rollout Videos (`rollout.mp4`)

`examples/minimal_example.py` saves every rendered RGB observation (`frames/frame_0000.png`, `frames/frame_0001.png`, …) and encodes an H.264 (`yuv420p`) **`rollout.mp4`** video automatically whenever `ffmpeg` is installed:

```bash
# Record 20 policy steps from the default camera at 5 fps -> ./gpu_eval_out/rollout.mp4
python examples/minimal_example.py --steps 20 --fps 5 --out ./gpu_eval_out

# Record a specific public camera ID (e.g., camera_0) at 15 fps
python examples/minimal_example.py --steps 20 --camera camera_0 --fps 15 --out ./gpu_eval_cam0

# Save PNG frames only without encoding MP4
python examples/minimal_example.py --steps 20 --no-video --out ./gpu_eval_frames
```

When writing your own custom policy loop, you can reuse `encode_mp4_from_frames` directly from [`examples/minimal_example.py`](../examples/minimal_example.py) or invoke `ffmpeg` after saving sequential `frame_%04d.png` images:

```python
from pathlib import Path
from embodiverse_client import LocalClient
from examples.minimal_example import encode_mp4_from_frames

out_dir = Path("./custom_rollout")
frames_dir = out_dir / "frames"
frames_dir.mkdir(parents=True, exist_ok=True)

env = LocalClient.from_connection()
spec = env.describe()
obs = env.observe()

step_idx = 0
(frames_dir / f"frame_{step_idx:04d}.png").write_bytes(env.image())

while not obs.get("terminated", False) and step_idx < 30:
    action = {"targets": {}}  # Fill in channel targets from your model/policy
    obs = env.act(action, steps=10, reasoning="Advance toward goal")
    step_idx += 1
    (frames_dir / f"frame_{step_idx:04d}.png").write_bytes(env.image())

encode_mp4_from_frames(frames_dir, out_dir / "rollout.mp4", fps=15)
```

---

## 5. Reference Policy Templates & SDK Unit Tests

Reference implementations are provided in [`examples/`](../examples/):
- [`examples/minimal_example.py`](../examples/minimal_example.py): End-to-end closed-loop runner with `--mock` CPU verification, live GPU execution, and `rollout.mp4` encoding.
- [`examples/random_policy.py`](../examples/random_policy.py): Seeded `BoundedRandomPolicy` respecting both continuous bounds and discrete `allowed_values` channels.
- [`examples/policy.py`](../examples/policy.py): Minimal stateful Python policy template implementing `reset(description)` and `act(observation)`.

To run the SDK unit and protocol verification suite (`pytest`):

```bash
python -m pip install pytest
python -m pytest -q tests
```

**[← Step 3: Launch Tasks & Record Video](running-tasks.md)** · [Headless Servers & Browser Console](local.md) · [Tasks, Leaderboard & Evaluation](tasks.md) · [Back to README](../README.md)
