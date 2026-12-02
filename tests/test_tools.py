"""Registry tests: schema derivation and dispatch. No network."""

from typing import Annotated

import pytest

from harness.tools.registry import Registry
from harness.tools.toy import registry as toy


def greet(name: Annotated[str, "who to greet"], times: int = 1) -> str:
    """Say hello."""
    return " ".join(f"hi {name}" for _ in range(times))


def boom() -> str:
    """Always fails."""
    raise RuntimeError("kaput")


def no_docstring() -> str:
    return ""


def make() -> Registry:
    """A fresh registry holding `greet` and `boom`."""
    reg = Registry()
    reg.tool(greet)
    reg.tool(boom)
    return reg


def test_schema_is_derived_from_signature():
    schema = next(s for s in make().schemas if s["name"] == "greet")
    assert schema["description"] == "Say hello."
    assert schema["input_schema"] == {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "who to greet"},
            "times": {"type": "integer", "default": 1},
        },
        "required": ["name"],
    }


def test_dispatch_runs_function():
    assert make().run("greet", {"name": "Ada", "times": 2}) == ("hi Ada hi Ada", False)


def test_exception_becomes_error_result():
    text, is_error = make().run("boom", {})
    assert is_error and "RuntimeError: kaput" in text


def test_unknown_tool_lists_available_ones():
    text, is_error = make().run("nope", {})
    assert is_error and "greet" in text and "boom" in text


def test_bad_arguments_are_an_error_not_a_crash():
    _, is_error = make().run("greet", {"wrong": 1})
    assert is_error


def test_missing_docstring_is_rejected():
    with pytest.raises(ValueError):
        Registry().tool(no_docstring)


def test_duplicate_name_is_rejected():
    with pytest.raises(ValueError):
        make().tool(boom)


def test_toy_tools_migrated():
    assert [s["name"] for s in toy.schemas] == ["calculator", "clock"]
    assert toy.run("calculator", {"expression": "17*23"}) == ("391", False)
    assert toy.run("calculator", {"expression": "__import__('os')"})[1] is True
