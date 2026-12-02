# Phase 2: tools

Status: **2.1 to 2.5 done**. Sections 2.2 to 2.5 are at the end of this file.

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

---

## 2.2 to 2.5: the real tools

**Goal:** the agent can explore, change and test code inside `workspace/`, and recovers from its own bad calls.
**Expected outcome:** `uv run python -m harness "add a docstring to every function in workspace/utils.py"` lists, reads and edits the file and a diff shows up in the tool result (visible in the trace).

**Why it matters:** `edit_file` is called with an `old_string` that appears in 3 places. If the tool guessed, it would edit the wrong one. If it raised an uncaught exception, the run would crash. Returning "matches 3 places, add more context" as an error result lets the model repair its own call. Names, descriptions and error messages are the model's UI.

### How it works
```
model: tool_use edit_file{path, old_string, new_string}
  └─ registry.run
       ├─ _validate: missing / unknown / wrong-type parameter -> error text, function not called
       ├─ resolve_path: outside workspace -> PermissionError -> error text
       ├─ edit_file: 0 matches / >1 matches -> ValueError -> error text (file untouched)
       └─ exactly 1 match -> write, return unified diff
model sees the text either way (is_error tells it which) and decides the next call
```

### What changes
| File | Change |
|---|---|
| `src/harness/tools/fs.py` | New: `list_dir`, `read_file`, `grep`, `write_file`, `edit_file`, path check |
| `src/harness/tools/shell.py` | New: `bash` with timeout and output cap |
| `src/harness/tools/registry.py` | Input validation before dispatch; `Registry.merge` |
| `src/harness/__main__.py` | Merges the toy, fs and shell registries |
| `tests/test_fs_tools.py` | New: 22 tests on a temp workspace |
| `workspace/utils.py` | Demo file (gitignored) |

### How to verify yourself
Run from the repo root. `ELITEA_PAT` must be in `.env` or exported. I ran steps 1 to 4 myself, not the REPL variants.

**1. Offline tests**
```bash
uv run pytest -v
```
Expect: 41 passed. Phase 1 and 2.1 still work.

**2. Create the demo file**
```bash
printf 'def add(a, b):\n    return a + b\n\n\ndef greet(name):\n    return "hello " + name\n' > workspace/utils.py
```
Expect: no output.

**3. The main task**
```bash
uv run python -m harness "add a docstring to every function in workspace/utils.py"
```
Expect: a short summary; no crash.
```bash
cat workspace/utils.py
```
Expect: each function has a docstring.
```bash
f=$(ls -t traces/info/*.jsonl | head -1); grep -o '"name": "[a-z_]*"' $f | sort | uniq -c
```
Expect: calls to `list_dir` and/or `read_file`, then `edit_file`. The first call may use the wrong path and get an error first; that is fine.

**4. Break it: ambiguous edit**
```bash
printf 'x = 1\nx = 1\n' > workspace/dup.py
```
```bash
uv run python -m harness "Call edit_file on dup.py with old_string exactly 'x = 1' and new_string 'x = 2' as your very first edit attempt, then fix whatever goes wrong so only the second line changes."
```
```bash
cat workspace/dup.py
```
Expect: `x = 1` then `x = 2`.
```bash
f=$(ls -t traces/info/*.jsonl | head -1); grep -o 'matches 2 places[^"]*' $f
```
Expect: `matches 2 places; add surrounding lines so it matches exactly one`.

**5. Path escape is refused**
```bash
uv run python -c "from harness.tools.fs import registry; print(registry.run('read_file', {'path': '../pyproject.toml'}))"
```
Expect: a tuple ending in `True` with `outside the workspace`.

**6. Validation error names the fix**
```bash
uv run python -c "from harness.tools.fs import registry; print(registry.run('read_file', {'path': 'a', 'start_line': '3'}))"
```
Expect: `Invalid input for 'read_file': parameter 'start_line' must be integer, got str: '3'` and `True`.

**7. Shell timeout and cap**
```bash
uv run python -c "from harness.tools.shell import registry; print(registry.run('bash', {'command': 'sleep 5', 'timeout': 1}))"
```
Expect: `TimeoutError: command killed after 1s` and `True`.

**8. Shell is NOT confined (read this)**
```bash
uv run python -c "from harness.tools.shell import registry; print(registry.run('bash', {'command': 'ls ..'}))"
```
Expect: a listing of the repo root. That proves `cwd=workspace` is not a sandbox; Phase 5 fixes it.

### Read in this order
1. `src/harness/tools/fs.py`: `resolve_path`, then `edit_file` (the 0/1/many check), then `read_file`.
2. `src/harness/tools/registry.py`: `_validate`, called from `run`.
3. `src/harness/tools/shell.py`: how the timeout and cap protect the loop.
4. `tests/test_fs_tools.py`: one test per rule; the `workspace` fixture shows the temp-dir trick.

### Decisions and gaps
- Only `str`/`int`/`float`/`bool` parameters, so `read_file` uses `end_line=0` for "to the end" instead of an optional.
- `bash` is unconfined and `resolve_path` is a minimal guard (Phase 5). No output cap on `read_file` yet (Phase 3.2).
- `write_file` overwrites without asking; approvals are Phase 5.
- Non-zero shell exit is data, not an error; a timeout is an error.

### Check questions (2.2 to 2.5)
1. Why does `edit_file` refuse when `old_string` matches twice, instead of replacing the first one?
2. A test run exits with code 1. Why does `bash` return that as a normal result and not `is_error`?
3. `resolve_path` calls `.resolve()` before checking the root. What attack would a plain string-prefix check miss?

## Trace levels

Set `HARNESS_TRACE_LEVEL` to `off`, `info` (default) or `debug`. Files go to `traces/<level>/`.

**Compare the two levels**
```bash
HARNESS_TRACE_LEVEL=debug uv run python -m harness "add type hints to sum in utils.py"
```
```bash
f=$(ls -t traces/debug/*.jsonl | head -1); python -m json.tool --json-lines $f | head -60
```
Expect: each line has `request` with `model`, `system`, `tools` (full schemas) and every message so far, and `response` as the SDK's own message. No `tool_results` field: results appear in the next line's `request.messages`.
```bash
HARNESS_TRACE_LEVEL=info uv run python -m harness "add type hints to sum in utils.py"
```
```bash
f=$(ls -t traces/info/*.jsonl | head -1); python -m json.tool --json-lines $f | head -60
```
Expect: a `run_start` line (system prompt and tool names once), then `model_call` lines with `messages_total` and only the last two messages, and one `tool_exec` line per tool run.
```bash
HARNESS_TRACE_LEVEL=off uv run python -m harness "what time is it"
```
Expect: the first line prints `[trace: off]` and no new file appears.
