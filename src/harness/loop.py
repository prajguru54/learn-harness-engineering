"""
The control loop for ONE user turn.

    call model -> append assistant message -> stop_reason decides:
        end_turn  -> done
        tool_use  -> run every tool, append ONE user message of tool_results, repeat
        other     -> stop explicitly with a reason (never silently continue)

Protocol rules this file exists to respect:
- The assistant message is appended verbatim (tool_use blocks included).
- Every tool_use id gets a tool_result with the same id, all in one user message.
- A model-call cap stops runaway loops.

Terminology: a "turn" is one user message -> final reply. A "model call" is one
request inside it. `max_calls` caps model calls per turn.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from harness.model import Model, ModelReply
from harness.trace import NullTracer, Tracer

ToolRunner = Callable[[str, dict[str, Any]], tuple[str, bool]]


@dataclass
class TurnResult:
    text: str  # text of the final assistant reply ("" if none)
    stop: str  # "end_turn", "max_calls", "max_tokens", or "unexpected:<reason>"
    calls: int  # model calls used
    input_tokens: int
    output_tokens: int


def run_turn(
    model: Model,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    run_tool: ToolRunner,
    on_text: Callable[[str], None] = lambda _: None,
    tracer: Tracer | NullTracer | None = None,
    max_calls: int = 10,
    turn_index: int = 0,
) -> TurnResult:
    """Run the loop for one user turn. `messages` already ends with the user message.

    Mutates `messages` in place by appending the assistant/tool messages.
    """
    tracer = tracer or NullTracer()
    in_tok = out_tok = 0

    for call_no in range(1, max_calls + 1):
        started = time.perf_counter()
        reply = model(messages, tools, on_text)
        latency_ms = round((time.perf_counter() - started) * 1000)
        in_tok += reply.usage.get("input_tokens", 0)
        out_tok += reply.usage.get("output_tokens", 0)

        record: dict[str, Any] = {
            "turn": turn_index,
            "call": call_no,
            "request": {"messages": len(messages), "tools": [t["name"] for t in tools]},
            "stop_reason": reply.stop_reason,
            "content": reply.content,
            "usage": reply.usage,
            "latency_ms": latency_ms,
        }
        text = _text_of(reply)

        if reply.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": reply.content})
            at_cap = call_no == max_calls
            record["tool_results"] = _run_tools(reply, run_tool, messages, skip=at_cap)
            tracer.write(record)
            if at_cap:
                return TurnResult(text, "max_calls", call_no, in_tok, out_tok)
            continue

        # Any non-tool_use stop ends the turn. Drop tool_use blocks (a
        # max_tokens cut can leave a half-built one) so history stays valid.
        keep = [b for b in reply.content if b["type"] != "tool_use"]
        messages.append(
            {"role": "assistant", "content": keep or [{"type": "text", "text": "(no output)"}]}
        )
        tracer.write(record)
        stop = reply.stop_reason or "unknown"
        if stop != "end_turn":
            stop = stop if stop == "max_tokens" else f"unexpected:{stop}"
        return TurnResult(text, stop, call_no, in_tok, out_tok)

    # max_calls < 1: nothing was run.
    return TurnResult("", "max_calls", 0, 0, 0)


def _run_tools(
    reply: ModelReply,
    run_tool: ToolRunner,
    messages: list[dict[str, Any]],
    skip: bool,
) -> list[dict[str, Any]]:
    """Answer every tool_use block. If `skip`, answer with an error instead of running."""
    results: list[dict[str, Any]] = []
    for block in reply.content:
        if block["type"] != "tool_use":
            continue
        if skip:
            output, is_error = "Not run: turn limit reached.", True
        else:
            output, is_error = run_tool(block["name"], block["input"])
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": block["id"],
                "content": output,
                "is_error": is_error,
            }
        )
    messages.append({"role": "user", "content": results})
    return results


def _text_of(reply: ModelReply) -> str:
    return "".join(b["text"] for b in reply.content if b["type"] == "text")
