"""
JSONL tracer: one line per model call, so a run can be replayed by reading it.

Never put credentials in a record. Records contain only what the model saw and
said, plus timing and token counts.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

TRACE_DIR = Path("traces")


class Tracer:
    def __init__(self, directory: Path = TRACE_DIR) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path = directory / f"{stamp}.jsonl"

    def write(self, record: dict[str, Any]) -> None:
        record = {"ts": datetime.now().isoformat(timespec="milliseconds"), **record}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


class NullTracer:
    """Used by tests and anywhere tracing is off."""

    path = None

    def write(self, record: dict[str, Any]) -> None:
        pass
