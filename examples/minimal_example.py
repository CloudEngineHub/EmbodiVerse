#!/usr/bin/env python3
"""Minimal closed-loop example for EmbodiVerse local task packages.

Usage:
  # 1) Instant 5-second protocol & video-recording check right after `pip install .` (no GPU required):
  python examples/minimal_example.py --mock

  # 2) Run against a started GPU task and save camera frames + rollout.mp4 (auto-loads ~/.embodiverse/connection.json):
  python examples/minimal_example.py --steps 15 --out ./gpu_eval_out
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from embodiverse_client import APIError, LocalClient, TransportError
from examples.random_policy import BoundedRandomPolicy


def _tiny_png_bytes(step: int) -> bytes:
    """Generate a valid minimal 16x16 RGB PNG frame for `--mock` protocol checks."""
    w, h = 16, 16
    raw_rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            row.extend(((x * 15 + step * 25) & 255, (y * 15) & 255, 160))
        raw_rows.append(bytes(row))
    ihdr = w.to_bytes(4, "big") + h.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    idat = zlib.compress(b"".join(raw_rows))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return len(data).to_bytes(4, "big") + tag + data + crc.to_bytes(4, "big")

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


@contextmanager
def _mock_local_task_server():
    """Loopback server for the calls used by the example."""
    token = "ev-mock-local-" + secrets.token_hex(20)
    channels = [
        {
            "name": f"control_{i}",
            "type": "position",
            "unit": "rad",
            "lower": -2.8,
            "upper": 2.8,
        }
        for i in range(7)
    ] + [
        {
            "name": "control_7",
            "type": "position",
            "unit": "m",
            "lower": 0.0,
            "upper": 0.04,
        }
    ]
    state = {
        "step": 0,
        "sim_time": 0.0,
        "refs": [0.0, -0.6, 0.0, -2.1, 0.0, 1.5, 0.78, 0.04],
    }
    requests = Counter()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def _reply(self, payload, *, binary: bool = False):
            if not binary:
                payload["usage"] = {
                    "control_steps_used": state["step"],
                    "max_control_steps": None,
                    "control_steps_remaining": None,
                    "sim_time": round(state["sim_time"], 4),
                    "requests_total": sum(requests.values()),
                    "request_counts": dict(requests),
                    "request_limit_enforced": False,
                    "finished": False,
                }
            raw = payload if binary else json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header(
                "Content-Type", "image/png" if binary else "application/json"
            )
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/usage":
                return self._reply({"ok": True})
            if self.path == "/status":
                return self._reply(
                    {"ok": True, "phase": "ready", "task_id": "E001-T201"}
                )
            if self.path == "/describe":
                requests["describe"] += 1
                return self._reply(
                    {
                        "ok": True,
                        "task": {
                            "id": "E001-T201",
                            "instruction": "Position the parcel under the overhead scanner until its barcode label is read.",
                            "control_dt": 0.005,
                            "max_steps_per_action": 200,
                            "cameras": ["camera_0", "camera_1"],
                            "action": {
                                "field": "targets",
                                "format": "channel_map",
                                "channels": channels,
                            },
                        },
                    }
                )
            if self.path == "/observe":
                requests["observe"] += 1
                return self._reply(
                    {
                        "ok": True,
                        "control_step": state["step"],
                        "sim_time": round(state["sim_time"], 4),
                        "terminated": False,
                        "control_state": {
                            "valid": True,
                            "channel_ids": [c["name"] for c in channels],
                            "reference_targets": list(state["refs"]),
                        },
                    }
                )
            if self.path == "/image" or self.path.startswith("/image?camera="):
                requests["image"] += 1
                return self._reply(_tiny_png_bytes(state["step"]), binary=True)
            self.send_error(404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length)) if length else {}
            if self.path == "/act":
                requests["act"] += 1
                steps = int(body.get("steps", 1))
                targets = (body.get("action") or {}).get("targets") or {}
                for idx, ch in enumerate(channels):
                    if ch["name"] in targets:
                        state["refs"][idx] = float(targets[ch["name"]])
                state["step"] += steps
                state["sim_time"] += steps * 0.005
                return self._reply(
                    {
                        "ok": True,
                        "control_step": state["step"],
                        "sim_time": round(state["sim_time"], 4),
                        "terminated": False,
                        "control_state": {
                            "valid": True,
                            "channel_ids": [c["name"] for c in channels],
                            "reference_targets": list(state["refs"]),
                        },
                    }
                )
            self.send_error(404)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {"endpoint": f"http://127.0.0.1:{server.server_port}", "token": token}
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def encode_mp4_from_frames(frames_dir: Path, video_path: Path, *, fps: int = 5) -> bool:
    """Encode sequential `frame_0000.png` images into an H.264 `rollout.mp4` video if `ffmpeg` is available."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(frames_dir / "frame_%04d.png"),
            "-vf",
            "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(video_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return video_path.is_file()


