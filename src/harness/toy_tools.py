"""
Two toy tools so the loop has something to call.

Phase 2 replaces this with a proper registry and real file/search/shell tools.
The one rule worth learning here: a tool failure is returned to the model as an
error result (is_error=True), never raised. The model can then recover.
"""

import ast
import operator
from datetime import datetime
from typing import Any

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "calculator",
        "description": "Evaluate an arithmetic expression, e.g. '17*23'. Supports + - * / ** and parentheses.",
        "input_schema": {
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
        },
    },
    {
        "name": "clock",
        "description": "Return the current local date and time in ISO 8601 format.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _eval(node: ast.AST) -> float:
    # Walk the syntax tree instead of calling eval(): only numbers and the
    # operators above are allowed, so model-written input cannot run code.
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported expression")


def run_tool(name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
    """Run a tool. Returns (result_text, is_error)."""
    try:
        if name == "calculator":
            tree = ast.parse(tool_input["expression"], mode="eval")
            return str(_eval(tree.body)), False
        if name == "clock":
            return datetime.now().astimezone().isoformat(timespec="seconds"), False
        return f"unknown tool: {name}", True
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}", True
