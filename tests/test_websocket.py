"""Stdlib-only regression tests for WebSocket handshake and RFC 6455 framing."""

from __future__ import annotations

import base64
import hashlib
import logging
import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from embodiverse_client.client import TransportError
from embodiverse_client.session import (
    SessionSocketTransport,
    _WebSocketStream,
    pack_frame,
    unpack_frame,
)

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
TEST_TOKEN = "t" * 40


def _build_ws_frame(
    opcode: int,
    payload: bytes = b"",
    *,
    fin: bool = True,
    rsv: int = 0,
    mask_key: bytes | None = None,
) -> bytes:
    b1 = (0x80 if fin else 0x00) | (rsv & 0x70) | (opcode & 0x0F)
    mask_bit = 0x80 if mask_key is not None else 0x00
    length = len(payload)
    if length < 126:
        header = struct.pack("!BB", b1, mask_bit | length)
    elif length < 65536:
        header = struct.pack("!BBH", b1, mask_bit | 126, length)
    else:
        header = struct.pack("!BBQ", b1, mask_bit | 127, length)
    if mask_key is not None:
        masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        return header + mask_key + masked
    return header + payload


def _read_exact(sock: socket.socket, n: int) -> bytes:
    chunks = []
    remaining = n
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise EOFError("socket closed")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _read_client_frame(sock: socket.socket) -> tuple[int, bytes]:
    b1, b2 = struct.unpack("!BB", _read_exact(sock, 2))
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", _read_exact(sock, 2))
    elif length == 127:
        (length,) = struct.unpack("!Q", _read_exact(sock, 8))
    mask_key = _read_exact(sock, 4) if masked else b""
    data = _read_exact(sock, length) if length else b""
    if masked:
        data = bytes(b ^ mask_key[i & 3] for i, b in enumerate(data))
    return opcode, data


def _read_handshake_request(conn: socket.socket) -> tuple[str, dict[str, str]]:
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            raise EOFError("closed before handshake end")
        buf += chunk
    lines = buf.split(b"\r\n\r\n", 1)[0].decode("latin1").split("\r\n")
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return lines[0], headers


def _accept_token(ws_key: str) -> str:
    digest = hashlib.sha1((ws_key + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def _handshake_101(
    ws_key: str,
    *,
    accept: str | None = None,
    upgrade: str | None = "websocket",
    connection: str | None = "Upgrade",
    extra_headers: list[str] | None = None,
) -> bytes:
    accept_val = _accept_token(ws_key) if accept is None else accept
    lines = ["HTTP/1.1 101 Switching Protocols"]
    if upgrade is not None:
        lines.append(f"Upgrade: {upgrade}")
    if connection is not None:
        lines.append(f"Connection: {connection}")
    lines.append(f"Sec-WebSocket-Accept: {accept_val}")
    if extra_headers:
        lines.extend(extra_headers)
    return ("\r\n".join(lines) + "\r\n\r\n").encode("ascii")


@contextmanager
def _ws_server(handler):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    srv.settimeout(5.0)
    port = srv.getsockname()[1]

    def _serve() -> None:
        conn, _ = srv.accept()
        with conn:
            conn.settimeout(5.0)
            handler(conn)

    with ThreadPoolExecutor(max_workers=1) as pool, srv:
        server = pool.submit(_serve)
        yield port
        server.result(timeout=5.0)


def test_session_frame_round_trip():
    payload = {"front": b"rgb", "wrist": b"", "depth": b"\x00\x01"}
    assert unpack_frame(pack_frame({"ok": True}, payload)) == ({"ok": True}, payload)


@pytest.mark.parametrize("header, blobs", [([], {}), ({}, {1: b""}), ({}, {"a": 10})])
def test_bad_frame_argument_types(header, blobs):
    with pytest.raises(TypeError):
        pack_frame(header, blobs)


@pytest.mark.parametrize(
    "header",
    [
        b"{",
        b'{"blob_manifest":{}}',
        b'{"blob_manifest":[null]}',
        b'{"blob_manifest":[{"name":"a","offset":0}]}',
        b'{"blob_manifest":[{"name":"a","offset":0,"size":true}]}',
        b'{"blob_manifest":[{"name":"a","offset":1,"size":1}]}',
        b'{"blob_manifest":[{"name":"a","offset":0,"size":0},{"name":"a","offset":0,"size":0}]}',
    ],
)
def test_malformed_session_frame_reports_transport_error(header):
    with pytest.raises(TransportError):
        unpack_frame(struct.pack("!I", len(header)) + header)


def test_websocket_initial_buffer_consumed_without_socket_read():
    server_sock, client_sock = socket.socketpair()
    try:
        server_sock.settimeout(2.0)
        client_sock.settimeout(0.2)
        initial = _build_ws_frame(0x9, b"boot") + _build_ws_frame(0x2, b"payload")
        stream = _WebSocketStream(
            client_sock, mask_outgoing=True, initial_buffer=initial
        )
        # Peer writes nothing; both frames must be served strictly from initial_buffer.
        assert stream.recv_binary() == b"payload"
        pong_op, pong_data = _read_client_frame(server_sock)
        assert pong_op == 0xA
        assert pong_data == b"boot"
    finally:
        server_sock.close()
        client_sock.close()


def test_websocket_handshake_preserves_coalesced_bytes():
    seen_pongs: list[bytes] = []

    def handler(conn: socket.socket) -> None:
        _, headers = _read_handshake_request(conn)
        ping_frame = _build_ws_frame(0x9, b"hi")
        conn.sendall(_handshake_101(headers["sec-websocket-key"]) + ping_frame)

        req_payload = None
        while req_payload is None or not seen_pongs:
            opcode, data = _read_client_frame(conn)
            if opcode == 0xA:
                seen_pongs.append(data)
            elif opcode == 0x2:
                req_payload = data
                req_hdr, _ = unpack_frame(data)
                reply = pack_frame({"ok": True, "echo_op": req_hdr["op"]})
                conn.sendall(_build_ws_frame(0x2, reply))

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"ws://127.0.0.1:{port}", TEST_TOKEN, session_id="sub-coalesce", timeout=5.0
        )
        try:
            assert tx.connect() == "websocket"
            reply, blobs = tx.call("status")
            assert reply["echo_op"] == "status"
            assert blobs == {}
        finally:
            tx.close()
    assert seen_pongs == [b"hi"]


def test_websocket_handshake_handles_split_crlf():
    def handler(conn: socket.socket) -> None:
        _, headers = _read_handshake_request(conn)
        raw = _handshake_101(headers["sec-websocket-key"])
        conn.sendall(raw[:-2])
        time.sleep(0.02)
        conn.sendall(raw[-2:])

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"ws://127.0.0.1:{port}", TEST_TOKEN, session_id="sub-split", timeout=5.0
        )
        try:
            assert tx.connect() == "websocket"
        finally:
            tx.close()