def run_minimal_loop(
    config: dict,
    *,
    num_actions: int,
    out_dir: Path,
    camera: str | None = None,
    fps: int = 5,
    save_video: bool = True,
) -> dict:
    env = LocalClient(config["endpoint"], config["token"], timeout=600)
    status = env.status()
    if status.get("phase") != "ready":
        raise SystemExit(
            "Local task is not ready yet. Start the task first and wait for `ready`."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale_png in frames_dir.glob("frame_*.png"):
        stale_png.unlink()

    spec = env.describe()
    obs = env.observe()
    task_meta = spec["task"]
    task_id = task_meta.get("id") or status.get("task_id") or "local-task"
    channels = task_meta["action"]["channels"]
    print(f"[1/4] Connected to local task ({config['endpoint']})")
    print(
        f"[2/4] Task spec loaded: {task_id} | {len(channels)} control channels | control_dt={task_meta.get('control_dt')}s"
    )

    (out_dir / "description.json").write_text(
        json.dumps(spec, indent=2) + "\n", encoding="utf-8"
    )
    first_png = env.image(camera=camera)
    (out_dir / "step_000.png").write_bytes(first_png)
    (frames_dir / "frame_0000.png").write_bytes(first_png)

    policy = BoundedRandomPolicy(seed=0, fraction=0.002, steps=10)
    policy.reset(spec)

    print(f"[3/4] Running {num_actions} closed-loop policy steps...")
    executed = 0
    latest_png = first_png
    for i in range(1, num_actions + 1):
        if obs.get("terminated"):
            break
        decision = policy.act(obs)
        try:
            obs = env.act(
                decision["action"],
                steps=decision["steps"],
                reasoning=decision["reasoning"],
            )
        except APIError as exc:
            if exc.code not in (
                "INVALID_ACTION",
                "ACTION_LIMIT_EXCEEDED",
                "ACTION_INTERLOCKED",
            ):
                raise
            obs = env.observe()
            cs = obs.get("control_state") or {}
            if not cs.get("valid"):
                raise
            hold = dict(zip(cs["channel_ids"], cs["reference_targets"], strict=True))
            obs = env.act(
                {"targets": hold},
                steps=decision["steps"],
                reasoning="Hold current valid reference targets",
            )
        latest_png = env.image(camera=camera)
        (frames_dir / f"frame_{i:04d}.png").write_bytes(latest_png)
        executed = i
        print(
            f"      action {i}/{num_actions} -> control_step={obs.get('control_step')} | "
            f"sim_time={obs.get('sim_time')}s | terminated={obs.get('terminated', False)}"
        )

    final_img = out_dir / f"step_{executed:03d}.png"
    final_img.write_bytes(latest_png)

    # Binary frame reads can follow the final JSON observation.
    usage = obs.get("usage")
    if isinstance(usage, dict) or isinstance(status.get("usage"), dict):
        try:
            usage = env.usage().get("usage", usage)
        except (APIError, TransportError) as exc:
            print(f"Could not read final usage: {exc}", file=sys.stderr)

    artifacts = ["description.json", "step_000.png", final_img.name, "frames/"]
    video_path = out_dir / "rollout.mp4"
    encoded_video = False
    if save_video:
        encoded_video = encode_mp4_from_frames(frames_dir, video_path, fps=fps)
        if encoded_video:
            artifacts.append("rollout.mp4")

    summary = {
        "actions_sent": executed,
        "frames_saved": executed + 1,
        "video": video_path.name if encoded_video else None,
        "final_control_step": obs.get("control_step"),
        "final_sim_time": obs.get("sim_time"),
        "terminated": bool(obs.get("terminated", False)),
        "artifacts": artifacts,
    }
    if isinstance(usage, dict):
        summary["usage"] = usage
    (out_dir / "rollout_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    if encoded_video:
        print(
            f"[4/4] Done! Saved rendered video ({video_path}), {executed + 1} frames ({frames_dir}), and summary to {out_dir}"
        )
    else:
        print(
            f"[4/4] Done! Saved {executed + 1} camera frames ({frames_dir}) and summary to {out_dir}"
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--connection",
        type=Path,
        default=None,
        help="Optional path to connection.json (defaults to ~/.embodiverse/connection.json)",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run against a built-in mock task service (no GPU required)",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=5,
        help="Number of policy actions to step (default: 5)",
    )
    parser.add_argument(
        "--camera",
        type=str,
        default=None,
        help="Optional public camera ID to render (defaults to primary task camera)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=5,
        help="Frame rate for encoded rollout.mp4 video (default: 5)",
    )
    parser.add_argument(
        "--no-video",
        action="store_true",
        help="Skip encoding rollout.mp4 and save PNG frames only",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("./minimal_out"),
        help="Output directory for rollout.mp4, frames/, and JSON logs (default: ./minimal_out)",
    )
    args = parser.parse_args()

    if args.mock and args.connection is not None:
        parser.error("Use either --mock or --connection, not both")
    if args.steps < 1 or args.steps > 1000:
        parser.error("--steps must be between 1 and 1000")
    if args.fps < 1 or args.fps > 120:
        parser.error("--fps must be between 1 and 120")

    if args.mock:
        with _mock_local_task_server() as mock_cfg:
            run_minimal_loop(
                mock_cfg,
                num_actions=args.steps,
                out_dir=args.out,
                camera=args.camera,
                fps=args.fps,
                save_video=not args.no_video,
            )
    else:
        conn_path = args.connection or LocalClient.default_connection_path()
        if not conn_path.is_file():
            raise SystemExit(
                f"Connection file not found at {conn_path}.\n"
                "For a 5-second CPU check without a GPU, run: python examples/minimal_example.py --mock\n"
                "For a GPU task, install & start a task package first (see README.md)."
            )
        cfg = json.loads(conn_path.read_text(encoding="utf-8"))
        run_minimal_loop(
            cfg,
            num_actions=args.steps,
            out_dir=args.out,
            camera=args.camera,
            fps=args.fps,
            save_video=not args.no_video,
        )


if __name__ == "__main__":
    main()
