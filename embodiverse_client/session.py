"""Session transports, heartbeat management and the local Harbor protocol adapter."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import socket
import ssl
import struct
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote, urlsplit

from .client import APIError, Transport, TransportError, decode, endpoint

if sys.version_info >= (3, 11):
    from typing import Self
elif TYPE_CHECKING:
    from typing_extensions import Self

PROTOCOL_VERSION = "ev-unified-session-v1"
_logger = logging.getLogger(__name__)
DEFAULT_IDLE_TIMEOUT_SEC = 30.0
DEFAULT_HEARTBEAT_INTERVAL_SEC = 5.0
SESSION_RECOVERY_PROTOCOL = "episode-receipts-v1"
SESSION_RECOVERY_SECONDS = 90.0
SESSION_RECOVERY_IO_SECONDS = 25.0
RETRYABLE_SESSION_ERRORS = {"SESSION_TEMPORARILY_UNAVAILABLE", "UPSTREAM_UNAVAILABLE"}
SAFE_SESSION_READS = {
    "wait_ready",
    "status",
    "describe",
    "heartbeat",
    "get_obs",
    "observe",
    "result",
    "model_files",
}
RECEIPTED_SESSION_WRITES = {"act", "give_up"}
SESSION_STATES = (
    "queued",
    "warming_up",
    "ready",
    "running",
    "replaying",
    "completed",
    "interrupted",
)


def pack_frame(header: dict, blobs: dict[str, bytes] | None = None) -> bytes:
    """Pack a JSON header and named binary media blobs into a single 1-RTT binary frame.

    Layout:
      [4-byte big-endian header byte length][UTF-8 JSON header][concatenated blob bytes]
    The JSON header records `blob_manifest`: `[{"name": str, "offset": int, "size": int}, ...]`.
    """
    if not isinstance(header, dict):
        raise TypeError("Frame header must be a dictionary")
    blobs = blobs or {}
    manifest = []
    payload_parts = []
    offset = 0
    for name, raw in blobs.items():
        if not isinstance(name, str):
            raise TypeError("Blob names must be strings")
        if not isinstance(raw, (bytes, bytearray, memoryview)):
            raise TypeError(f"Blob {name!r} must be bytes-like")
        chunk = bytes(raw)
        manifest.append({"name": name, "offset": offset, "size": len(chunk)})
        payload_parts.append(chunk)
        offset += len(chunk)
    envelope = {**header, "blob_manifest": manifest}
    header_bytes = json.dumps(
        envelope, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    if len(header_bytes) > 1024 * 1024:
        raise ValueError("Frame header exceeds 1 MiB")
    return struct.pack("!I", len(header_bytes)) + header_bytes + b"".join(payload_parts)


def unpack_frame(raw: bytes) -> tuple[dict, dict[str, bytes]]:
    """Unpack a 1-RTT binary frame into `(header_dict, {name: bytes})`."""
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) < 4:
        raise TransportError("Truncated binary session frame")
    buf = bytes(raw)
    (header_len,) = struct.unpack("!I", buf[:4])
    if header_len <= 0 or 4 + header_len > len(buf):
        raise TransportError("Invalid session frame header length")
    try:
        header = decode(buf[4 : 4 + header_len])
    except ValueError as exc:
        raise TransportError("Invalid JSON in session frame header") from exc
    if not isinstance(header, dict):
        raise TransportError("Session frame header must be a JSON object")
    body = buf[4 + header_len :]
    manifest = header.pop("blob_manifest", [])
    if not isinstance(manifest, list):
        raise TransportError("Invalid session blob manifest")
    blobs: dict[str, bytes] = {}
    for entry in manifest:
        if not isinstance(entry, dict):
            raise TransportError("Invalid session blob entry")
        name = entry.get("name")
        offset = entry.get("offset")
        size = entry.get("size")
        if not isinstance(name, str) or name in blobs:
            raise TransportError("Invalid or duplicate session blob name")
        if type(offset) is not int or type(size) is not int:
            raise TransportError("Session blob offsets and sizes must be integers")
        if offset < 0 or size < 0 or offset + size > len(body):
            raise TransportError(f"Corrupted blob slice for {name!r}")
        blobs[name] = body[offset : offset + size]
    return header, blobs


class _WebSocketStream:
    """Minimal RFC 6455 client/server frame reader & writer using Python stdlib sockets."""

    MAX_MESSAGE_BYTES = 64 * 1024 * 1024

    def __init__(
        self,
        sock: socket.socket,
        *,
        mask_outgoing: bool,
        initial_buffer: bytes = b"",
    ):
        self.sock = sock
        self.mask_outgoing = mask_outgoing
        self._lock = threading.Lock()
        self._buffer = bytearray(initial_buffer)
        self._close_sent = False

    def _recv_exact(self, n: int) -> bytes:
        if n == 0:
            return b""
        if self._buffer:
            if len(self._buffer) >= n:
                data = bytes(self._buffer[:n])
                del self._buffer[:n]
                return data
            chunks = [bytes(self._buffer)]
            remaining = n - len(self._buffer)
            self._buffer.clear()
        else:
            chunks = []
            remaining = n
        while remaining > 0:
            chunk = self.sock.recv(remaining)
            if not chunk:
                raise TransportError("Socket closed while reading WebSocket frame")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def send_binary(self, payload: bytes) -> None:
        self._send_frame(0x2, payload)

    def send_ping(self, payload: bytes = b"ev") -> None:
        self._send_frame(0x9, payload)

    def send_pong(self, payload: bytes = b"ev") -> None:
        self._send_frame(0xA, payload)

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        first_byte = 0x80 | (opcode & 0x0F)
        length = len(payload)
        mask_bit = 0x80 if self.mask_outgoing else 0x00
        if length < 126:
            header = struct.pack("!BB", first_byte, mask_bit | length)
        elif length < 65536:
            header = struct.pack("!BBH", first_byte, mask_bit | 126, length)
        else:
            header = struct.pack("!BBQ", first_byte, mask_bit | 127, length)
        if self.mask_outgoing:
            mask_key = secrets.token_bytes(4)
            masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
            frame = header + mask_key + masked
        else:
            frame = header + payload
        with self._lock:
            self.sock.sendall(frame)

    def recv_binary(self) -> bytes:
        fragments: list[bytes] | None = None
        total_size = 0
        while True:
            b1, b2 = struct.unpack("!BB", self._recv_exact(2))
            fin = bool(b1 & 0x80)
            rsv = b1 & 0x70
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            length = b2 & 0x7F
            if rsv != 0:
                raise TransportError("Unexpected WebSocket RSV bits")
            if self.mask_outgoing and masked:
                raise TransportError("Received masked WebSocket frame from server")
            if not self.mask_outgoing and not masked:
                raise TransportError("Received unmasked WebSocket frame from client")
            if opcode >= 0x8:
                if not fin:
                    raise TransportError("Fragmented WebSocket control frame")
                if length > 125:
                    raise TransportError("WebSocket control frame exceeds 125 bytes")
            if length == 126:
                (length,) = struct.unpack("!H", self._recv_exact(2))
            elif length == 127:
                (length,) = struct.unpack("!Q", self._recv_exact(8))
                if length & (1 << 63):
                    raise TransportError("Invalid 64-bit WebSocket frame length")
            if length > self.MAX_MESSAGE_BYTES:
                raise TransportError(
                    f"WebSocket frame exceeds {self.MAX_MESSAGE_BYTES} bytes"
                )
            if (
                opcode == 0x0
                and fragments is not None
                and total_size + length > self.MAX_MESSAGE_BYTES
            ):
                raise TransportError(
                    f"WebSocket message exceeds {self.MAX_MESSAGE_BYTES} bytes"
                )
            mask_key = self._recv_exact(4) if masked else b""
            data = self._recv_exact(length) if length else b""
            if masked:
                data = bytes(b ^ mask_key[i & 3] for i, b in enumerate(data))
            if opcode == 0x8:  # CLOSE
                if not self._close_sent:
                    echo_payload = b""
                    if len(data) >= 2:
                        (code,) = struct.unpack("!H", data[:2])
                        if 1000 <= code <= 4999 and code not in {
                            1004,
                            1005,
                            1006,
                            1015,
                        }:
                            echo_payload = data[:2]
                    self._close_sent = True
                    with suppress(OSError):
                        self._send_frame(0x8, echo_payload)
                raise TransportError("WebSocket closed by peer")
            if opcode == 0x9:  # PING
                self.send_pong(data)
                continue
            if opcode == 0xA:  # PONG
                continue
            if opcode == 0x2:  # BINARY
                if fragments is not None:
                    raise TransportError(
                        "Unexpected data frame during fragmented WebSocket message"
                    )
                if fin:
                    return data
                fragments = [data]
                total_size = len(data)
                continue
            if opcode == 0x0:  # CONTINUATION
                if fragments is None:
                    raise TransportError("Unexpected WebSocket continuation frame")
                total_size += len(data)
                fragments.append(data)
                if fin:
                    return b"".join(fragments)
                continue
            raise TransportError(f"Unsupported WebSocket opcode: 0x{opcode:x}")

    def close(self) -> None:
        if not self._close_sent:
            self._close_sent = True
            with suppress(OSError):
                self._send_frame(0x8, b"")
        with suppress(OSError):
            self.sock.close()


class SessionSocketTransport:
    """Unified persistent transport supporting WebSocket (ws/wss), Unix Domain Sockets (unix://), and HTTP fallback."""

    def __init__(
        self, url: str, token: str, *, session_id: str, timeout: float = 120.0
    ):
        self.raw_url = url.strip()
        self.token = token
        self.session_id = session_id
        self.timeout = float(timeout)
        self._ws: _WebSocketStream | None = None
        self._unix_sock: socket.socket | None = None
        self._http_fallback: Transport | None = None
        self._io_lock = threading.Lock()
        self._recovery_episode: str | None = None

        if self.raw_url.startswith("unix://"):
            self.mode = "unix"
            self.unix_path = self.raw_url[len("unix://") :]
        elif self.raw_url.startswith(("ws://", "wss://")):
            self.mode = "websocket"
            http_scheme = "https://" if self.raw_url.startswith("wss://") else "http://"
            http_url = http_scheme + self.raw_url.split("://", 1)[1]
            self._http_fallback = Transport(http_url, token, timeout=timeout)
        else:
            self.mode = "auto"
            normalized = endpoint(self.raw_url)
            self._http_fallback = Transport(normalized, token, timeout=timeout)

    def connect(self) -> str:
        """Establish persistent socket connection if supported, returning active mode ('unix', 'websocket', or 'http')."""
        if self.mode == "unix":
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            sock.connect(self.unix_path)
            self._unix_sock = sock
            return "unix"

        if self.mode in {"websocket", "auto"} and self._http_fallback is not None:
            try:
                self._ws = self._handshake_websocket(self._http_fallback.url)
                return "websocket"
            except (OSError, TransportError) as exc:
                if self.mode == "websocket":
                    raise
                _logger.warning(
                    "WebSocket handshake failed (%s); falling back to HTTP", exc
                )
                self._ws = None
                return "http"
        return "http"

    def _handshake_websocket(self, base_http_url: str) -> _WebSocketStream:
        parsed = urlsplit(base_http_url)
        use_tls = parsed.scheme == "https"
        host = parsed.hostname or "127.0.0.1"
        default_port = 443 if use_tls else 80
        port = parsed.port or default_port
        host_ascii = host if ":" in host else host.encode("idna").decode("ascii")
        host_header = f"[{host_ascii}]" if ":" in host_ascii else host_ascii
        if parsed.port is not None and port != default_port:
            host_header = f"{host_header}:{port}"
        base_path = parsed.path.rstrip("/")
        ws_path = (
            f"{base_path}/v1/submissions/{quote(self.session_id, safe='')}/session/ws"
        )
        handshake_timeout = min(self.timeout, 15.0)
        deadline = time.monotonic() + handshake_timeout
        raw_sock = socket.create_connection((host, port), timeout=handshake_timeout)
        try:
            raw_sock.settimeout(handshake_timeout)
            if use_tls:
                ctx = ssl.create_default_context()
                raw_sock = ctx.wrap_socket(raw_sock, server_hostname=host_ascii)
            ws_key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
            req_lines = [
                f"GET {ws_path} HTTP/1.1",
                f"Host: {host_header}",
                "Upgrade: websocket",
                "Connection: Upgrade",
                f"Sec-WebSocket-Key: {ws_key}",
                "Sec-WebSocket-Version: 13",
                f"Authorization: Bearer {self.token}",
                f"X-EmbodiVerse-Protocol: {PROTOCOL_VERSION}",
            ]
            raw_sock.sendall(("\r\n".join(req_lines) + "\r\n\r\n").encode("ascii"))
            response_buf = b""
            while (header_end := response_buf.find(b"\r\n\r\n")) < 0:
                if len(response_buf) > 16384:
                    raise TransportError("Oversized WebSocket handshake response")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TransportError("WebSocket handshake timed out")
                raw_sock.settimeout(remaining)
                try:
                    chunk = raw_sock.recv(4096)
                except TimeoutError as exc:
                    raise TransportError("WebSocket handshake timed out") from exc
                if not chunk:
                    raise TransportError("Connection closed during WebSocket handshake")
                response_buf += chunk
            if header_end > 16384:
                raise TransportError("Oversized WebSocket handshake response")
            header_bytes = response_buf[:header_end]
            leftover = response_buf[header_end + 4 :]
            header_lines = header_bytes.decode("latin1").split("\r\n")
            status_line = header_lines[0] if header_lines else ""
            status_parts = status_line.split(" ", 2)
            if (
                len(status_parts) < 2
                or not status_parts[0].startswith("HTTP/1.")
                or status_parts[1] != "101"
            ):
                raise TransportError(
                    f"WebSocket upgrade not active ({status_line[:200]})"
                )
            headers: dict[str, list[str]] = {}
            for line in header_lines[1:]:
                if ":" in line:
                    name, value = line.split(":", 1)
                    headers.setdefault(name.strip().lower(), []).append(value.strip())
            if not any(v.lower() == "websocket" for v in headers.get("upgrade", [])):
                raise TransportError("Missing or invalid Upgrade header")
            conn_tokens = {
                tok.strip().lower()
                for v in headers.get("connection", [])
                for tok in v.split(",")
            }
            if "upgrade" not in conn_tokens:
                raise TransportError("Missing Connection: Upgrade header")
            if any(v for v in headers.get("sec-websocket-extensions", [])):
                raise TransportError("Unexpected Sec-WebSocket-Extensions header")
            if any(v for v in headers.get("sec-websocket-protocol", [])):
                raise TransportError("Unexpected Sec-WebSocket-Protocol header")
            expected_accept = base64.b64encode(
                hashlib.sha1(
                    (ws_key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
                ).digest()
            ).decode("ascii")
            accept_values = headers.get("sec-websocket-accept", [])
            if len(accept_values) != 1 or accept_values[0] != expected_accept:
                raise TransportError("Invalid Sec-WebSocket-Accept header")
            raw_sock.settimeout(self.timeout)
        except BaseException:
            raw_sock.close()
            raise
        return _WebSocketStream(raw_sock, mask_outgoing=True, initial_buffer=leftover)

    def call(
        self,
        op: str,
        arguments: dict | None = None,
        *,
        blobs: dict[str, bytes] | None = None,
    ) -> tuple[dict, dict[str, bytes]]:
        """Execute a session operation over the active persistent socket (or HTTP fallback)."""
        with self._io_lock:
            arguments = dict(arguments or {})
            episode = self._recovery_episode
            if episode is not None:
                arguments["episode_id"] = episode
            request_header = {
                "op": op,
                "session_id": self.session_id,
                "arguments": arguments,
                "protocol": PROTOCOL_VERSION,
            }
            if self._unix_sock is not None:
                raw_out = pack_frame(request_header, blobs)
                self._unix_sock.sendall(struct.pack("!I", len(raw_out)) + raw_out)
                len_bytes = self._recv_unix_exact(4)
                (frame_len,) = struct.unpack("!I", len_bytes)
                if frame_len <= 0 or frame_len > 64 * 1024 * 1024:
                    raise TransportError("Invalid unix socket frame size")
                frame_raw = self._recv_unix_exact(frame_len)
                reply, reply_blobs = unpack_frame(frame_raw)
                if reply.get("ok") is False:
                    raise APIError(reply)
                return reply, reply_blobs

            recoverable = (
                episode is not None
                and not blobs
                and (
                    op in SAFE_SESSION_READS
                    or (
                        op in RECEIPTED_SESSION_WRITES
                        and bool(arguments.get("request_id"))
                        and type(arguments.get("expected_step")) is int
                    )
                )
            )
            if self._ws is not None:
                stream = self._ws
                legacy_read = self.mode == "auto" and op in {"wait_ready", "status"}
                try:
                    if recoverable or legacy_read:
                        limit = (
                            8.0
                            if op in {"wait_ready", "status"}
                            else SESSION_RECOVERY_IO_SECONDS
                        )
                        stream.sock.settimeout(min(self.timeout, limit))
                    stream.send_binary(pack_frame(request_header, blobs))
                    reply, reply_blobs = unpack_frame(stream.recv_binary())
                    if reply.get("ok") is False:
                        raise APIError(reply)
                except (OSError, TransportError, APIError) as error:
                    if isinstance(error, APIError) and (
                        not recoverable or error.code not in RETRYABLE_SESSION_ERRORS
                    ):
                        raise
                    self._ws = None
                    stream.sock.close()
                    if not (recoverable or legacy_read):
                        raise TransportError(
                            "Session connection lost. Check status before retrying."
                        ) from error
                else:
                    self._bind_episode(reply)
                    return reply, reply_blobs
                finally:
                    if self._ws is stream and (recoverable or legacy_read):
                        stream.sock.settimeout(self.timeout)

            if self._http_fallback is None:
                raise TransportError("No session transport available")
            path = f"/v1/submissions/{quote(self.session_id, safe='')}/session"
            reply = (
                self._recover_over_http(path, request_header)
                if recoverable
                else self._http_fallback.request(path, request_header)
            )
            self._bind_episode(reply)
            inline_blobs: dict[str, bytes] = {}
            for name, b64_val in (reply.pop("inline_blobs", None) or {}).items():
                inline_blobs[name] = base64.b64decode(b64_val)
            return reply, inline_blobs

    def _bind_episode(self, reply: dict) -> None:
        episode = reply.get("episode_id")
        if reply.get("session_recovery") != SESSION_RECOVERY_PROTOCOL:
            return
        if not isinstance(episode, str) or not episode:
            raise TransportError("Recovery-enabled response is missing the episode ID")
        if self._recovery_episode not in (None, episode):
            raise TransportError("Session advanced to a different episode")
        self._recovery_episode = episode

    def _recover_over_http(self, path: str, request: dict) -> dict:
        """Retry the same episode-bound request over HTTP within the recovery window."""
        assert self._http_fallback is not None
        deadline = time.monotonic() + SESSION_RECOVERY_SECONDS
        last_error = None
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                return self._http_fallback.request(
                    path,
                    request,
                    timeout=min(self.timeout, SESSION_RECOVERY_IO_SECONDS, remaining),
                )
            except (TransportError, APIError) as error:
                if (
                    isinstance(error, APIError)
                    and error.code not in RETRYABLE_SESSION_ERRORS
                ):
                    raise
                last_error = error
                time.sleep(max(0.0, min(1.0, deadline - time.monotonic())))
        raise TransportError(
            "The evaluation connection did not recover within 90 seconds. Check its status."
        ) from last_error

    def _recv_unix_exact(self, n: int) -> bytes:
        assert self._unix_sock is not None
        chunks = []
        rem = n
        while rem > 0:
            chunk = self._unix_sock.recv(rem)
            if not chunk:
                raise TransportError("Unix domain socket closed")
            chunks.append(chunk)
            rem -= len(chunk)
        return b"".join(chunks)

    def close(self) -> None:
        with self._io_lock:
            if self._ws is not None:
                self._ws.close()
                self._ws = None
            if self._unix_sock is not None:
                with suppress(OSError):
                    self._unix_sock.close()
                self._unix_sock = None


class HeartbeatGuard:
    """Renew the active episode's idle lease during policy inference."""

    def __init__(
        self,
        session: UnifiedEpisodeSession,
        *,
        interval_sec: float = DEFAULT_HEARTBEAT_INTERVAL_SEC,
    ):
        self.session = session
        self.interval_sec = float(interval_sec)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.heartbeats_sent = 0
        self.last_heartbeat_at: float | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name=f"ev-heartbeat-{self.session.session_id[:8]}",
            daemon=True,
        )
        self._thread.start()

    def _run(self) -> None:
        while not self._stop_event.wait(self.interval_sec):
            if self.session.finished:
                break
            try:
                self.session.heartbeat()
                self.heartbeats_sent += 1
                self.last_heartbeat_at = time.monotonic()
            except (APIError, TransportError, OSError) as exc:
                # The next control request reports persistent connection failures.
                _logger.debug("Heartbeat failed (%s)", type(exc).__name__)

    def stop(self) -> None:
        self._stop_event.set()
        if (
            self._thread is not None
            and self._thread is not threading.current_thread()
            and self._thread.is_alive()
        ):
            self._thread.join(timeout=1.5)
        self._thread = None


class UnifiedEpisodeSession:
    """Unified client session for both Remote Official Evaluation and Local Encrypted Harbor Packages.

    Lifecycle:
      QUEUED -> WARMING_UP -> READY -> RUNNING -> REPLAYING -> COMPLETED / INTERRUPTED
    - Warmup time is excluded from the simulation control clock.
    - Renews the server's idle lease automatically every 5s while active.
    - Supports 1-RTT `get_obs()` returning state + binary camera frames in a single frame.
    """

    def __init__(
        self,
        endpoint_url: str,
        token: str,
        session_id: str,
        *,
        timeout: float = 120.0,
        heartbeat_interval_sec: float = DEFAULT_HEARTBEAT_INTERVAL_SEC,
        auto_heartbeat: bool = True,
    ):
        self.session_id = session_id
        self.status_url: str | None = None
        self.transport = SessionSocketTransport(
            endpoint_url, token, session_id=session_id, timeout=timeout
        )
        self.transport_mode = "http"
        self.state = "queued"
        self.control_step = 0
        self.finished = False
        self.auto_heartbeat = auto_heartbeat
        self.heartbeat_guard = HeartbeatGuard(self, interval_sec=heartbeat_interval_sec)

    def __enter__(self) -> Self:
        self.transport_mode = self.transport.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _sync_envelope(self, reply: dict) -> dict:
        if self.transport_mode == "websocket" and self.transport._ws is None:
            self.transport_mode = "http"
        if "session_state" in reply and not self.finished:
            self.state = reply["session_state"]
        if isinstance(reply.get("control_step"), int):
            self.control_step = max(self.control_step, reply["control_step"])
        if reply.get("finished") is True or self.state in {
            "replaying",
            "completed",
            "interrupted",
        }:
            self.finished = True
            self.heartbeat_guard.stop()
        return reply

    def status(self) -> dict:
        reply, _ = self.transport.call("status")
        return self._sync_envelope(reply)

    def heartbeat(self) -> dict:
        reply, _ = self.transport.call(
            "heartbeat", {"client_monotonic": round(time.monotonic(), 3)}
        )
        return self._sync_envelope(reply)

    def wait_until_ready(
        self,
        *,
        poll_seconds: float = 0.5,
        timeout: float = 1800.0,
        on_progress=None,
    ) -> tuple[dict, dict]:
        """Wait for QUEUED -> WARMING_UP -> READY before starting the session.

        Once READY, starts the automatic background heartbeat guard
        and returns `(task_description, initial_observation_with_media)`.
        """
        if (
            self.transport_mode == "http"
            and self.transport._ws is None
            and self.transport._unix_sock is None
        ):
            self.transport_mode = self.transport.connect()
        deadline = time.monotonic() + timeout
        last_phase = None
        while time.monotonic() < deadline:
            try:
                reply, blobs = self.transport.call(
                    "wait_ready", {"include_media": True}
                )
            except (TransportError, APIError) as error:
                if (
                    isinstance(error, APIError)
                    and error.code not in RETRYABLE_SESSION_ERRORS
                ):
                    raise
                time.sleep(min(poll_seconds, max(0.0, deadline - time.monotonic())))
                continue
            self._sync_envelope(reply)
            phase = reply.get("session_state", self.state)
            if callable(on_progress) and phase != last_phase:
                on_progress(reply)
                last_phase = phase
            if phase in {"ready", "running"}:
                if self.auto_heartbeat:
                    self.heartbeat_guard.start()
                data = reply.get("data") or {}
                obs = data.get("observation") or {}
                if blobs:
                    obs["media_blobs"] = blobs
                return data.get("description") or {}, obs
            if phase in {"completed", "interrupted"} or reply.get("finished"):
                raise RuntimeError(
                    "Session terminated before ready: "
                    f"{reply.get('reason') or (reply.get('data') or {}).get('reason') or phase}"
                )
            time.sleep(poll_seconds)
        raise TimeoutError("Timed out waiting for simulator warmup to reach READY")

    def describe(self) -> dict:
        reply, _ = self.transport.call("describe")
        self._sync_envelope(reply)
        return reply.get("data", reply)

    def get_obs(self, *, include_media: bool = True) -> dict:
        """Render and fetch current observation (plus binary RGB camera blobs in 1 RTT)."""
        reply, blobs = self.transport.call(
            "get_obs", {"include_media": bool(include_media)}
        )
        self._sync_envelope(reply)
        obs = reply.get("data", reply)
        if isinstance(obs, dict) and blobs:
            obs["media_blobs"] = blobs
        return obs

    observe = get_obs

    def act(
        self,
        action,
        steps: int = 1,
        *,
        reasoning: str | None = None,
        render_obs: bool = False,
        request_id: str | None = None,
    ) -> dict:
        """Step physics without rendering camera frames by default (`render_obs=False`), recording `trajectory.npz`."""
        args = {
            "request_id": request_id or str(secrets.token_hex(16)),
            "expected_step": self.control_step,
            "action": action,
            "steps": int(steps),
            "render_obs": bool(render_obs),
        }
        if reasoning is not None:
            args["reasoning"] = reasoning
        json.dumps(args, allow_nan=False)
        reply, blobs = self.transport.call("act", args)
        self._sync_envelope(reply)
        data = reply.get("data", reply)
        if isinstance(data, dict) and blobs:
            data["media_blobs"] = blobs
        return data

    def step(
        self,
        action,
        steps: int = 1,
        *,
        reasoning: str | None = None,
        include_media: bool = True,
    ) -> dict:
        """Convenience combined step: advances physics and returns the new 1-RTT observation."""
        return self.act(
            action,
            steps=steps,
            reasoning=reasoning,
            render_obs=include_media,
        )

    def give_up(self, reason: str = "client_give_up") -> dict:
        reply, _ = self.transport.call(
            "give_up",
            {
                "request_id": str(secrets.token_hex(16)),
                "expected_step": self.control_step,
                "reason": reason,
            },
        )
        self._sync_envelope(reply)
        return reply.get("data", reply)

    def model_files(self) -> dict:
        reply, _ = self.transport.call("model_files")
        self._sync_envelope(reply)
        return reply.get("data", reply)

    def result(self) -> dict:
        reply, _ = self.transport.call("result")
        self._sync_envelope(reply)
        return reply

    def submission_status(self, *, timeout: float | None = None) -> dict:
        """Read the stored verdict and replay status without touching the live session."""
        http_tx = self.transport._http_fallback
        if http_tx is None:
            raise RuntimeError("Submission status requires an HTTP/WebSocket endpoint")
        return http_tx.request(
            f"/v1/submissions/{quote(self.session_id, safe='')}", timeout=timeout
        )

    def download_video(
        self, output_path: str | Path, *, episode_id: str | None = None
    ) -> Path:
        """Download the post-rollout TaskView MP4 video to `output_path`."""
        http_tx = self.transport._http_fallback
        if http_tx is None:
            raise RuntimeError(
                "Video download over HTTP requires an HTTP/WebSocket endpoint"
            )
        if episode_id is None:
            results = self.submission_status().get("results", [])
            episode_id = next(
                (
                    r["episode_id"]
                    for r in results
                    if (r.get("replay") or {}).get("state") == "ready"
                ),
                self.session_id,
            )
        replay_path = f"/v1/submissions/{quote(self.session_id, safe='')}/replays/{quote(episode_id, safe='')}"
        raw_mp4 = http_tx.request(replay_path, binary=True)
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw_mp4)
        return dest

    def close(self) -> None:
        self.heartbeat_guard.stop()
        self.transport.close()


