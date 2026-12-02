"""
CLI entry point.

    uv run python -m harness "task"     one-shot (a session with a single turn)
    uv run python -m harness            interactive REPL
"""

import argparse
import logging
import os
import sys

from harness.client import build_client
from harness.model import AnthropicModel
from harness.repl import repl, run_one_turn
from harness.session import Session
# Importing a tool module is what registers its tools (decorators run at import).
# Every new tool module must be imported here, or the model will never see it.
from harness.tools import fs, shell, toy
from harness.tools.registry import Registry
from harness.trace import build_tracer


registry = Registry.merge(toy.registry, fs.registry, shell.registry)


def main() -> None:
    parser = argparse.ArgumentParser(prog="harness")
    parser.add_argument("task", nargs="?", help="run this one task and exit")
    parser.add_argument(
        "--max-turns",
        type=int,
        default=10,
        help="max model calls per user turn (default 10)",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=os.environ.get("HARNESS_LOG_LEVEL", "WARNING").upper(),
        format="%(levelname)s: %(message)s",
    )

    try:
        client = build_client()
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    tracer = build_tracer()
    session = Session(
        AnthropicModel(client),
        registry.schemas,
        registry.run,
        tracer=tracer,
        max_calls=args.max_turns,
    )
    print(f"[trace: {tracer.path or 'off'}]")

    if args.task:
        run_one_turn(session, args.task)
    else:
        repl(session)


if __name__ == "__main__":
    main()