def test_websocket_reassembles_fragmented_binary_with_interleaved_ping():
    seen_pongs: list[bytes] = []
    expected_blob = b"\xff\xd8\xff\xe0TESTBLOB\xff\xd9"

    def handler(conn: socket.socket) -> None:
        _, headers = _read_handshake_request(conn)
        conn.sendall(_handshake_101(headers["sec-websocket-key"]))
        opcode, req_raw = _read_client_frame(conn)
        assert opcode == 0x2
        req_hdr, _ = unpack_frame(req_raw)
        full_reply = pack_frame(
            {"ok": True, "op": req_hdr["op"], "control_step": 3},
            {"overview": expected_blob},
        )
        cut1 = len(full_reply) // 3
        cut2 = (2 * len(full_reply)) // 3
        conn.sendall(_build_ws_frame(0x2, full_reply[:cut1], fin=False))
        conn.sendall(_build_ws_frame(0x9, b"mid-ping", fin=True))
        conn.sendall(_build_ws_frame(0x0, full_reply[cut1:cut2], fin=False))
        conn.sendall(_build_ws_frame(0x0, full_reply[cut2:], fin=True))

        pong_op, pong_data = _read_client_frame(conn)
        assert pong_op == 0xA
        seen_pongs.append(pong_data)

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"ws://127.0.0.1:{port}", TEST_TOKEN, session_id="sub-frag", timeout=5.0
        )
        try:
            assert tx.connect() == "websocket"
            reply, blobs = tx.call("get_obs")
            assert reply["control_step"] == 3
            assert blobs == {"overview": expected_blob}
        finally:
            tx.close()
    assert seen_pongs == [b"mid-ping"]


@pytest.mark.parametrize(
    ("frames", "match"),
    [
        ([_build_ws_frame(0x1, b"hello")], "Unsupported WebSocket opcode"),
        ([_build_ws_frame(0xB, b"")], "Unsupported WebSocket opcode"),
        ([_build_ws_frame(0x2, b"x", rsv=0x40)], "RSV"),
        ([_build_ws_frame(0x0, b"orphan")], "continuation"),
        (
            [
                _build_ws_frame(0x2, b"part1", fin=False),
                _build_ws_frame(0x2, b"nested", fin=True),
            ],
            "fragmented",
        ),
        ([_build_ws_frame(0x2, b"secret", mask_key=b"\x01\x02\x03\x04")], "masked"),
        ([_build_ws_frame(0x9, b"p", fin=False)], "Fragmented WebSocket control"),
        ([_build_ws_frame(0x9, b"x" * 126, fin=True)], "exceeds 125 bytes"),
        (
            [struct.pack("!BBQ", 0x82, 127, 1 << 63)],
            "Invalid 64-bit WebSocket frame length",
        ),
    ],
)
def test_websocket_rejects_protocol_violations(frames, match):
    server_sock, client_sock = socket.socketpair()
    try:
        server_sock.settimeout(2.0)
        client_sock.settimeout(2.0)
        stream = _WebSocketStream(client_sock, mask_outgoing=True)
        for frame in frames:
            server_sock.sendall(frame)
        with pytest.raises(TransportError, match=match):
            stream.recv_binary()
    finally:
        server_sock.close()
        client_sock.close()