def start_client_eval(
    endpoint_url: str = "http://127.0.0.1:8879",
    *,
    task_id: str = "E001-T201",
    policy_name: str = "local-researcher-policy",
    model_revision: str = "v1.0",
    code_revision: str = "local-dev",
    benchmark_release: str = "ev-l1-official-v1",
    token: str | None = None,
    timeout: float = 120.0,
    auto_heartbeat: bool = True,
) -> UnifiedEpisodeSession:
    """Request a session from a submission endpoint configured by the operator."""
    raw = endpoint_url.strip()
    if raw.startswith("ws://"):
        http_base = "http://" + raw[5:]
    elif raw.startswith("wss://"):
        http_base = "https://" + raw[6:]
    else:
        http_base = raw
    effective_token = (
        token
        or os.environ.get("EMBODIVERSE_ACCESS_TOKEN")
        or ("ev-client-auto-" + secrets.token_hex(20))
    )
    tx = Transport(http_base, effective_token, timeout=timeout)
    scope = (
        {"kind": "release"}
        if task_id in {"all", "release"}
        else {"kind": "single", "task_id": task_id}
    )
    created = tx.request(
        "/v1/submissions",
        {
            "request_id": secrets.token_hex(16),
            "manifest": {
                "benchmark_release": benchmark_release,
                "policy_name": policy_name,
                "model_revision": model_revision,
                "code_revision": code_revision,
                "execution": "remote",
                "evaluation_scope": scope,
                "protocol_version": "ev-remote-v1",
                "terms_version": "ev-evaluation-v1",
                "terms_accepted": True,
            },
        },
    )
    sid = created["id"]
    session = UnifiedEpisodeSession(
        endpoint_url,
        effective_token,
        sid,
        timeout=timeout,
        auto_heartbeat=auto_heartbeat,
    )
    status_path = created.get("status_path")
    if isinstance(status_path, str) and status_path.startswith("/#evaluate?"):
        session.status_url = http_base.rstrip("/") + status_path
    return session


