"""Small random command offsets for interface checks, not a solving baseline."""

import math
import random


class BoundedRandomPolicy:
    def __init__(self, seed=0, fraction=0.001, steps=20):
        if not 0 < fraction <= 0.01 or not 1 <= steps <= 400:
            raise ValueError("Use small bounded offsets and a valid step count")
        self.seed, self.fraction, self.steps = seed, fraction, steps

    def reset(self, description):
        action = description["task"]["action"]
        self.field = action.get("field")
        self.format = action.get("format")
        channel_map = self.field == "targets" and self.format == "channel_map"
        if not channel_map and self.field != "joint_position_targets":
            raise ValueError(f"Unsupported action schema: {action}")
        self.channels = action["channels"]
        self.rng = random.Random(self.seed)
        self.dt = float(description["task"].get("control_dt") or 0.01)
        maximum = description["task"].get("max_steps_per_action", 400)
        self.action_steps = min(self.steps, maximum)

    def _bounded_offset(self, channel, lower: float, upper: float) -> float:
        span = min(max(0.0, upper - lower), 2.0 * math.pi)
        max_delta = self.fraction * span
        kind = str(channel.get("kind") or channel.get("type") or "").lower()
        chunk_dt = max(1e-6, self.action_steps * self.dt)
        v_lim = channel.get("velocity_limit")
        a_lim = channel.get("acceleration_limit")
        if kind == "velocity":
            if isinstance(a_lim, (int, float)) and math.isfinite(a_lim) and a_lim > 0:
                max_delta = min(max_delta, 0.4 * (chunk_dt / 1.875) * float(a_lim))
        else:
            if isinstance(v_lim, (int, float)) and math.isfinite(v_lim) and v_lim > 0:
                max_delta = min(max_delta, 0.4 * (chunk_dt / 1.875) * float(v_lim))
        return self.rng.uniform(-1, 1) * max_delta

    def act(self, observation):
        if self.field == "joint_position_targets":
            sensors = (observation.get("observation") or {}).get("sensors") or {}
            values = []
            for channel in self.channels:
                lower, upper = float(channel["lower"]), float(channel["upper"])
                sensor = sensors.get(channel["name"] + ".position", {})
                ref = float(sensor.get("value", 0.5 * (lower + upper)))
                ref = min(upper, max(lower, ref))
                offset = self._bounded_offset(channel, lower, upper)
                values.append(min(upper, max(lower, ref + offset)))
            return {
                "action": {"joint_position_targets": values},
                "steps": self.action_steps,
                "reasoning": "Release interface check: small seeded random joint offsets",
            }

        state = observation["control_state"]
        if state.get("valid") is not True:
            raise ValueError("Public command references are unavailable")
        references = dict(
            zip(state["channel_ids"], state["reference_targets"], strict=True)
        )
        targets = {}
        for channel in self.channels:
            name = channel["name"]
            lower, upper = float(channel["lower"]), float(channel["upper"])
            reference = float(references[name])
            if (
                not all(math.isfinite(x) for x in (lower, upper, reference))
                or lower > upper
            ):
                raise ValueError("Finite valid bounds and references are required")
            clamped_ref = min(upper, max(lower, reference))
            kind = str(channel.get("kind") or channel.get("type") or "").lower()
            if (
                channel.get("allowed_values") is not None
                or channel.get("values") is not None
                or any(tag in kind for tag in ("binary", "discrete", "switch", "bool"))
            ):
                targets[name] = clamped_ref
            else:
                offset = self._bounded_offset(channel, lower, upper)
                val = min(upper, max(lower, clamped_ref + offset))
                v_lim = channel.get("velocity_limit")
                if (
                    kind == "velocity"
                    and isinstance(v_lim, (int, float))
                    and math.isfinite(v_lim)
                    and v_lim > 0
                ):
                    bound = (
                        0.98 * float(v_lim)
                        if abs(clamped_ref) <= 0.98 * float(v_lim)
                        else float(v_lim)
                    )
                    val = min(bound, max(-bound, val))
                targets[name] = val
        if "jaw_right_hinge" in targets and "jaw_left_hinge" in targets:
            targets["jaw_left_hinge"] = -targets["jaw_right_hinge"]
        return {
            "action": {"targets": targets},
            "steps": self.action_steps,
            "reasoning": "Release interface check: small seeded random command offsets",
        }


def create():
    return BoundedRandomPolicy()
