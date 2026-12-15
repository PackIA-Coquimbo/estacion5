import json
import re
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any


COMMUNICATION_LOG_LIMIT = 5
MAX_JSON_LOG_BYTES = 64 * 1024
_INGEST_PATH = re.compile(r"/api/v1/ingest/(e[1-4]|e6)(/imagen|/error)?$")
_communication_logs: deque[dict[str, Any]] = deque(
    maxlen=COMMUNICATION_LOG_LIMIT
)


def recent_communication_logs(limit: int) -> list[dict[str, Any]]:
    return list(_communication_logs)[:limit]


class CommunicationLogMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        match = _INGEST_PATH.fullmatch(scope["path"])
        if not match:
            await self.app(scope, receive, send)
            return

        station = match.group(1).upper()
        is_image_upload = match.group(2) == "/imagen"
        headers = dict(scope.get("headers", []))
        content_type = headers.get(b"content-type", b"").decode(
            "latin-1"
        ).split(";", maxsplit=1)[0]
        capture_json = (
            not is_image_upload and content_type == "application/json"
        )
        body_chunks = []
        body_size = 0
        body_truncated = False
        response_status = 500
        started = time.perf_counter()

        async def receive_with_capture():
            nonlocal body_size, body_truncated
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                body_size += len(chunk)
                if capture_json and not body_truncated:
                    if body_size <= MAX_JSON_LOG_BYTES:
                        body_chunks.append(chunk)
                    else:
                        body_chunks.clear()
                        body_truncated = True
            return message

        async def send_with_status(message):
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive_with_capture, send_with_status)
        finally:
            payload = None
            if capture_json and not body_truncated and body_chunks:
                try:
                    payload = json.loads(b"".join(body_chunks))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    payload = None

            _communication_logs.appendleft(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "station": station,
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": response_status,
                    "duration_ms": round(
                        (time.perf_counter() - started) * 1000, 2
                    ),
                    "content_type": content_type or None,
                    "body_bytes": body_size,
                    "body_truncated": body_truncated,
                    "payload": payload,
                }
            )
