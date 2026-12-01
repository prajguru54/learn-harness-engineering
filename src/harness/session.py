"""
Session: owns the conversation across user turns.

The loop (loop.py) is one turn. The session is what makes follow-ups work:
`messages` persists, so turn 2 is sent with turn 1's full history.
"""

from collections.abc import Callable
from typing import Any

from harness.loop import ToolRunner, TurnResult, run_turn
from harness.model import Model
from harness.trace import NullTracer, Tracer


class Session:
    def __init__(
        self,
        model: Model,
        tools: list[dict[str, Any]],
        run_tool: ToolRunner,
        tracer: Tracer | NullTracer | None = None,
        max_calls: int = 10,
    ) -> None:
        self.model = model
        self.tools = tools
        self.run_tool = run_tool
        self.tracer = tracer or NullTracer()
        self.max_calls = max_calls
        self.messages: list[dict[str, Any]] = []
        self.turns = 0

    def send(
        self, user_text: str, on_text: Callable[[str], None] = lambda _: None
    ) -> TurnResult:
        # Snapshot so an interrupt can undo a half-finished turn. Stopping
        # between a tool_use and its tool_result would leave history the API
        # rejects, so we drop the whole turn and keep everything before it.
        checkpoint = len(self.messages)
        self.messages.append({"role": "user", "content": user_text})
        try:
            result = run_turn(
                self.model,
                self.messages,
                self.tools,
                self.run_tool,
                on_text=on_text,
                tracer=self.tracer,
                max_calls=self.max_calls,
                turn_index=self.turns,
            )
        except BaseException:
            del self.messages[checkpoint:]
            raise
        self.turns += 1
        return result

    def clear(self) -> None:
        self.messages.clear()
        self.turns = 0
