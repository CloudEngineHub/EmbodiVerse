import argparse
import importlib
import json
import os
from pathlib import Path

from .client import EvaluationClient
from .runner import run, run_session
from .session import EncryptedPackageLoader, HarborLocalRuntime


def _load_policy(spec: str):
    module, name = spec.split(":", 1)
    return getattr(importlib.import_module(module), name)()


def main():
    parser = argparse.ArgumentParser(
        description="EmbodiVerse local encrypted package & evaluation client"
    )
    parser.add_argument("--endpoint", default="http://127.0.0.1:8879")
    parser.add_argument(
        "--timeout",
        type=float,
        default=1200,
        help="Per-request timeout, including first environment startup",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    submit = sub.add_parser("submit")
    submit.add_argument("manifest", type=Path)
    submit.add_argument("--request-id", required=True)
    status = sub.add_parser("status")
    status.add_argument("submission_id")
    sub.add_parser("leaderboard")
    configure = sub.add_parser("configure-model")
    configure.add_argument("submission_id")
    configure.add_argument("--base-url", required=True)
    configure.add_argument("--model", required=True)
    configure.add_argument(
        "--key-file",
        type=Path,
        required=True,
        help="Owner-only JSON file containing api_key; never passed as a CLI argument",
    )
    execute = sub.add_parser("run")
    execute.add_argument("submission_id")
    execute.add_argument(
        "--policy",
        required=True,
        help="Local module:factory; executed ONLY on your machine",
    )
    execute.add_argument("--wait-seconds", type=float, default=3600)

    session_cmd = sub.add_parser(
        "run-session",
        help="Run a policy in a persistent session with automatic heartbeats",
    )
    session_cmd.add_argument("submission_id")
    session_cmd.add_argument(
        "--policy",
        required=True,
        help="Local module:factory; executed ONLY on your machine",
    )
    session_cmd.add_argument("--warmup-timeout", type=float, default=1800)

    local_cmd = sub.add_parser(
        "run-package",
        aliases=["local-harbor"],
        help="Run a local encrypted task package (.evpkg + key) against a Python policy",
    )
    local_cmd.add_argument("--task-id", required=True)
    local_cmd.add_argument("--package", type=Path, required=True)
    local_cmd.add_argument("--key-file", type=Path)
    local_cmd.add_argument("--policy", required=True)
    local_cmd.add_argument("--output-dir", type=Path, default=Path("./local_eval_out"))

    args = parser.parse_args()

    if args.command in {"run-package", "local-harbor"}:
        loader = EncryptedPackageLoader(args.package, key_file=args.key_file)
        runtime = HarborLocalRuntime(args.task_id, loader)
        runtime.start()
        try:
            policy = _load_policy(args.policy)
            session = runtime.connect_session()
            run_session(session, policy)
            result = runtime.write_harbor_artifacts(args.output_dir)
        finally:
            runtime.close()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    token = os.environ.get("EMBODIVERSE_ACCESS_TOKEN")
    if not token:
        parser.error("Set EMBODIVERSE_ACCESS_TOKEN; never put it in a public manifest")
    client = EvaluationClient(args.endpoint, token, timeout=args.timeout)
    if args.command == "submit":
        result = client.submit(
            json.loads(args.manifest.read_text()), request_id=args.request_id
        )
    elif args.command == "configure-model":
        if args.key_file.stat().st_mode & 0o077:
            parser.error("The model key file must be owner-only (chmod 600)")
        value = json.loads(args.key_file.read_text())
        if not isinstance(value, dict):
            parser.error("Model key file must be a JSON object containing api_key")
        key = value.get("api_key", value.get("OPENAI_API_KEY"))
        if not isinstance(key, str) or not key:
            parser.error("Model key file must contain api_key")
        result = client.configure_model(
            args.submission_id, base_url=args.base_url, model=args.model, api_key=key
        )
    elif args.command == "status":
        result = client.status(args.submission_id)
    elif args.command == "leaderboard":
        result = client.leaderboard()
    elif args.command == "run-session":
        policy = _load_policy(args.policy)
        session = client.session(args.submission_id)
        result = run_session(session, policy, warmup_timeout=args.warmup_timeout)
    else:
        policy = _load_policy(args.policy)
        result = run(client, args.submission_id, policy, wait_seconds=args.wait_seconds)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
