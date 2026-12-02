"""
Tool registry: declare a tool once, get its API schema and its dispatcher.

    registry = Registry()

    @registry.tool
    def clock() -> str:
        '''Return the current time.'''

The decorator reads three things off the function, so nothing is written twice:
- name         <- the function name
- description  <- the docstring (the model reads this; write it for the model)
- input_schema <- the type hints; Annotated[str, "text"] adds a per-parameter description

`registry.schemas` goes to the API; `registry.run` is the ToolRunner the loop calls.
A tool returns a string. If it raises, `run` turns the exception into an error
result (is_error=True) the model can read and react to. It never crashes the loop.
"""

import inspect
from collections.abc import Callable
from typing import Annotated, Any, get_args, get_origin, get_type_hints

_JSON_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean"}


class Registry:
    """Holds every tool the model may call: schemas for the API, functions for dispatch."""

    def __init__(self) -> None:
        self._funcs: dict[str, Callable[..., str]] = {}
        self.schemas: list[dict[str, Any]] = []

    def tool(self, func: Callable[..., str]) -> Callable[..., str]:
        """Decorator: register `func` as a tool. Returns it unchanged, so it stays testable.

        Registration happens at IMPORT time, when Python evaluates the decorated `def`
        (`@registry.tool` means `f = registry.tool(f)`). So a tool module only
        contributes tools if something imports it (see __main__.py), and a bad tool
        (no docstring, duplicate name) fails at startup, not mid-conversation.
        """
        schema = _build_schema(func)
        if func.__name__ in self._funcs:
            raise ValueError(f"tool already registered: {func.__name__}")
        self._funcs[func.__name__] = func
        self.schemas.append(schema)
        return func

    def run(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
        """Dispatch one tool_use block. Returns (result_text, is_error)."""
        func = self._funcs.get(name)
        if func is None:
            known = ", ".join(self._funcs) or "(none)"
            return f"Unknown tool '{name}'. Available tools: {known}", True
        try:
            return str(func(**tool_input)), False
        except Exception as exc:  # errors are data: the model reads this and retries
            return f"{type(exc).__name__}: {exc}", True


def _build_schema(func: Callable[..., str]) -> dict[str, Any]:
    description = inspect.getdoc(func)
    if not description:
        raise ValueError(f"tool '{func.__name__}' needs a docstring: it is the model's description")

    hints = get_type_hints(func, include_extras=True)
    properties: dict[str, Any] = {}
    required: list[str] = []
    for name, param in inspect.signature(func).parameters.items():
        prop = _property_for(hints[name])
        properties[name] = prop
        if param.default is inspect.Parameter.empty:
            required.append(name)
        else:
            prop["default"] = param.default

    return {
        "name": func.__name__,
        "description": description,
        "input_schema": {"type": "object", "properties": properties, "required": required},
    }


def _property_for(hint: Any) -> dict[str, Any]:
    """Turn `Annotated[int, "what it is"]` (or plain `int`) into a JSON-schema property."""
    note = None
    if get_origin(hint) is Annotated:
        hint, *extras = get_args(hint)
        note = next((e for e in extras if isinstance(e, str)), None)
    if hint not in _JSON_TYPES:
        raise TypeError(f"unsupported tool parameter type: {hint!r}")
    prop: dict[str, Any] = {"type": _JSON_TYPES[hint]}
    if note:
        prop["description"] = note
    return prop