def test_websocket_server_mode_requires_masked_client_frames():
    server_sock, client_sock = socket.socketpair()
    try:
        server_sock.settimeout(2.0)
        client_sock.settimeout(2.0)
        server_stream = _WebSocketStream(server_sock, mask_outgoing=False)
        client_sock.sendall(
            _build_ws_frame(0x2, b"masked", mask_key=b"\x11\x22\x33\x44")
        )
        assert server_stream.recv_binary() == b"masked"

        client_sock.sendall(_build_ws_frame(0x2, b"unmasked"))
        with pytest.raises(TransportError, match="unmasked"):
            server_stream.recv_binary()
    finally:
        server_sock.close()
        client_sock.close()


def test_websocket_close_frame_echoes_once_and_filters_reserved_code():
    server_sock, client_sock = socket.socketpair()
    try:
        server_sock.settimeout(2.0)
        client_sock.settimeout(2.0)
        stream = _WebSocketStream(client_sock, mask_outgoing=True)
        close_payload = struct.pack("!H", 1000) + b"normal"
        server_sock.sendall(_build_ws_frame(0x8, close_payload))
        with pytest.raises(TransportError, match="closed by peer"):
            stream.recv_binary()
        opcode, echoed = _read_client_frame(server_sock)
        assert opcode == 0x8
        assert echoed == struct.pack("!H", 1000)
        # Calling close() afterwards must not send a second CLOSE frame.
        stream.close()
        assert server_sock.recv(16) == b""
    finally:
        server_sock.close()
        client_sock.close()

    # Reserved wire close code (1005) must not be echoed back.
    server_sock, client_sock = socket.socketpair()
    try:
        server_sock.settimeout(2.0)
        client_sock.settimeout(2.0)
        stream = _WebSocketStream(client_sock, mask_outgoing=True)
        server_sock.sendall(_build_ws_frame(0x8, struct.pack("!H", 1005)))
        with pytest.raises(TransportError, match="closed by peer"):
            stream.recv_binary()
        opcode, echoed = _read_client_frame(server_sock)
        assert opcode == 0x8
        assert echoed == b""
    finally:
        server_sock.close()
        client_sock.close()


def test_websocket_fragmented_message_rejects_before_reading_payload(monkeypatch):
    monkeypatch.setattr(_WebSocketStream, "MAX_MESSAGE_BYTES", 16)
    server_sock, client_sock = socket.socketpair()
    try:
        server_sock.settimeout(2.0)
        client_sock.settimeout(0.5)
        stream = _WebSocketStream(client_sock, mask_outgoing=True)
        server_sock.sendall(_build_ws_frame(0x2, b"a" * 10, fin=False))
        # Send ONLY the 2-byte continuation header claiming 10 more bytes (20 > 16)
        # without sending the payload; recv_binary must fail immediately.
        server_sock.sendall(struct.pack("!BB", 0x80 | 0x0, 10))
        with pytest.raises(TransportError, match="WebSocket message exceeds 16 bytes"):
            stream.recv_binary()
    finally:
        server_sock.close()
        client_sock.close()


def test_websocket_handshake_preserves_base_path_prefix():
    captured: dict[str, object] = {}

    def handler(conn: socket.socket) -> None:
        req_line, headers = _read_handshake_request(conn)
        captured["req_line"] = req_line
        captured["headers"] = headers
        conn.sendall(_handshake_101(headers["sec-websocket-key"]))
        opcode, req_raw = _read_client_frame(conn)
        assert opcode == 0x2
        req_hdr, _ = unpack_frame(req_raw)
        reply = pack_frame({"ok": True, "op": req_hdr["op"]})
        conn.sendall(_build_ws_frame(0x2, reply))

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"ws://127.0.0.1:{port}/proxy/embodiverse/",
            TEST_TOKEN,
            session_id="sub-prefix",
            timeout=5.0,
        )
        try:
            assert tx.connect() == "websocket"
            reply, _ = tx.call("status")
            assert reply["ok"] is True
        finally:
            tx.close()

    assert (
        captured["req_line"]
        == "GET /proxy/embodiverse/v1/submissions/sub-prefix/session/ws HTTP/1.1"
    )
    assert captured["headers"]["host"] == f"127.0.0.1:{port}"


