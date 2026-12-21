import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path

import pytest

from embodiverse_client import (
    EvaluationClient,
    LocalClient,
    RemoteEpisode,
    TransportError,
)
from embodiverse_client.client import Transport


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://user:pass@example.org",
        "file:///tmp/test",
        "https://example.org/?token=x",
    ],
)
def test_rejects_unsafe_endpoints(url):
    with pytest.raises(ValueError):
        Transport(url, "t" * 40)


def test_no_simulator_dependencies():
    import sys

    assert (
        "isaacsim" not in sys.modules and "embodiverse.experiments" not in sys.modules
    )


def test_model_credentials_use_separate_private_request():
    client = EvaluationClient("http://127.0.0.1:1", "t" * 40)
    calls = []
    client.transport.request = lambda path, body=None: (
        calls.append((path, body)) or {"ok": True}
    )
    client.configure_model(
        "submission",
        base_url="https://model.example/v1",
        model="model-v1",
        api_key="private-test-key",
    )
    assert calls == [
        (
            "/v1/submissions/submission/model",
            {
                "base_url": "https://model.example/v1",
                "model": "model-v1",
                "api_key": "private-test-key",
            },
        )
    ]
    with pytest.raises(ValueError, match="official Harbor agent"):
        client.episode({"evaluation_track": "model_api", "active_episode": {"id": "e"}})


def test_action_failure_does_not_automatically_retry():
    env = RemoteEpisode("http://127.0.0.1:1", "t" * 40, "episode")
    env.control_step = 0
    calls = []

    def fail(*args, **kwargs):
        calls.append(1)
        raise TransportError("lost")

    env.transport.request = fail
    with pytest.raises(TransportError):
        env.act({"targets": {}})
    assert len(calls) == 1 and env.pending
    with pytest.raises(RuntimeError):
        env.act({"targets": {}})
    assert len(calls) == 1


def test_nonfinite_action_not_sent():
    env = RemoteEpisode("http://127.0.0.1:1", "t" * 40, "episode")
    env.control_step = 0
    with pytest.raises(ValueError):
        env.act({"x": float("nan")})
    assert env.pending is None


def test_credentials_never_follow_redirects():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            seen.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/stolen")
            self.end_headers()

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = EvaluationClient(
                f"http://127.0.0.1:{server.server_port}", "t" * 40
            )
            with pytest.raises(TransportError, match="Redirect"):
                client.leaderboard()
            assert seen == ["/v1/leaderboard"]
        finally:
            server.shutdown()
            thread.join()


def test_local_client_from_connection_and_multi_task_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    conn_dir = tmp_path / ".embodiverse"
    conn_dir.mkdir()
    conn_file = conn_dir / "connection.json"
    conn_file.write_text(
        json.dumps({"endpoint": "http://127.0.0.1:9999", "token": "k" * 40}),
        encoding="utf-8",
    )

    assert LocalClient.default_connection_path() == conn_file
    env = LocalClient.from_connection()
    calls = []

    def fake_request(path, body=None, *, binary=False, timeout=None):
        calls.append((path, body, binary))
        return b"\x89PNG" if binary else {"ok": True}

    env.transport.request = fake_request
    env.tasks()
    env.start(
        task_id="E001-T201",
        terms_sha256="a" * 64,
        accept_data_license=True,
        accept_nvidia_eula=True,
    )
    env.image()
    env.image(camera="camera_1")
    env.model_files()
    env.read_model("/model/robot.urdf")
    env.usage()
    env.status()

    assert calls[0] == ("/tasks", None, False)
    assert calls[1][0] == "/start" and calls[1][1]["task_id"] == "E001-T201"
    assert calls[2:] == [
        ("/image", None, True),
        ("/image?camera=camera_1", None, True),
        ("/model/files", None, False),
        ("/model?path=%2Fmodel%2Frobot.urdf", None, True),
        ("/usage", None, False),
        ("/status", None, False),
    ]


def test_usage_queries_leave_the_current_snapshot_unchanged():
    from examples.mock_task import mock_task_server

    with mock_task_server() as config:
        env = LocalClient(**config)
        env.image()
        env.image(camera="camera_1")
        snapshot = env.usage()["usage"]
        assert snapshot["request_counts"] == {"image": 2}
        assert snapshot["control_steps_used"] == 0
        assert snapshot["reset_control_steps"] == snapshot["action_control_steps"] == 0
        assert env.status()["usage"] == env.usage()["usage"] == snapshot


@pytest.mark.parametrize(
    ("path", "binary", "status", "limit_mib"),
    [
        ("/model?path=mesh", True, 200, 256),
        ("/v1/episodes/e/model?path=mesh", True, 200, 256),
        ("/model/files", False, 200, 32),
        ("/model?path=mesh", True, 403, 32),
        ("/image", True, 200, 32),
    ],
)
def test_response_limit_is_specific_to_model_files(
    path, binary, status, limit_mib, monkeypatch
):
    client = LocalClient("http://127.0.0.1:1", "t" * 40)
    sizes = []

    class Response(BytesIO):
        def read(self, size):
            sizes.append(size)
            return super().read(size)

    def open_response(request, timeout):
        assert timeout == 1560
        response = Response(b'{"ok": true}')
        response.status = status
        response.headers = {}
        return response

    monkeypatch.setattr(client.transport.http, "open", open_response)
    if status == 200:
        client.transport.request(path, binary=binary)
    else:
        from embodiverse_client import APIError

        with pytest.raises(APIError):
            client.transport.request(path, binary=binary)
    assert sizes == [limit_mib * 2**20 + 1]


