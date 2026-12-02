"""
The model boundary: one function-like object the loop calls.

Why a boundary: the loop only needs "messages in, ModelReply out". Keeping the
SDK behind this seam means tests can script replies with no network, and later
phases (retries, caching, other providers) change only this file.

Content blocks are kept as plain dicts, exactly the shape the API wants back
when we append the assistant message to history.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from harness.client import MODEL

SYSTEM_PROMPT = (
    "You are a helpful assistant with access to tools. "
    "Use the tools when they help; never guess arithmetic or the current time."
)


@dataclass
class ModelReply:
    content: list[dict[str, Any]]
    stop_reason: str | None
    usage: dict[str, int] = field(default_factory=dict)
    # Raw material for the debug tracer. None for scripted test models.
    request: dict[str, Any] | None = None  # exact kwargs given to the SDK
    raw: dict[str, Any] | None = None  # the SDK's final message, model_dump()


class Model(Protocol):
    def __call__(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_text: Callable[[str], None],
    ) -> ModelReply: ...


class AnthropicModel:
    """Real model: streams one request and returns the assembled reply."""

    def __init__(
        self,
        client: anthropic.Anthropic,
        model: str = MODEL,
        max_tokens: int = 2048,
        system: str = SYSTEM_PROMPT,
    ) -> None:
        self.client = client
        self.model = model
        self.max_tokens = max_tokens
        self.system = system

    def __call__(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_text: Callable[[str], None],
    ) -> ModelReply:
        request = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self.system,
            "tools": tools,
            "messages": messages,
        }
        with self.client.messages.stream(**request) as stream:
            # Text is forwarded as it arrives; tool_use blocks are only
            # complete in the final message, which the SDK assembles for us.
            for chunk in stream.text_stream:
                on_text(chunk)
            final = stream.get_final_message()

        return ModelReply(
            content=[_block_to_dict(b) for b in final.content],
            stop_reason=final.stop_reason,
            usage={
                "input_tokens": final.usage.input_tokens,
                "output_tokens": final.usage.output_tokens,
            },
            request=request,
            raw=final.model_dump(mode="json"),
        )


def _block_to_dict(block: Any) -> dict[str, Any]:
    if block.type == "text":
        return {"type": "text", "text": block.text}
    if block.type == "tool_use":
        return {
            "type": "tool_use",
            "id": block.id,
            "name": block.name,
            "input": block.input,
        }
    return block.model_dump(exclude_none=True)
