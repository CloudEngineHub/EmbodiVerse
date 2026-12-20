"""Run a local policy against operator-scheduled episodes or unified Socket/Harbor sessions."""

import time


def run(evaluations, submission_id, policy, *, poll_seconds=2, wait_seconds=3600):
    deadline = time.monotonic() + wait_seconds
    completed = set()
    while time.monotonic() < deadline:
        state = evaluations.status(submission_id)
        if state["status"] in {"completed", "published", "interrupted", "rejected"}:
            return state
        active = state.get("active_episode")
        if not active or active["id"] in completed:
            time.sleep(poll_seconds)
            continue
        env = evaluations.episode(state)
        if env.start()["finished"]:
            completed.add(active["id"])
            continue
        bind = getattr(policy, "bind_environment", None)
        if callable(bind):
            bind(env)
        policy.reset(env.describe())
        while not env.status()["finished"]:
            observation = env.observe()
            if observation.get("terminated") or env.status()["finished"]:
                break
            command = policy.act(observation)
            if not isinstance(command, dict) or "action" not in command:
                raise ValueError("policy.act must return an action argument object")
            reply = env.act(**command)
            if reply.get("terminated"):
                break
        completed.add(active["id"])
    raise TimeoutError(
        "Stopped waiting; this does not cancel or reset an official episode"
    )


def run_session(
    session,
    policy,
    *,
    warmup_timeout: float = 1800.0,
    max_iterations: int | None = None,
    on_progress=None,
) -> dict:
    """Run until the session ends or an explicit local iteration limit is reached.

    A caller that sets max_iterations may receive an in-progress result.
    """
    with session as env:
        description, observation = env.wait_until_ready(
            timeout=warmup_timeout, on_progress=on_progress
        )
        bind = getattr(policy, "bind_environment", None)
        if callable(bind):
            bind(env)
        policy.reset(description)
        iterations = 0
        while not env.finished and not observation.get("terminated", False):
            if max_iterations is not None and iterations >= max_iterations:
                break
            command = policy.act(observation)
            if not isinstance(command, dict) or "action" not in command:
                raise ValueError("policy.act must return an action argument object")
            steps = int(command.get("steps", 1))
            reasoning = command.get("reasoning")
            render_obs = bool(command.get("render_obs", True))
            reply = env.act(
                command["action"],
                steps=steps,
                reasoning=reasoning,
                render_obs=render_obs,
            )
            iterations += 1
            if reply.get("terminated") or env.finished:
                break
            observation = reply if render_obs else env.get_obs(include_media=True)
        return env.result()
