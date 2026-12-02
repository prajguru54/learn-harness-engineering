"""
JSON tracer: one array entry per model call, so a run can be replayed by reading it.

The file is rewritten after every record, so it is always valid JSON, even if the
run is interrupted.

Never put credentials in a record. Records contain only what the model saw and
said, plus timing and token counts.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

TRACE_DIR = Path("traces")
TRACE_TZ = ZoneInfo("Asia/Kolkata")
FILENAME_FORMAT = "%d_%b_%Y_%H_%M_%S"  # 24-hour clock, e.g. 02_Dec_2026_09_03_55


def _now() -> datetime:
    """Current time in Kolkata, regardless of the machine's timezone."""
    return datetime.now(TRACE_TZ)


class Tracer:
    def __init__(self, directory: Path = TRACE_DIR) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{_now().strftime(FILENAME_FORMAT)}.json"
        self._records: list[dict[str, Any]] = []

    def write(self, record: dict[str, Any]) -> None:
        record = {"ts": _now().isoformat(timespec="milliseconds"), **record}
        self._records.append(record)
        with self.path.open("w", encoding="utf-8") as f:
            json.dump(self._records, f, ensure_ascii=False, indent=2)


class NullTracer:
    """Used by tests and anywhere tracing is off."""

    path = None

    def write(self, record: dict[str, Any]) -> None:
        pass
