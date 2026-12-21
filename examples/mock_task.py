"""CPU-only loopback service for the local SDK example and its tests."""

import json
import secrets
import threading
import zlib
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer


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
def mock_task_server():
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
                    "reset_control_steps": 0,
                    "action_control_steps": state["step"],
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
