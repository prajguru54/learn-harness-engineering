"""
The two Phase 1 toy tools, now declared through the registry.

Compare with the old hand-written schema dicts and `if name == ...` chain:
the schema and dispatch now come from the function itself.
"""

import ast
import operator
from datetime import datetime
from typing import Annotated

from harness.tools.registry import Registry

# Module-level on purpose: the decorators below add to this one registry as soon as
# this module is imported. __main__.py imports it and passes `registry.schemas` (sent
# to the API) and `registry.run` (called by the loop) to the Session.
registry = Registry()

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


@registry.tool
def calculator(expression: Annotated[str, "Arithmetic such as '17*23'"]) -> str:
    """Evaluate an arithmetic expression. Supports + - * / ** and parentheses."""
    return str(_eval(ast.parse(expression, mode="eval").body))


@registry.tool
def clock() -> str:
    """Return the current local date and time in ISO 8601 format."""
    return datetime.now().astimezone().isoformat(timespec="seconds")
