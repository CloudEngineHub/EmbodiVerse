"""Bounded JSON transport; credentials never follow redirects or ambient proxies."""

from __future__ import annotations

import json
import math
import uuid
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

# Allow the local service to finish a long action and return its receipt.
LOCAL_REQUEST_TIMEOUT = 1560
RESPONSE_LIMIT = 32 * 1024 * 1024
MODEL_LIMIT = 256 * 1024 * 1024


class APIError(RuntimeError):
    def __init__(self, payload):
        self.payload = payload
        error = payload.get("error", {})
        self.code = (
            error.get("code", "HTTP_ERROR") if isinstance(error, dict) else "HTTP_ERROR"
        )
        super().__init__(self.code)


class TransportError(RuntimeError):
    """An action may have executed. Reconcile with status before proceeding."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def endpoint(value):
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Expected a credential-free HTTP(S) endpoint")
    if parsed.scheme == "http" and parsed.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise ValueError(
            "Remote credentials require HTTPS; use loopback for SSH tunnels"
        )
    return value.rstrip("/")


def decode(data):
    def invalid(value):
        raise ValueError("Nonfinite JSON value")

    return json.loads(data, parse_constant=invalid)


class Transport:
    def __init__(self, url, token, timeout=120):
        self.url = endpoint(url)
        if (
            not isinstance(token, str)
            or len(token) < 32
            or not token.isascii()
            or any(c.isspace() for c in token)
        ):
            raise ValueError("A nonempty, whitespace-free access token is required")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Invalid timeout")
        self.token, self.timeout = token, timeout
        self.http = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, path, body=None, *, binary=False, timeout=None):
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Expected a relative API path")
        data = None if body is None else json.dumps(body, allow_nan=False).encode()
        if data is not None and len(data) > 65536:
            raise ValueError("Request exceeds 64 KiB")
        req = Request(
            self.url + path,
            data=data,
            headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
            },
        )
        try:
            try:
                response = self.http.open(
                    req, timeout=self.timeout if timeout is None else timeout
                )
            except HTTPError as exc:
                response = exc
            with response:
                if 300 <= response.status < 400:
                    raise TransportError("Redirect refused")
                resource = binary and response.status == 200
                model = resource and urlsplit(path).path.endswith("/model")
                limit = MODEL_LIMIT if model else RESPONSE_LIMIT
                raw = response.read(limit + 1)
                if len(raw) > limit:
                    raise TransportError(f"Response exceeds {limit // 2**20} MiB")
                if resource:
                    length = response.headers.get("Content-Length")
                    if length is not None and len(raw) != int(length):
                        raise TransportError("Incomplete resource response")
                    return raw
                value = decode(raw)
                if not isinstance(value, dict):
                    raise TransportError("Expected a JSON object from the task service")
                if response.status >= 400 or value.get("ok") is False:
                    raise APIError(value)
                return value
        except (URLError, OSError, ValueError, HTTPException) as exc:
            raise TransportError(
                "Request failed; do not assume an action was unexecuted"
            ) from exc


class EvaluationClient:
    def __init__(self, endpoint, token, timeout=120):
        self.transport = Transport(endpoint, token, timeout)

    def submit(self, manifest, *, request_id=None):
        """Keep request_id to safely resolve a submission whose reply was lost."""
        return self.transport.request(
            "/v1/submissions",
            {"request_id": request_id or str(uuid.uuid4()), "manifest": manifest},
        )

    def status(self, submission_id):
        return self.transport.request(
            "/v1/submissions/" + quote(submission_id, safe="")
        )

    def leaderboard(self):
        return self.transport.request("/v1/leaderboard")

    def configure_model(self, submission_id, *, base_url, model, api_key):
        """Deliver private inference credentials separately, before approval."""
        return self.transport.request(
            "/v1/submissions/" + quote(submission_id, safe="") + "/model",
            {"base_url": base_url, "model": model, "api_key": api_key},
        )

    def episode(self, status):
        """Explicitly use the operator-provisioned endpoint shown in job status."""
        active = status["active_episode"]
        if status.get("evaluation_track") == "model_api":
            raise ValueError(
                "The official Harbor agent runs model API episodes; poll status instead"
            )
        return RemoteEpisode(
            active["endpoint"],
            self.transport.token,
            active["id"],
            self.transport.timeout,
        )

    def session(self, submission_id, **kwargs):
        """Create a persistent session with warmup and automatic heartbeats."""
        from .session import UnifiedEpisodeSession

        return UnifiedEpisodeSession(
            self.transport.url,
            self.transport.token,
            submission_id,
            timeout=self.transport.timeout,
            **kwargs,
        )


class RemoteEpisode:
    def __init__(self, endpoint, token, episode_id, timeout=120):
        self.transport = Transport(endpoint, token, timeout)
        self.prefix = "/v1/episodes/" + quote(episode_id, safe="")
        self.control_step = None
        self.pending = None

    def _call(self, operation, body=None):
        result = self.transport.request(self.prefix + "/" + operation, body)
        if isinstance(result.get("control_step"), int):
            self.control_step = result["control_step"]
        return result

    def start(self):
        return self._call("start", {})

    def status(self):
        return self._call("status")

    def describe(self):
        return self._call("describe")["data"]

    def observe(self):
        return self._call("observe")["data"]

    def _mutate(self, operation, arguments):
        if self.pending is not None:
            raise RuntimeError(
                "Resolve the pending request before sending another action"
            )
        if self.control_step is None:
            raise RuntimeError("Call start or status first")
        body = {
            "request_id": str(uuid.uuid4()),
            "expected_step": self.control_step,
            "arguments": arguments,
        }
        if len(json.dumps(body, allow_nan=False).encode()) > 65536:
            raise ValueError("Request exceeds 64 KiB")
        self.pending = (operation, body)
        try:
            result = self._call(operation, body)
        except APIError as exc:
            if exc.code != "REQUEST_UNCERTAIN":
                self.pending = None
            raise
        self.pending = None
        return result["data"]

    def act(self, action, steps=1, *, reasoning=None):
        arguments = {"action": action, "steps": steps}
        if reasoning is not None:
            arguments["reasoning"] = reasoning
        # Local JSON errors must occur before marking the request as uncertain.
        json.dumps(arguments, allow_nan=False)
        return self._mutate("act", arguments)

    def give_up(self, reason):
        return self._mutate("give_up", {"reason": reason})

    def recover_pending(self):
        """Explicitly replay the IDENTICAL ID/body; the server returns its receipt."""
        if self.pending is None:
            raise RuntimeError("No pending request")
        operation, body = self.pending
        result = self._call(operation, body)
        self.pending = None
        return result["data"]

    def model_files(self):
        """List only the robot model resources declared by this task condition."""
        return self._call("model_files")["data"]

    def read_model(self, path):
        if not isinstance(path, str) or not path.startswith("/model/"):
            raise ValueError("Use an exact path returned by model_files")
        return self.transport.request(
            self.prefix + "/model?path=" + quote(path, safe=""), binary=True
        )

    def read_media(self, path):
        if not isinstance(path, str) or not path.startswith("/media/"):
            raise ValueError(
                "Only an exact /media/ path returned by observe is accepted"
            )
        return self.transport.request(
            self.prefix + "/media?path=" + quote(path, safe=""), binary=True
        )


class LocalClient:
    """Client for the local protected task service (`~/.embodiverse/connection.json`)."""

    def __init__(self, endpoint, token, timeout=LOCAL_REQUEST_TIMEOUT):
        self.transport = Transport(endpoint, token, timeout)

    @staticmethod
    def default_connection_path() -> Path:
        primary = Path.home() / ".embodiverse" / "connection.json"
        legacy = Path.home() / "embodiverse-connection.json"
        if primary.is_file() or not legacy.is_file():
            return primary
        return legacy

    @classmethod
    def from_connection(
        cls,
        connection_file: str | Path | None = None,
        *,
        timeout: float = LOCAL_REQUEST_TIMEOUT,
    ) -> LocalClient:
        """Connect using `~/.embodiverse/connection.json` (auto-generated by `install_local.py`)."""
        path = (
            Path(connection_file).expanduser()
            if connection_file is not None
            else cls.default_connection_path()
        )
        if not path.is_file():
            raise FileNotFoundError(
                f"Local connection file not found at {path}. "
                "Run `sudo python3 ./task_env/tooling/install_local.py` first."
            )
        cfg = decode(path.read_bytes())
        return cls(cfg["endpoint"], cfg["token"], timeout=timeout)

    def describe(self):
        return self.transport.request("/describe")

    def tasks(self):
        return self.transport.request("/tasks")

    def license(self):
        return self.transport.request("/license")

    def status(self):
        """Service phase and the current or last available episode usage."""
        return self.transport.request("/status")

    def usage(self):
        """Episode budget and per-operation request counts.

        Read the snapshot from the response's `usage` field. This call leaves
        the counters unchanged. Only executed control steps and host time
        limit the episode.
        """
        return self.transport.request("/usage")

    def start(
        self,
        *,
        task_id=None,
        terms_sha256,
        accept_data_license,
        accept_nvidia_eula,
        seed=0,
        lighting_scale=1.0,
    ):
        payload = {
            "terms_sha256": terms_sha256,
            "accept_data_license": accept_data_license,
            "accept_nvidia_eula": accept_nvidia_eula,
            "seed": seed,
            "lighting_scale": lighting_scale,
        }
        if task_id is not None:
            payload["task_id"] = task_id
        return self.transport.request("/start", payload)

    def stop(self):
        return self.transport.request("/stop", {})

    def model_files(self):
        return self.transport.request("/model/files")

    def read_model(self, path):
        if not isinstance(path, str) or not path.startswith("/model/"):
            raise ValueError("Use an exact path returned by model_files")
        return self.transport.request(
            "/model?path=" + quote(path, safe=""), binary=True
        )

    def image(self, camera: str | None = None):
        route = (
            "/image?camera=" + quote(camera, safe="")
            if camera is not None
            else "/image"
        )
        return self.transport.request(route, binary=True)

    def observe(self):
        return self.transport.request("/observe")

    def act(self, action, steps=1, *, reasoning=None):
        body = {"action": action, "steps": steps}
        if reasoning is not None:
            body["reasoning"] = reasoning
        return self.transport.request("/act", body)

    def give_up(self, reason):
        return self.transport.request("/give_up", {"reason": reason})

    def parameters(self):
        return self.transport.request("/parameters")

    def set_lighting(self, scale):
        return self.transport.request("/parameters", {"lighting_scale": scale})
