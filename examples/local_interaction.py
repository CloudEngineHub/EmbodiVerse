"""One explicit hold action after the user has started a licensed local task."""

import argparse
import json
import math
from pathlib import Path

from embodiverse_client import LocalClient


def hold_action(description, observation):
    action = description["task"]["action"]
    if action.get("field") == "targets" and action.get("format") == "channel_map":
        state = observation.get("control_state", description.get("control_state", {}))
        if state.get("valid") is not True:
            raise ValueError("Public command references are unavailable")
        # Empty targets explicitly retains existing references under current contract.
        return {"targets": {}}
    if action.get("field") == "joint_position_targets":
        sensors = observation["observation"]["sensors"]
        values = []
        for channel in action["channels"]:
            sensor = sensors[channel["name"] + ".position"]
            value = sensor["value"]
            if sensor.get("valid") is not True or not math.isfinite(value):
                raise ValueError("Invalid joint measurement")
            if not channel["lower"] <= value <= channel["upper"]:
                raise ValueError("Measured position is outside action limits")
            values.append(value)
        return {"joint_position_targets": values}
    raise ValueError("Unsupported action contract; inspect describe before acting")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--connection",
        type=Path,
        default=None,
        help="Defaults to ~/.embodiverse/connection.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("./local_check_out"),
        help="Output directory for before/after camera frames and JSON receipts",
    )
    args = parser.parse_args()
    env = LocalClient.from_connection(args.connection, timeout=180)
    if env.status().get("phase") != "ready":
        raise SystemExit(
            "Start a task first (`ev_client.py start --task <TaskID>`) and wait for READY"
        )
    args.out.mkdir(parents=True, exist_ok=True)
    description, before = env.describe(), env.observe()
    (args.out / "before.png").write_bytes(env.image())
    action = hold_action(description, before)
    after = env.act(
        action,
        steps=1,
        reasoning="Connectivity check: retain current joint references for one step",
    )
    for name, value in [
        ("description", description),
        ("before", before),
        ("action", action),
        ("after", after),
    ]:
        (args.out / (name + ".json")).write_text(json.dumps(value, indent=2) + "\n")
    (args.out / "after.png").write_bytes(env.image())
    print(
        "One hold action sent. Task remains running; stop it through the console when done."
    )


if __name__ == "__main__":
    main()