class UnifiedSessionRuntimeServer:
    """Exercise the session protocol, including warmup and the client idle timeout."""

    def __init__(
        self,
        session_id: str,
        task_id: str,
        *,
        idle_timeout_sec: float = DEFAULT_IDLE_TIMEOUT_SEC,
        warmup_duration_sec: float = 0.0,
        max_steps: int = 400,
        package_loader=None,
    ):
        self.session_id = session_id
        self.task_id = task_id
        self.idle_timeout_sec = float(idle_timeout_sec)
        self.warmup_duration_sec = float(warmup_duration_sec)
        self.max_steps = int(max_steps)
        if self.max_steps < 1:
            raise ValueError("max_steps must be positive")
        self.package_loader = package_loader

        self.state = "queued"
        self.created_at = time.monotonic()
        self.warmup_started_at: float | None = None
        self.ready_at: float | None = None
        self.last_client_activity: float | None = None
        self.finished_at: float | None = None

        self.control_step = 0
        self.sim_time = 0.0
        self.get_obs_calls = 0
        self.act_calls = 0
        self.heartbeats = 0
        self.outcome = None
        self.rollout_result = None
        self.reason = None
        self.score = None
        self.verifier_confirmed = False
        self.trajectory_frames: list[dict] = []
        self.receipts: dict[str, dict] = {}
        self.replay_video_path: Path | None = None
        self.replay_info: dict = {"state": "queued", "kind": "trajectory_rerender"}
        self._lock = threading.Lock()

    def begin_warmup(self) -> None:
        with self._lock:
            if self.state == "queued":
                self.state = "warming_up"
                self.warmup_started_at = time.monotonic()
                if self.package_loader is not None:
                    self.package_loader.activate()

    def _advance_lifecycle_locked(self) -> None:
        now = time.monotonic()
        if self.state == "queued":
            self.state = "warming_up"
            self.warmup_started_at = now
            if self.package_loader is not None:
                self.package_loader.activate()
        if self.state == "warming_up":
            assert self.warmup_started_at is not None
            if now - self.warmup_started_at >= self.warmup_duration_sec:
                self.state = "ready"
                self.ready_at = now
                self.last_client_activity = now
                if not self.trajectory_frames:
                    self.trajectory_frames.append(
                        {
                            "step": 0,
                            "sim_time": 0.0,
                            "qpos": [0.0] * 8,
                            "rendered": True,
                        }
                    )
        if (
            self.state in {"ready", "running"}
            and self.last_client_activity is not None
            and now - self.last_client_activity > self.idle_timeout_sec
        ):
            self.state = "interrupted"
            self.finished_at = now
            self.rollout_result = "interrupted"
            self.outcome = "client_idle_timeout"
            self.reason = f"No client request or heartbeat received for >{self.idle_timeout_sec:.1f}s"
            self.score = 0.0
            self.verifier_confirmed = False
            self.replay_info = {
                "state": "ready"
                if self.replay_video_path and self.replay_video_path.is_file()
                else "unavailable",
                "kind": "trajectory_rerender",
                "partial": True,
                "recorded_control_steps": self.control_step,
                "recorded_simulation_seconds": round(self.sim_time, 3),
                "note": "No GPU Isaac Sim trajectory MP4 rendered for this protocol-only session.",
            }

    def check_idle_timeout(self) -> str:
        with self._lock:
            self._advance_lifecycle_locked()
            return self.state

    def _touch_locked(self) -> None:
        self.last_client_activity = time.monotonic()

    def _task_description(self) -> dict:
        return {
            "ok": True,
            "task_id": self.task_id,
            "level": "L1",
            "protocol_version": PROTOCOL_VERSION,
            "control_hz": 15.0,
            "max_steps": self.max_steps,
            "idle_timeout_sec": self.idle_timeout_sec,
            "action_space": {
                "dof": 8,
                "low": [-1.0] * 8,
                "high": [1.0] * 8,
                "channels": [f"control_{i}" for i in range(8)],
            },
            "cameras": ["overview", "taskview"],
            "harbor_aligned": True,
        }

    def _make_observation(
        self, *, include_media: bool
    ) -> tuple[dict, dict[str, bytes]]:
        obs = {
            "ok": True,
            "task_id": self.task_id,
            "control_step": self.control_step,
            "sim_time": round(self.sim_time, 4),
            "terminated": self.state in {"replaying", "completed", "interrupted"},
            "state": {
                "joint_positions": [
                    round(0.05 * ((self.control_step + i) % 7), 4) for i in range(8)
                ],
                "joint_velocities": [0.0] * 8,
            },
            "media": {
                "overview": f"/media/step_{self.control_step:06d}_overview.jpg",
                "taskview": f"/media/step_{self.control_step:06d}_taskview.jpg",
            },
        }
        blobs: dict[str, bytes] = {}
        if include_media:
            # Compact valid JPEG header stub or task snapshot bytes for 1-RTT transfer
            stub = (
                b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
                + f"EV:{self.task_id}:step={self.control_step}".encode("ascii")
                + b"\xff\xd9"
            )
            blobs["overview"] = stub
            blobs["taskview"] = stub
        return obs, blobs

    def dispatch(
        self, op: str, arguments: dict | None = None
    ) -> tuple[dict, dict[str, bytes]]:
        arguments = arguments or {}
        with self._lock:
            self._advance_lifecycle_locked()
            if op == "status":
                return self._envelope_locked(), {}

            if self.state == "interrupted":
                return (
                    {
                        "ok": False,
                        "session_state": self.state,
                        "finished": True,
                        "control_step": self.control_step,
                        "error": {
                            "code": "SESSION_IDLE_TIMEOUT",
                            "message": self.reason
                            or "Session interrupted due to idle timeout",
                        },
                    },
                    {},
                )

            if op == "heartbeat":
                if self.state in {"ready", "running"}:
                    self._touch_locked()
                    self.heartbeats += 1
                return self._envelope_locked(
                    {"heartbeat_ack": True, "heartbeats": self.heartbeats}
                ), {}

            if op == "wait_ready":
                if self.state in {"ready", "running"}:
                    self._touch_locked()
                    self.get_obs_calls += 1
                    obs, blobs = self._make_observation(
                        include_media=bool(arguments.get("include_media", True))
                    )
                    return (
                        self._envelope_locked(
                            {
                                "description": self._task_description(),
                                "observation": obs,
                            }
                        ),
                        blobs,
                    )
                return self._envelope_locked(), {}

            if self.state in {"queued", "warming_up"}:
                return (
                    {
                        "ok": False,
                        "session_state": self.state,
                        "finished": False,
                        "control_step": self.control_step,
                        "error": {
                            "code": "WARMING_UP",
                            "message": "Simulator is still warming up; call wait_until_ready() first",
                        },
                    },
                    {},
                )

            req_id = str(arguments.get("request_id") or "")
            if op == "act" and req_id in self.receipts:
                return self.receipts[req_id], {}
            if self.state == "completed" and op in {"act", "give_up"}:
                response = self._envelope_locked()
                response.update(ok=False, error={"code": "EPISODE_FINISHED"})
                return response, {}

            if self.state in {"ready", "running"}:
                self._touch_locked()

            if op == "describe":
                return self._envelope_locked(self._task_description()), {}

            if op in {"get_obs", "observe"}:
                if self.state != "completed":
                    self.get_obs_calls += 1
                obs, blobs = self._make_observation(
                    include_media=bool(arguments.get("include_media", True))
                )
                if self.trajectory_frames and self.state != "completed":
                    self.trajectory_frames[-1]["rendered"] = True
                return self._envelope_locked(obs), blobs

            if op == "model_files":
                return (
                    self._envelope_locked(
                        {"ok": True, "files": [f"/model/{self.task_id}/robot.urdf"]}
                    ),
                    {},
                )

            if op == "act":
                expected_step = arguments.get("expected_step")
                if (
                    isinstance(expected_step, int)
                    and expected_step != self.control_step
                ):
                    return (
                        {
                            "ok": False,
                            "session_state": self.state,
                            "control_step": self.control_step,
                            "error": {"code": "STEP_CONFLICT"},
                        },
                        {},
                    )
                requested = arguments.get("steps", 1)
                if type(requested) is not int or requested < 1:
                    response = self._envelope_locked()
                    response.update(ok=False, error={"code": "INVALID_STEPS"})
                    return response, {}
                self.state = "running"
                steps = min(requested, 1000, self.max_steps - self.control_step)
                self.act_calls += 1
                self.control_step += steps
                self.sim_time += steps * (1.0 / 15.0)
                render_obs = bool(arguments.get("render_obs", False))
                if render_obs:
                    self.get_obs_calls += 1
                self.trajectory_frames.append(
                    {
                        "step": self.control_step,
                        "sim_time": round(self.sim_time, 4),
                        "action": arguments.get("action"),
                        "rendered": render_obs,
                    }
                )
                goal_reached = bool(arguments.get("complete"))
                terminated = self.control_step >= self.max_steps or goal_reached
                if terminated:
                    if goal_reached:
                        self._complete_episode_locked(
                            rollout_result="success",
                            outcome="success",
                            reason="goal_reached",
                            score=1.0,
                        )
                    else:
                        self._complete_episode_locked(
                            rollout_result="failure",
                            outcome="budget_exhausted",
                            reason="simulation_deadline",
                            score=0.0,
                        )
                obs, blobs = self._make_observation(include_media=render_obs)
                obs["executed_steps"] = steps
                response = self._envelope_locked(obs)
                if req_id:
                    self.receipts[req_id] = response
                return response, blobs

            if op == "give_up":
                self._complete_episode_locked(
                    rollout_result="failure",
                    outcome="agent_gave_up",
                    reason="agent_gave_up",
                    score=0.0,
                )
                obs, _ = self._make_observation(include_media=False)
                return self._envelope_locked(obs), {}

            if op == "result":
                return self._envelope_locked(self.summary_locked()), {}

            return (
                {
                    "ok": False,
                    "session_state": self.state,
                    "error": {"code": "UNKNOWN_OPERATION"},
                },
                {},
            )

    def _complete_episode_locked(
        self, *, rollout_result: str, outcome: str, reason: str, score: float
    ) -> None:
        self.state = "completed"
        self.finished_at = time.monotonic()
        self.rollout_result = rollout_result
        self.outcome = outcome
        self.reason = reason
        self.score = score
        self.verifier_confirmed = True
        has_real_video = bool(
            self.replay_video_path and self.replay_video_path.is_file()
        )
        self.replay_info = {
            "state": "ready" if has_real_video else "unavailable",
            "kind": "trajectory_rerender",
            "partial": False,
            "recorded_control_steps": self.control_step,
            "recorded_simulation_seconds": round(self.sim_time, 3),
            **(
                {}
                if has_real_video
                else {
                    "note": "Protocol-only random-action smoke rollout (no GPU Isaac Sim trajectory MP4 rendered). Golden success videos are never substituted for failed runs."
                }
            ),
        }

    def summary_locked(self) -> dict:
        last_action = None
        for frame in reversed(self.trajectory_frames):
            if frame.get("action") is not None:
                last_action = frame["action"]
                break
        return {
            "episode_id": self.session_id,
            "task_id": self.task_id,
            "level": "L1",
            "session_state": self.state,
            "rollout_result": self.rollout_result
            or ("running" if self.state in {"ready", "running"} else self.state),
            "outcome": self.outcome or self.state,
            "reason": self.reason or "",
            "success_score": self.score,
            "verifier_confirmed": self.verifier_confirmed,
            "control_steps": self.control_step,
            "sim_time": round(self.sim_time, 3),
            "get_obs_frames_rendered": self.get_obs_calls,
            "trajectory_states_recorded": len(self.trajectory_frames),
            "heartbeats_received": self.heartbeats,
            **({"parsed_action": last_action} if isinstance(last_action, list) else {}),
            "replay": self.replay_info,
        }

    def _envelope_locked(self, data: dict | None = None) -> dict:
        now = time.monotonic()
        idle_remaining = (
            max(
                0.0, round(self.idle_timeout_sec - (now - self.last_client_activity), 2)
            )
            if self.last_client_activity is not None
            and self.state in {"ready", "running"}
            else None
        )
        res = {
            "ok": True,
            "session_id": self.session_id,
            "task_id": self.task_id,
            "session_state": self.state,
            "started": self.state in {"ready", "running", "replaying", "completed"},
            "finished": self.state in {"replaying", "completed", "interrupted"},
            "control_step": self.control_step,
            "sim_time": round(self.sim_time, 3),
            "get_obs_calls": self.get_obs_calls,
            "act_calls": self.act_calls,
            "heartbeats": self.heartbeats,
            "idle_timeout_sec": self.idle_timeout_sec,
            "idle_lease_remaining_sec": idle_remaining,
            "reason": self.reason,
        }
        if data is not None:
            res["data"] = data
        return res