def test_truncated_model_response_is_rejected(monkeypatch):
    client = LocalClient("http://127.0.0.1:1", "t" * 40, timeout=7)

    def truncated(request, timeout):
        assert timeout == 7
        response = BytesIO(b"partial")
        response.status = 200
        response.headers = {"Content-Length": "200"}
        return response

    monkeypatch.setattr(client.transport.http, "open", truncated)
    with pytest.raises(TransportError, match="Incomplete resource"):
        client.read_model("/model/arm.stl")


def test_minimal_example_default_connection_and_mock(tmp_path):
    import shutil

    repo_root = Path(__file__).resolve().parents[1]
    out_dir = tmp_path / "mock_out"
    res = subprocess.run(
        [
            sys.executable,
            str(repo_root / "examples/minimal_example.py"),
            "--mock",
            "--steps",
            "2",
            "--camera",
            "camera_1",
            "--out",
            str(out_dir),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "E001-T201" in res.stdout
    summary = json.loads((out_dir / "rollout_summary.json").read_text(encoding="utf-8"))
    assert summary["actions_sent"] == 2
    assert summary["frames_saved"] == 3
    usage = summary["usage"]
    assert usage["control_steps_used"] == summary["final_control_step"] == 20
    assert usage["requests_total"] == 7
    assert usage["request_limit_enforced"] is False
    assert usage["request_counts"] == {
        "describe": 1,
        "observe": 1,
        "image": 3,
        "act": 2,
    }
    assert (out_dir / "step_000.png").is_file()
    assert (out_dir / "step_002.png").is_file()
    assert [p.name for p in sorted((out_dir / "frames").glob("frame_*.png"))] == [
        "frame_0000.png",
        "frame_0001.png",
        "frame_0002.png",
    ]
    if shutil.which("ffmpeg"):
        assert summary["video"] == "rollout.mp4"
        assert (out_dir / "rollout.mp4").stat().st_size > 0


def test_bounded_random_policy_preserves_discrete_binary_channels():
    from examples.random_policy import BoundedRandomPolicy

    policy = BoundedRandomPolicy(seed=0, fraction=0.002, steps=5)
    policy.reset(
        {
            "task": {
                "max_steps_per_action": 100,
                "action": {
                    "field": "targets",
                    "format": "channel_map",
                    "channels": [
                        {
                            "name": "control_0",
                            "kind": "position",
                            "lower": -2.0,
                            "upper": 2.0,
                        },
                        {
                            "name": "control_1",
                            "kind": "binary_arc_command",
                            "lower": 0.0,
                            "upper": 1.0,
                            "allowed_values": [0, 1],
                        },
                    ],
                },
            }
        }
    )
    decision = policy.act(
        {
            "control_state": {
                "valid": True,
                "channel_ids": ["control_0", "control_1"],
                "reference_targets": [0.5, 0.0],
            }
        }
    )
    targets = decision["action"]["targets"]
    assert targets["control_0"] != 0.5
    assert targets["control_1"] == 0.0


def test_bounded_random_policy_respects_multi_turn_and_velocity_limits():
    from examples.random_policy import BoundedRandomPolicy

    policy = BoundedRandomPolicy(seed=0, fraction=0.002, steps=10)
    policy.reset(
        {
            "task": {
                "control_dt": 0.01,
                "max_steps_per_action": 100,
                "action": {
                    "field": "targets",
                    "format": "channel_map",
                    "channels": [
                        {
                            "name": "rear_steering",
                            "kind": "position",
                            "lower": -1000000.0,
                            "upper": 1000000.0,
                            "velocity_limit": 10000.0,
                        },
                        {
                            "name": "slow_arm_joint",
                            "kind": "position",
                            "lower": -2.967,
                            "upper": 2.967,
                            "velocity_limit": 0.15,
                        },
                        {
                            "name": "drive_wheel",
                            "kind": "velocity",
                            "lower": -16.2,
                            "upper": 16.2,
                            "velocity_limit": 10.0,
                            "acceleration_limit": 2.0,
                        },
                    ],
                },
            }
        }
    )
    decision = policy.act(
        {
            "control_state": {
                "valid": True,
                "channel_ids": ["rear_steering", "slow_arm_joint", "drive_wheel"],
                "reference_targets": [0.0, 0.0, 0.0],
            }
        }
    )
    targets = decision["action"]["targets"]
    chunk_dt = decision["steps"] * 0.01
    assert 1.875 * abs(targets["rear_steering"]) / chunk_dt < 10000.0
    assert abs(targets["rear_steering"]) < 0.05
    assert 1.875 * abs(targets["slow_arm_joint"]) / chunk_dt <= 0.15
    assert abs(targets["drive_wheel"]) <= 10.0
    assert 1.875 * abs(targets["drive_wheel"]) / chunk_dt <= 2.0
