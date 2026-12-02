"""
Tracers: JSONL records of what happened in a run, at a chosen level of detail.

    HARNESS_TRACE_LEVEL=off|info|debug    (default: info)
    HARNESS_TRACE_MAX_CHARS=500           (info only: longest string kept)

Files go to traces/<level>/<DD_Mon_YYYY_HH_MM_SS>.jsonl (Kolkata time), one JSON
object per line, appended as it happens, so an interrupted run still leaves a
valid file.

- debug: raw. Exact SDK request kwargs and the SDK's final message, every call.
  Big files, on purpose: nothing is left out.
- info: debug with parts left out, never reshaped. Same field names, plus a
  one-off run_start line, only the last two messages per call, long strings cut.

Tool results are never stored as a field of the call that triggered them. They
travel in the NEXT request's messages, which is where the protocol puts them.

Never put credentials in a record. The PAT lives in an HTTP header, not in the
request body we log.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from harness.model import ModelReply

logger = logging.getLogger(__name__)

TRACE_DIR = Path("traces")
TRACE_TZ = ZoneInfo("Asia/Kolkata")
FILENAME_FORMAT = "%d_%b_%Y_%H_%M_%S"  # 24-hour clock, e.g. 02_Dec_2026_09_03_55
LEVEL_ENV = "HARNESS_TRACE_LEVEL"
MAX_CHARS_ENV = "HARNESS_TRACE_MAX_CHARS"
DEFAULT_LEVEL = "info"
DEFAULT_MAX_CHARS = 500
INFO_TAIL_MESSAGES = 2  # last assistant tool_use + user tool_result = what is new


def _now() -> datetime:
    """Current time in Kolkata, regardless of the machine's timezone."""
    return datetime.now(TRACE_TZ)


class Tracer:
    """Base class and no-op tracer. Subclasses override the two hooks."""

    path: Path | None = None

    def record_call(
        self,
        turn: int,
        call: int,
        request: dict[str, Any],
        reply: ModelReply,
        latency_ms: int,
    ) -> None:
        """Called once per model call, right after the reply arrives."""

    def record_tool(
        self, turn: int, call: int, name: str, duration_ms: int, is_error: bool
    ) -> None:
        """Called once per tool the harness ran."""


class NullTracer(Tracer):
    """Used by tests and anywhere tracing is off."""


class FileTracer(Tracer):
    """Appends JSONL records to traces/<level>/<timestamp>.jsonl."""

    level: str

    def __init__(self, root: Path = TRACE_DIR) -> None:
        directory = root / self.level
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{_now().strftime(FILENAME_FORMAT)}.jsonl"
        logger.info("tracing level=%s path=%s", self.level, self.path)

    def _append(self, record: dict[str, Any]) -> None:
        record = {"ts": _now().isoformat(timespec="milliseconds"), **record}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


class DebugTracer(FileTracer):
    """Raw: the exact request and the SDK's own final message. No size limit."""

    level = "debug"

    def record_call(self, turn, call, request, reply, latency_ms) -> None:
        # Scripted test models have no raw message; fall back to what we kept.
        response = reply.raw or {
            "content": reply.content,
            "stop_reason": reply.stop_reason,
            "usage": reply.usage,
        }
        self._append(
            {
                "event": "model_call",
                "turn": turn,
                "call": call,
                "latency_ms": latency_ms,
                "request": request,
                "response": response,
            }
        )


class InfoTracer(FileTracer):
    """Debug with parts left out: header once, last two messages, cut strings."""

    level = "info"

    def __init__(self, root: Path = TRACE_DIR, max_chars: int = DEFAULT_MAX_CHARS) -> None:
        super().__init__(root)
        self.max_chars = max_chars
        self._header_written = False

    def record_call(self, turn, call, request, reply, latency_ms) -> None:
        if not self._header_written:
            self._write_header(request)
        messages = request["messages"]
        response: dict[str, Any] = {
            "stop_reason": reply.stop_reason,
            "content": self._shorten(reply.content),
            "usage": reply.usage,
        }
        raw = reply.raw or {}
        for key in ("id", "model"):
            if key in raw:
                response[key] = raw[key]
        self._append(
            {
                "event": "model_call",
                "turn": turn,
                "call": call,
                "latency_ms": latency_ms,
                "request": {
                    "messages_total": len(messages),
                    "messages_tail": self._shorten(messages[-INFO_TAIL_MESSAGES:]),
                },
                "response": response,
            }
        )

    def record_tool(self, turn, call, name, duration_ms, is_error) -> None:
        # Harness-made data (the API knows nothing about it), so it gets its own
        # event type and can't be mistaken for part of a request or response.
        self._append(
            {
                "event": "tool_exec",
                "turn": turn,
                "call": call,
                "name": name,
                "duration_ms": duration_ms,
                "is_error": is_error,
            }
        )

    def _write_header(self, request: dict[str, Any]) -> None:
        """Static request parts, written once instead of on every call."""
        self._header_written = True
        self._append(
            {
                "event": "run_start",
                "model": request.get("model"),
                "max_tokens": request.get("max_tokens"),
                "system": request.get("system"),
                "tools": [t["name"] for t in request.get("tools", [])],
            }
        )

    def _shorten(self, value: Any) -> Any:
        """Cut every long string in a nested structure; debug keeps the full text."""
        if isinstance(value, str) and len(value) > self.max_chars:
            cut = len(value) - self.max_chars
            return f"{value[: self.max_chars]}…[truncated {cut} chars]"
        if isinstance(value, list):
            return [self._shorten(v) for v in value]
        if isinstance(value, dict):
            return {k: self._shorten(v) for k, v in value.items()}
        return value


def build_tracer(root: Path = TRACE_DIR) -> Tracer:
    """Pick a tracer from HARNESS_TRACE_LEVEL. A bad value warns and uses info."""
    level = os.environ.get(LEVEL_ENV, DEFAULT_LEVEL).strip().lower()
    if level == "off":
        return NullTracer()
    if level == "debug":
        return DebugTracer(root)
    if level != "info":
        logger.warning("%s=%r is not off|info|debug; using info", LEVEL_ENV, level)
    try:
        max_chars = int(os.environ.get(MAX_CHARS_ENV, DEFAULT_MAX_CHARS))
    except ValueError:
        logger.warning("%s is not an integer; using %d", MAX_CHARS_ENV, DEFAULT_MAX_CHARS)
        max_chars = DEFAULT_MAX_CHARS
    return InfoTracer(root, max_chars)