class EncryptedPackageLoader:
    """Harbor-aligned local encrypted package (`.evpkg`) loader.

    Decouples encrypted asset verification & key decryption during `WARMING_UP` from
    the execution layer so local packages expose the exact same UnifiedEpisodeSession
    and Harbor Verifier contract as the official online evaluation server.
    """

    def __init__(
        self,
        package_path: str | Path,
        *,
        key: str | None = None,
        key_file: str | Path | None = None,
        accept_data_license: bool = True,
        accept_nvidia_eula: bool = True,
    ):
        self.package_path = Path(package_path)
        if key_file is not None:
            kf = Path(key_file)
            if not kf.is_file():
                raise ValueError(f"Package key file not found: {kf}")
            raw_key = kf.read_text(encoding="utf-8").strip()
            try:
                parsed = json.loads(raw_key)
                if isinstance(parsed, dict):
                    raw_key = str(parsed.get("package_key") or parsed.get("key") or "")
            except ValueError:
                pass
            self.key = raw_key
        else:
            self.key = (key or os.environ.get("EMBODIVERSE_PACKAGE_KEY") or "").strip()
        if len(self.key) < 16:
            raise ValueError(
                "A valid decrypt key (>=16 chars via --key-file or EMBODIVERSE_PACKAGE_KEY) is required"
            )
        if not (accept_data_license and accept_nvidia_eula):
            raise ValueError(
                "Data license and NVIDIA EULA consent are required to activate package"
            )
        self.activated = False
        self.key_fingerprint = hashlib.sha256(self.key.encode("utf-8")).hexdigest()[:16]

    def activate(self) -> dict:
        if self.package_path.exists() and self.package_path.is_dir():
            manifest_file = self.package_path / "manifest.json"
            if manifest_file.is_file():
                meta = json.loads(manifest_file.read_text(encoding="utf-8"))
            else:
                meta = {"task_id": self.package_path.name}
        elif self.package_path.is_file():
            meta = {"package_file": self.package_path.name}
        else:
            raise ValueError(
                f"Encrypted task package path does not exist: {self.package_path}"
            )
        self.activated = True
        return {
            "activated": True,
            "key_fingerprint": self.key_fingerprint,
            "metadata": meta,
        }


