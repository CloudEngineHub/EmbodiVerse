"""Exercise an available session endpoint with a seeded random policy.

Use --endpoint to select the service. The default is a local protocol server.
For a downloaded task, run minimal_example.py against the local task service.
"""

from __future__ import annotations

import argparse
import random

from embodiverse_client import start_client_eval


def random_action_policy(spec: dict, obs: dict, rng: random.Random) -> list[float]:
    """Random action baseline policy — replace with your local VLA / RL model inference."""
    # 1. Inspect proprioceptive state & 1-RTT binary camera JPEG bytes:
    _joints = obs["state"]["joint_positions"]
    _overview_jpeg: bytes = obs.get("media_blobs", {}).get("overview", b"")
    _taskview_jpeg: bytes = obs.get("media_blobs", {}).get("taskview", b"")
    # 2. Sample a bounded random action within the task's declared action space:
    low = spec["action_space"]["low"]
    high = spec["action_space"]["high"]
    return [round(rng.uniform(lo, hi), 4) for lo, hi in zip(low, high)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:8879")
    parser.add_argument("--task-id", default="E001-T201")
    parser.add_argument("--policy-name", default="random-action-baseline")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    with start_client_eval(
        args.endpoint,
        task_id=args.task_id,
        policy_name=args.policy_name,
    ) as env:
        print(f"[1/4] Session allocated (Submission ID: {env.session_id})")
        if env.status_url:
            print(f"      Watch this run in the portal: {env.status_url}")
        print("[2/4] Waiting for simulator warmup...")
        spec, obs = env.wait_until_ready(
            on_progress=lambda p: print(f"      -> state: {p.get('session_state')}")
        )
        print(
            f"[3/4] Simulator READY! Action DoF={spec['action_space']['dof']}, "
            f"Cameras={spec['cameras']}, 30s idle lease active (5s auto-heartbeat running)."
        )

        while not obs.get("terminated", False):
            action = random_action_policy(spec, obs, rng)
            # Step 20 physics ticks; set render_obs=True only when your model needs a new camera frame
            obs = env.act(
                action,
                steps=20,
                reasoning=f"Random action baseline (seed={args.seed})",
                render_obs=True,
            )
            print(
                f"      step={obs['control_step']:3d} | sim_time={obs['sim_time']:.2f}s | "
                f"action[:3]={action[:3]} | cameras={list(obs.get('media_blobs', {}).keys())}"
            )

        summary = env.result()["data"]
        print(
            f"[4/4] Completed! Result={summary['rollout_result']} | "
            f"Score={summary['success_score']} | Reason={summary['reason']}"
        )
        replay = summary.get("replay") or {}
        if replay.get("state") == "ready":
            video_path = env.download_video(f"{args.task_id}_replay.mp4")
            print(f"      Trajectory replay MP4 saved to: {video_path}")
        else:
            print(f"      Replay video: {replay.get('note') or replay.get('state')}")


if __name__ == "__main__":
    main()
