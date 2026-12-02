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
A tool returns a string. If the input is invalid or the tool raises, `run` turns
that into an error result (is_error=True) the model can read and react to. It never
crashes the loop.
"""

import inspect
from collections.abc import Callable
from typing import Annotated, Any, get_args, get_origin, get_type_hints

_JSON_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean"}


class Registry:
    """Holds every tool the model may call: schemas for the API, functions for dispatch."""

    def __init__(self) -> None:
        self._funcs: dict[str, Callable[..., str]] = {}
        self._schema_by_name: dict[str, dict[str, Any]] = {}
        self.schemas: list[dict[str, Any]] = []

    @classmethod
    def merge(cls, *registries: "Registry") -> "Registry":
        """Combine several registries (one per tool module) into the one the loop uses."""
        merged = cls()
        for reg in registries:
            for schema in reg.schemas:
                merged._add(schema, reg._funcs[schema["name"]])
        return merged

    def _add(self, schema: dict[str, Any], func: Callable[..., str]) -> None:
        name = schema["name"]
        if name in self._funcs:
            raise ValueError(f"tool already registered: {name}")
        self._funcs[name] = func
        self._schema_by_name[name] = schema
        self.schemas.append(schema)

    def tool(self, func: Callable[..., str]) -> Callable[..., str]:
        """Decorator: register `func` as a tool. Returns it unchanged, so it stays testable.

        Registration happens at IMPORT time, when Python evaluates the decorated `def`
        (`@registry.tool` means `f = registry.tool(f)`). So a tool module only
        contributes tools if something imports it (see __main__.py), and a bad tool
        (no docstring, duplicate name) fails at startup, not mid-conversation.
        """
        self._add(_build_schema(func), func)
        return func

    def run(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
        """Dispatch one tool_use block. Returns (result_text, is_error)."""
        func = self._funcs.get(name)
        if func is None:
            known = ", ".join(self._funcs) or "(none)"
            return f"Unknown tool '{name}'. Available tools: {known}", True
        problem = _validate(self._schema_by_name[name], tool_input)
        if problem:
            return f"Invalid input for '{name}': {problem}", True
        try:
            return str(func(**tool_input)), False
        except Exception as exc:  # errors are data: the model reads this and retries
            return f"{type(exc).__name__}: {exc}", True


def _validate(schema: dict[str, Any], tool_input: Any) -> str | None:
    """Check model-written input against the schema. Return a fix-it message, or None if fine.

    The model, not a programmer, writes this input, so it can have wrong names, missing
    fields or wrong types. Saying exactly what is wrong (and what is allowed) lets it
    correct itself on the next call. A bare TypeError from `func(**input)` would not.
    """
    if not isinstance(tool_input, dict):
        return "input must be a JSON object"
    spec = schema["input_schema"]
    props = spec["properties"]
    missing = [name for name in spec["required"] if name not in tool_input]
    if missing:
        return f"missing required parameter(s): {', '.join(missing)}"
    unknown = [name for name in tool_input if name not in props]
    if unknown:
        return f"unknown parameter(s): {', '.join(unknown)}. Allowed: {', '.join(props) or '(none)'}"
    for name, value in tool_input.items():
        wanted = props[name]["type"]
        if not _matches_type(value, wanted):
            return f"parameter '{name}' must be {wanted}, got {type(value).__name__}: {value!r}"
    return None


def _matches_type(value: Any, json_type: str) -> bool:
    # bool is a subclass of int in Python, so exclude it explicitly for numbers.
    if json_type == "string":
        return isinstance(value, str)
    if json_type == "boolean":
        return isinstance(value, bool)
    if isinstance(value, bool):
        return False
    if json_type == "integer":
        return isinstance(value, int)
    return isinstance(value, (int, float))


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
