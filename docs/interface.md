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

# 5. Hold current references for one tick and give a short action explanation
obs = env.act(
    {"targets": {}},
    steps=1,
    reasoning="Keep the current command references while checking the initial state.",
)

# 6. Check remaining control steps and counts by operation
usage = env.usage()["usage"]
print(usage["control_steps_remaining"], usage["request_counts"])

# 7. Optionally end the episode early with an explicit reason
# env.give_up(reason="Target out of workspace")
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
- **Control-step budget** — After reset, only `act()` advances physics. Some tasks include initial settling in the simulation horizon. The released L1 service requires a short action explanation in `reasoning`. If the episode ends partway through a batch, only executed steps count.
- **Motion interlocks** — When `APIError.code == "ACTION_INTERLOCKED"`, check `exc.payload["executed_steps"]` and the current state before correcting the command. A multi-step batch can have a completed prefix. Never replay it blindly.
- **Host time limit** — The 12-hour clock (43,200 seconds) starts at episode reset. It includes subsequent startup, agent thinking, SDK calls and simulation. Expiry produces `budget_exhausted` with reason `wall_timeout`, scored as `failure`. The service keeps the timer private.
- **Switching Tasks**: Switch tasks from the terminal with `python ./task_env/tooling/ev_client.py start --task <TaskID>`, in the browser console (`console.py`), or programmatically via `env.stop()` followed by `env.start(task_id="<TaskID>", ...)`.

### Checking episode usage

The local service reports `control_steps_used`, `max_control_steps`, `control_steps_remaining`, `requests_total` and per-operation `request_counts` in `env.usage()["usage"]`. Request counts are diagnostic (`request_limit_enforced: false`). All calls take real time.

Core 1.0.2 also splits `control_steps_used` into `reset_control_steps` and `action_control_steps`. For example, E087-T305 settles for two seconds at 10 kHz. The first action starts at step 20,000 with zero action steps used. A command can be accepted without advancing physics. Use `executed_steps` for motion and `ok` for acceptance.

Check `core.core_version` in the downloaded `manifest.json`. The [December 17 build of core 1.0.0](https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse/tree/b5eae554120b29892f56a817c24087cbfd4716b5) counts some internal operations separately. The last two columns show requests recorded per call.

| Active episode call | Control steps used | Core 1.0.0 (Dec 17) | Core 1.0.1 and later |
| --- | ---: | --- | ---: |
| `act()` | Actual steps executed | 1 | 1 |
| `describe()`, `observe()`, `model_files()`, `give_up()` | 0 | 1 | 1 |
| `image()` | 0 | 1 media read plus 1 observation if no current frame is cached | 1 |
| `read_model()` | 0 | 1 file read plus 1 listing if the manifest is uncached | 1 |
| `usage()`, `status()` | 0 | 0 | 0 |

`image()` and `read_model()` return raw bytes. Read `env.usage()["usage"]` after the call to see its count. With core 1.0.0, save the snapshot while the worker is running. With core 1.0.1, the counters freeze at termination and the service keeps the final snapshot available through `usage()` and `status()` until the next task starts.

SDK 0.1.2 waits up to 1,560 seconds per local request by default. Override this with `LocalClient.from_connection(timeout=...)`. If an action response is lost, check the last confirmed state before sending another action. SDK 0.1.2 and core 1.0.2 support declared model files up to 256 MiB each. The SDK keeps a 32 MiB limit for other responses.

Accounting is implemented by the task service. When upgrading the core, extract the matching `embodiverse-core.tar.gz` and register the service again using the [runtime setup guide](runtime-setup.md).

In SDK 0.1.1, `run_session(session, policy)` runs until termination. Set `max_iterations` for a shorter local check. The example's `--steps` flag counts policy actions. A single action can execute multiple control steps.

---

## 3. Local Episode Outcomes & Scoring

Each finished episode is reported with one `rollout_result`; the native outcome and reason are kept alongside it.

| `rollout_result` | When | Scoring |
| --- | --- | --- |
| `success` | Goal reached within the simulated time budget | 1 |
| `failure` | Simulated time budget used up (`simulation_deadline`), a frozen failure rule triggered, the 12-hour host episode time limit expired (`wall_timeout`), or `give_up` | 0, counted in the success-rate denominator, not re-run |
| `interrupted` | System fault (renderer/GPU/process crash, lost connection) | Correct the fault and retry with the same task, system, seed and conditions |

For a fixed local snapshot, divide successes by all scheduled runs. Count a retried run once and report unresolved interruptions separately. Preserve the original reason of a legacy `request_limit` result and rerun that case under the current protocol before including it in a current comparison.

The official leaderboard's default view uses the [common completed tasks protocol](tasks.md#2-leaderboard--evaluation-protocol). Its denominator includes tasks with a definitive verdict across all compared systems.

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
    action = {"targets": {}}  # An empty map holds the current references
    obs = env.act(action, steps=1, reasoning="Hold the current command references")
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
