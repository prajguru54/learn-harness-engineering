"""
Phase 0.3 — connectivity and capability probe.

Runs three probes against the Elitea proxy and prints a table of what works.
Run with:  uv run python -m harness.ping
"""

from __future__ import annotations

import sys
import textwrap
import time
from dataclasses import dataclass, field
from typing import Any

import anthropic

from harness.client import MODEL, build_client


@dataclass
class ProbeResult:
    name: str
    ok: bool = False
    notes: list[str] = field(default_factory=list)
    error: str = ""


# ---------------------------------------------------------------------------
# Probes
# ---------------------------------------------------------------------------


def probe_plain(client: anthropic.Anthropic) -> ProbeResult:
    """Plain non-streaming call; checks stop_reason, content, and usage."""
    result = ProbeResult("plain call")
    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=64,
            messages=[{"role": "user", "content": "Reply with exactly: pong"}],
        )
        # Fields the loop depends on
        if resp.stop_reason:
            result.notes.append(f"stop_reason={resp.stop_reason!r}")
        else:
            result.notes.append("WARNING: stop_reason missing")

        if resp.content:
            text = resp.content[0].text if resp.content[0].type == "text" else ""
            result.notes.append(f"content={text[:40]!r}")
        else:
            result.notes.append("WARNING: content empty")

        if resp.usage:
            result.notes.append(
                f"usage: in={resp.usage.input_tokens} out={resp.usage.output_tokens}"
            )
        else:
            result.notes.append("WARNING: usage missing")

        result.ok = bool(resp.stop_reason and resp.content and resp.usage)
    except Exception as exc:
        result.ok = False
        result.error = str(exc)
    return result


def probe_tool_use(client: anthropic.Anthropic) -> ProbeResult:
    """Tool-use call; checks that the proxy forwards tool_use blocks with ids."""
    result = ProbeResult("tool use")

    echo_tool: dict[str, Any] = {
        "name": "echo",
        "description": "Echo the input string back.",
        "input_schema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    }

    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=128,
            tools=[echo_tool],
            messages=[
                {
                    "role": "user",
                    "content": "Call the echo tool with text='hello probe'.",
                }
            ],
        )

        tool_blocks = [b for b in resp.content if b.type == "tool_use"]
        if tool_blocks:
            tb = tool_blocks[0]
            result.notes.append(f"tool_use id={tb.id!r} name={tb.name!r}")
            result.notes.append(f"input={tb.input}")
            result.ok = bool(tb.id)
        else:
            # Model may reply without calling the tool; note it but don't fail hard
            text_blocks = [b for b in resp.content if b.type == "text"]
            result.notes.append(
                f"no tool_use block returned (stop_reason={resp.stop_reason!r})"
            )
            if text_blocks:
                result.notes.append(f"text reply: {text_blocks[0].text[:60]!r}")
            result.ok = False
    except Exception as exc:
        result.ok = False
        result.error = str(exc)
    return result


def probe_streaming(client: anthropic.Anthropic) -> ProbeResult:
    """Streaming call; checks that text_delta, usage arrive via the stream."""
    result = ProbeResult("streaming")
    chunks: list[str] = []
    saw_usage = False

    try:
        with client.messages.stream(
            model=MODEL,
            max_tokens=64,
            messages=[{"role": "user", "content": "Count to three."}],
        ) as stream:
            for text in stream.text_stream:
                chunks.append(text)

            final = stream.get_final_message()
            if final.usage:
                saw_usage = True
                result.notes.append(
                    f"usage: in={final.usage.input_tokens} out={final.usage.output_tokens}"
                )

        assembled = "".join(chunks)
        result.notes.append(f"streamed {len(chunks)} chunks, text={assembled[:40]!r}")
        result.notes.append(f"usage present={saw_usage}")
        result.ok = bool(chunks)
    except Exception as exc:
        result.ok = False
        result.error = str(exc)
    return result


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _print_table(results: list[ProbeResult]) -> None:
    col_w = 14
    print()
    print(f"{'Probe':<{col_w}}  {'OK?':<5}  Notes")
    print("-" * 80)
    for r in results:
        status = "YES" if r.ok else "NO "
        first_note = r.notes[0] if r.notes else (r.error or "")
        print(f"{r.name:<{col_w}}  {status:<5}  {first_note}")
        for note in r.notes[1:]:
            print(f"{'':>{col_w}}  {'':5}  {note}")
        if r.error:
            print(f"{'':>{col_w}}  {'':5}  ERROR: {r.error}")
    print()


def main() -> None:
    try:
        client = build_client()
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Probing {MODEL} via Elitea …")
    results = [
        probe_plain(client),
        probe_tool_use(client),
        probe_streaming(client),
    ]
    _print_table(results)

    all_ok = all(r.ok for r in results)
    if all_ok:
        print("All probes passed. Transport is ready for Phase 1.")
    else:
        failed = [r.name for r in results if not r.ok]
        print(f"Some probes failed: {failed}")
        print("Check the notes above before continuing to Phase 1.")
        sys.exit(1)


if __name__ == "__main__":
    main()
