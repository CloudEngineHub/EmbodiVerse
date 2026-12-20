"""Run the session client against the CPU protocol adapter."""

from types import SimpleNamespace

import pytest

from embodiverse_client import (
    HarborLocalRuntime,
    UnifiedSessionRuntimeServer,
    run_session,
)
from examples.policy import HoldPolicy


@pytest.mark.parametrize("options, expected", [({}, 1001), ({"max_iterations": 3}, 3)])
def test_run_session_only_limits_iterations_on_request(
    tmp_path, monkeypatch, options, expected
):
    # A relative socket name also works with long temporary paths in CI.
    monkeypatch.chdir(tmp_path)
    runtime = HarborLocalRuntime(
        "test-task",
        SimpleNamespace(activate=lambda: None),
        unix_socket_path="test.sock",
        max_steps=1001,
    )
    runtime.start()
    try:
        result = run_session(runtime.connect_session(), HoldPolicy(), **options)
        assert result["control_step"] == result["act_calls"] == expected
        assert result["finished"] is (expected == 1001)
        if result["finished"]:
            assert result["data"]["reason"] == "simulation_deadline"
            assert result["data"]["rollout_result"] == "failure"
    finally:
        runtime.close()
    assert not runtime.unix_socket_path.exists()


def test_final_batch_and_repeated_requests_preserve_the_verdict():
    session = UnifiedSessionRuntimeServer("session", "task", max_steps=5)
    session.dispatch("act", {"steps": 3})
    batch = {"request_id": "last", "steps": 4, "expected_step": 3}
    terminal, _ = session.dispatch("act", batch)
    assert terminal["data"]["executed_steps"] == 2
    assert terminal["control_step"] == 5
    assert terminal["act_calls"] == 2
    snapshot = session.dispatch("result")[0]["data"]
    assert session.dispatch("act", batch)[0] == terminal
    for op in ("act", "give_up"):
        assert session.dispatch(op)[0]["error"]["code"] == "EPISODE_FINISHED"
    session.dispatch("observe")
    assert session.dispatch("result")[0]["data"] == snapshot
    assert len(session.trajectory_frames) == 3


@pytest.mark.parametrize("steps", [0, -1, True, "1"])
def test_invalid_steps_never_advance_physics(steps):
    session = UnifiedSessionRuntimeServer("session", "task")
    reply, _ = session.dispatch("act", {"steps": steps})
    assert reply["error"]["code"] == "INVALID_STEPS"
    assert reply["act_calls"] == reply["control_step"] == 0