@pytest.mark.parametrize(
    ("url", "expected_address", "expected_host", "expected_path"),
    [
        (
            "ws://[::1]:8879/base",
            ("::1", 8879),
            "[::1]:8879",
            "/base/v1/submissions/sub-host/session/ws",
        ),
        (
            "ws://[::1]:80",
            ("::1", 80),
            "[::1]",
            "/v1/submissions/sub-host/session/ws",
        ),
    ],
)
def test_websocket_handshake_host_formatting(
    monkeypatch, url, expected_address, expected_host, expected_path
):
    captured: dict[str, object] = {}

    def responder(sock):
        with sock:
            req_line, headers = _read_handshake_request(sock)
            captured["req_line"] = req_line
            captured["headers"] = headers
            sock.sendall(_handshake_101(headers["sec-websocket-key"]))

    def fake_create_connection(address, timeout=None):
        captured["address"] = address
        server_sock, client_sock = socket.socketpair()
        server_sock.settimeout(2.0)
        replies.append(pool.submit(responder, server_sock))
        return client_sock

    replies = []
    monkeypatch.setattr(socket, "create_connection", fake_create_connection)
    with ThreadPoolExecutor(max_workers=1) as pool:
        tx = SessionSocketTransport(url, TEST_TOKEN, session_id="sub-host", timeout=5.0)
        try:
            assert tx.connect() == "websocket"
        finally:
            tx.close()
        for reply in replies:
            reply.result(timeout=2.0)
    assert captured["address"] == expected_address
    assert captured["headers"]["host"] == expected_host
    assert captured["req_line"] == f"GET {expected_path} HTTP/1.1"


@pytest.mark.parametrize(
    ("response_fn", "match"),
    [
        (
            lambda k: _handshake_101(k, accept=_accept_token(k).swapcase()),
            "Invalid Sec-WebSocket-Accept",
        ),
        (
            lambda k: _handshake_101(
                k, extra_headers=[f"Sec-WebSocket-Accept: {_accept_token(k)}"]
            ),
            "Invalid Sec-WebSocket-Accept",
        ),
        (lambda k: _handshake_101(k, upgrade=None), "Upgrade header"),
        (lambda k: _handshake_101(k, connection="keep-alive"), "Connection: Upgrade"),
        (
            lambda k: _handshake_101(
                k, extra_headers=["Sec-WebSocket-Extensions: permessage-deflate"]
            ),
            "Sec-WebSocket-Extensions",
        ),
        (
            lambda k: _handshake_101(k, extra_headers=["Sec-WebSocket-Protocol: chat"]),
            "Sec-WebSocket-Protocol",
        ),
        (
            lambda _: b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n",
            "WebSocket upgrade not active",
        ),
        (lambda _: b"X" * 20000, "Oversized WebSocket handshake"),
        (lambda _: b"", "Connection closed during WebSocket handshake"),
    ],
)
def test_websocket_handshake_rejects_invalid_responses(response_fn, match):
    def handler(conn: socket.socket) -> None:
        _, headers = _read_handshake_request(conn)
        payload = response_fn(headers["sec-websocket-key"])
        if payload:
            conn.sendall(payload)

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"ws://127.0.0.1:{port}",
            TEST_TOKEN,
            session_id="sub-bad-hs",
            timeout=5.0,
        )
        with pytest.raises(TransportError, match=match):
            tx.connect()


def test_websocket_auto_mode_falls_back_to_http_on_non_101_and_logs(caplog):
    def handler(conn: socket.socket) -> None:
        _read_handshake_request(conn)
        conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"http://127.0.0.1:{port}", TEST_TOKEN, session_id="sub-auto", timeout=5.0
        )
        with caplog.at_level(logging.WARNING, logger="embodiverse_client.session"):
            assert tx.connect() == "http"
        assert "falling back to HTTP" in caplog.text


def test_websocket_handshake_enforces_deadline():
    release = threading.Event()

    def handler(conn: socket.socket) -> None:
        _read_handshake_request(conn)
        # Drip 1 byte repeatedly without completing headers; deadline must bound wait.
        while not release.is_set():
            try:
                conn.sendall(b"X")
            except OSError:
                break
            release.wait(0.05)

    with _ws_server(handler) as port:
        tx = SessionSocketTransport(
            f"ws://127.0.0.1:{port}", TEST_TOKEN, session_id="sub-slow", timeout=0.25
        )
        t0 = time.monotonic()
        try:
            with pytest.raises(TransportError, match="timed out"):
                tx.connect()
            assert time.monotonic() - t0 < 1.5
        finally:
            release.set()