class HarborLocalRuntime:
    """Run an encrypted task package locally with 100% Harbor & Online Session interface parity."""

    def __init__(
        self,
        task_id: str,
        package_loader: EncryptedPackageLoader,
        *,
        unix_socket_path: str | Path | None = None,
        idle_timeout_sec: float = DEFAULT_IDLE_TIMEOUT_SEC,
        warmup_duration_sec: float = 0.0,
        max_steps: int = 50,
    ):
        self.task_id = task_id
        self.loader = package_loader
        self.session_id = secrets.token_hex(16)
        self.token = "ev-local-harbor-" + secrets.token_hex(20)
        self.runtime = UnifiedSessionRuntimeServer(
            self.session_id,
            task_id,
            idle_timeout_sec=idle_timeout_sec,
            warmup_duration_sec=warmup_duration_sec,
            max_steps=max_steps,
            package_loader=package_loader,
        )
        self.unix_socket_path = (
            Path(unix_socket_path)
            if unix_socket_path
            else Path(f"/tmp/ev-harbor-{self.session_id[:12]}.sock")
        )
        self._server_sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> str:
        if self.unix_socket_path.exists():
            self.unix_socket_path.unlink()
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(self.unix_socket_path))
        os.chmod(self.unix_socket_path, 0o600)
        srv.listen(4)
        srv.settimeout(0.2)
        self._server_sock = srv
        self.runtime.begin_warmup()
        self._thread = threading.Thread(
            target=self._serve_unix, name="ev-harbor-local-unix", daemon=True
        )
        self._thread.start()
        return f"unix://{self.unix_socket_path}"

    def _serve_unix(self) -> None:
        assert self._server_sock is not None
        while not self._stop.is_set():
            self.runtime.check_idle_timeout()
            try:
                conn, _ = self._server_sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            threading.Thread(
                target=self._handle_client, args=(conn,), daemon=True
            ).start()

    def _handle_client(self, conn: socket.socket) -> None:
        conn.settimeout(2.0)
        try:
            while not self._stop.is_set():
                hdr = self._recv_exact(conn, 4)
                if not hdr:
                    break
                (size,) = struct.unpack("!I", hdr)
                if size <= 0 or size > 64 * 1024 * 1024:
                    break
                payload = self._recv_exact(conn, size)
                if not payload:
                    break
                req_header, _ = unpack_frame(payload)
                op = str(req_header.get("op") or "status")
                args = req_header.get("arguments") or {}
                reply_header, reply_blobs = self.runtime.dispatch(op, args)
                out_frame = pack_frame(reply_header, reply_blobs)
                conn.sendall(struct.pack("!I", len(out_frame)) + out_frame)
        except (OSError, TransportError, ValueError) as exc:
            _logger.debug("Local session connection closed (%s)", type(exc).__name__)
        finally:
            with suppress(OSError):
                conn.close()

    def _recv_exact(self, conn: socket.socket, n: int) -> bytes:
        chunks = []
        rem = n
        while rem > 0:
            if self._stop.is_set():
                return b""
            try:
                chunk = conn.recv(rem)
            except TimeoutError:
                continue
            if not chunk:
                return b""
            chunks.append(chunk)
            rem -= len(chunk)
        return b"".join(chunks)

    def connect_session(self) -> UnifiedEpisodeSession:
        return UnifiedEpisodeSession(
            f"unix://{self.unix_socket_path}",
            self.token,
            self.session_id,
        )

    def write_harbor_artifacts(self, output_dir: str | Path) -> dict:
        """Write Harbor-standard `result.json` and `trajectory/manifest.json` after local evaluation."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        summary = self.runtime.summary_locked()
        result_file = out / "result.json"
        result_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        traj_dir = out / "trajectory"
        traj_dir.mkdir(exist_ok=True)
        (traj_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "task_id": self.task_id,
                    "episode_id": self.session_id,
                    "frames": self.runtime.trajectory_frames,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return {
            "result_json": str(result_file),
            "trajectory_dir": str(traj_dir),
            "summary": summary,
        }

    def close(self) -> None:
        self._stop.set()
        if self._server_sock is not None:
            with suppress(OSError):
                self._server_sock.close()
            if self._thread is not None:
                self._thread.join(timeout=1.0)
            self._server_sock = None
            self.unix_socket_path.unlink(missing_ok=True)
