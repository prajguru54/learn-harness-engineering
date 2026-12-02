# Phase 2: tools

Status: **2.1 done**. 2.2 to 2.5 not started.

## 2.1 Registry and decorator

**Goal:** declare a tool once (a plain function) and derive both its API schema and its dispatch.
**Expected outcome:** the two toy tools run on the registry; the real model still calls them.

**Why it matters:** with hand-written schemas and an `if name == ...` chain, the schema and the code
drift apart. Rename a parameter in the function, forget the schema, and the model keeps sending the
old name, so every call fails. One source of truth removes that class of bug.

### How it works
```
@registry.tool                       registry.run(name, input)
def calculator(expression: str):     ├─ unknown name  -> (error text listing real tools, True)
    """docstring"""                  ├─ func(**input) -> (str(result), False)
        │                            └─ any exception -> ("Type: message", True)
        ▼
 name        <- function name
 description <- docstring
 input_schema<- type hints (Annotated[str, "..."] adds a parameter description)
```
`registry.schemas` goes to the API as `tools=`. `registry.run` is the same `ToolRunner` the loop
already took, so `loop.py` and `session.py` did not change.

### What changes
| File | Change |
|---|---|
| `src/harness/tools/registry.py` | New: `Registry`, `@tool`, schema builder |
| `src/harness/tools/toy.py` | New: `calculator`, `clock` re-declared with the decorator |
| `src/harness/toy_tools.py` | Removed |
| `src/harness/__main__.py`, `tests/test_loop.py` | Import from the registry |
| `tests/test_tools.py` | New: 8 registry tests |

### How to verify yourself
Run from the repo root. `ELITEA_PAT` must be in `.env` or exported.

**1. Offline tests**
```bash
uv run pytest -v
```
Expect: 19 passed (11 from Phase 1, 8 new). Phase 1 still works.

**2. Print the derived schemas**
```bash
uv run python -c "import json; from harness.tools.toy import registry; print(json.dumps(registry.schemas, indent=2))"
```
Expect: `calculator` with a required `expression` string carrying its description, and `clock` with empty properties.

**3. Real model still uses the tools**
```bash
uv run python -m harness "what is 17*23 and what time is it?"
```
Expect: 391 and the current time; footer says `2 model call(s)`.

**4. Unknown tool becomes data, not a crash**
```bash
uv run python -c "from harness.tools.toy import registry; print(registry.run('nope', {}))"
```
Expect: `("Unknown tool 'nope'. Available tools: calculator, clock", True)`.

**5. Break it: tool exception becomes an error result**
```bash
uv run python -c "from harness.tools.toy import registry; print(registry.run('calculator', {'expression': '__import__(1)'}))"
```
Expect: a tuple ending in `True` with `ValueError: unsupported expression`; no traceback.

### Read in this order
1. `src/harness/tools/registry.py`: `tool`, `run`, `_build_schema`.
2. `src/harness/tools/toy.py`: how little a tool declaration costs now.
3. `tests/test_tools.py`: each test pins one registry rule.

### Decisions and gaps
- Learning choice: only `str`, `int`, `float`, `bool` parameters. Lists and optionals come when a tool needs them.
- Type validation of model input is not done yet. Wrong argument names fail via `TypeError` (still an error result); wrong types are 2.5.
- Tools return `str`. Structured results are not needed yet.

### Check questions
1. Why does the decorator return the original function unchanged?
2. The model sends `{"expresion": "1+1"}` (typo). Trace what happens, and why the loop survives.
3. Why is the docstring a required part of the tool and not a comment?
