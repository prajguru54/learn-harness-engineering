# Implementation status

Tracks progress against [`PLAN.md`](PLAN.md). Built sub-phases explain **what** was built, **how** it works and **why** it was done that way. Not-yet-built ones only list their goal.

**Legend:** 🟢 completed · 🟡 work in progress · 🟠 yet to start

**Last updated:** 2026-12-02

## Overview

| Phase | Concept | Status | Notes |
|---|---|---|---|
| 0 | Setup and connectivity | 🟢 | Probe passes: plain call, tool use, streaming, usage |
| 1 | Control loop and conversation | 🟢 | 11 offline tests pass; verified against the real model. Awaiting your review and commit |
| 2 | Tools | 🟢 | All 5 sub-phases built; 41 offline tests pass; real-model runs verified. Awaiting your review and commit |
| 3 | Context management | 🟠 | |
| 4 | Instructions and memory | 🟠 | |
| 5 | Guardrails | 🟠 | |
| 6 | Feedback and verification | 🟠 | |
| 7 | Orchestration | 🟠 | |

---

## Phase 0: Setup and connectivity — 🟢

| Sub-phase | Status |
|---|---|
| 0.1 Project skeleton | 🟢 |
| 0.2 Client factory | 🟢 |
| 0.3 Ping and capability probe | 🟢 |

### 0.1 Project skeleton — 🟢
- **What:** `pyproject.toml` (Python >=3.14, `anthropic`, `python-dotenv`, dev extra `pytest`), `src/harness/` package, `tests/`, `workspace/` sandbox dir, gitignored `traces/`.
- **How:** `src/` layout with the hatchling build backend; `uv sync` installs the package so `python -m harness` works from anywhere in the repo.
- **Why:** one package that grows phase by phase (no per-phase projects). `workspace/` exists from day one so the agent's sandbox is never the repo root.

### 0.2 Client factory — 🟢
- **What:** `client.py` with `build_client()`, `MODEL` and `ELITEA_BASE_URL`.
- **How:** reads `ELITEA_PAT` from the environment (`.env` is loaded through `python-dotenv`); raises a clear `RuntimeError` if it is missing; builds `anthropic.Anthropic(base_url=...)`.
- **Why:** a factory (not a module-level client) lets tests exercise the error path and lets later phases add timeout/retry settings in one place. The PAT is never printed or logged. `.env` is gitignored; `.env.example` is committed.
- **Open item:** AGENTS.md specifies `auth_token=` (Bearer), but the code uses `api_key=` (`x-api-key`). The proxy accepts it, so it was left as is.

### 0.3 Ping and capability probe — 🟢
- **What:** `ping.py`, run with `uv run python -m harness.ping`. It prints a table for three probes.
- **How:** each probe is independent and records `ok`, notes and any error. They are: a plain call (checks `stop_reason`, `content`, `usage`), a tool-use call with an `echo` tool (checks that a `tool_use` block with an id comes back) and a streaming call (checks chunks and final usage).
- **Why:** the loop and context logic depend on those fields surviving the proxy. A surprise found here costs minutes; found in Phase 2 it costs a redesign.
- **Result:** all three pass. Tool ids look like `toolu_bdrk_...` (Bedrock-backed).
- **Note:** no `docs/phases/00-setup.md` has been written yet. PLAN.md asks for one per phase.

---

## Phase 1: Control loop and conversation — 🟢

| Sub-phase | Status |
|---|---|
| 1.1 One-shot call | 🟢 |
| 1.2 The loop | 🟢 |
| 1.3 Stop reasons and limits | 🟢 |
| 1.4 Tracing | 🟢 |
| 1.5 Session and REPL | 🟢 |
| 1.6 Streaming | 🟢 |

Reading order and check questions: [`phases/01-control-loop.md`](phases/01-control-loop.md).

### 1.1 One-shot call — 🟢
- **What:** `model.py`: `AnthropicModel` makes one request and returns a plain `ModelReply(content, stop_reason, usage)`.
- **How:** SDK content blocks are converted to dicts (`text`, `tool_use`). That is the same shape the API wants back when the assistant message goes into history.
- **Why:** the loop only needs "messages in, `ModelReply` out". Putting the SDK behind a `Model` protocol lets tests script replies with no network, and later phases change only this file (retries, caching, other providers).

### 1.2 The loop — 🟢
- **What:** `loop.py::run_turn` and `toy_tools.py` (`calculator`, `clock`).
- **How:**
  1. Call the model and append the assistant message verbatim.
  2. If `stop_reason == "tool_use"`, run every tool block.
  3. Append **one** user message holding a `tool_result` for each id.
  4. Repeat. `end_turn` ends the turn.
- **Why:** this is the difference between chat and agent. The API rejects a `tool_use` without a matching `tool_result`, so the loop answers every id.
- **Design choices:**
  - Tools return `(text, is_error)` and never raise, so the model can recover.
  - The calculator walks the syntax tree and never calls `eval`, because the model writes the input.

### 1.3 Stop reasons and limits — 🟢
- **What:** explicit handling of `max_tokens`, unknown stop reasons and a per-turn model-call cap (`--max-turns`, default 10).
- **How:** any non-`tool_use` stop ends the turn with a named stop (`max_tokens`, `unexpected:<reason>`, `max_calls`). At the cap, pending `tool_use` blocks still get an error `tool_result` ("Not run: turn limit reached"). Non-tool stops drop `tool_use` blocks from history.
- **Why:** a runaway loop burns money, and silent truncation looks like a finished answer. Leaving an unanswered `tool_use` in history would make the next turn fail with a 400.

### 1.4 Tracing — 🟢
- **What:** `trace.py` with a `Tracer` base class (also the no-op), `NullTracer`, `DebugTracer` and `InfoTracer`, chosen by `build_tracer()` from `HARNESS_TRACE_LEVEL=off|info|debug` (default `info`). Files: `traces/<level>/<DD_Mon_YYYY_HH_MM_SS>.jsonl`, Kolkata time, 24-hour. `model.py::ModelReply` now carries `request` (exact SDK kwargs) and `raw` (SDK final message, `model_dump`).
- **How:** the loop calls `tracer.record_call(...)` right after each reply and `tracer.record_tool(...)` per tool run; each tracer shapes its own output. **debug**: one line per call with the full `request` and full `response`, nothing cut. **info**: debug with parts left out, same field names: a one-off `run_start` line (model, system, tool names), `request.messages_total` plus the last two messages, strings over `HARNESS_TRACE_MAX_CHARS` (500) cut with a marker, and a separate `tool_exec` line per tool (name, duration, is_error). Tool results are not a field of the call that triggered them: they appear in the next call's request messages, as in the protocol.
- **Why:** a harness-made summary can mislead (an earlier `tool_results` field looked like part of the API response). Raw logs answer "what did the model see". Info keeps long runs readable and small. JSONL is append-only, so an interrupted run still leaves a valid file.
- **Verified:** one real run at each level; 41 tests pass; invalid level falls back to info with a warning. Known gaps: debug logs SDK kwargs, not HTTP bytes; once context trimming exists (phase 3), "last two messages" is no longer a reliable delta; no unit tests yet for the env switch or truncation (not asked for).

### 1.5 Session and REPL — 🟢
- **What:** `session.py::Session`, `repl.py`, `__main__.py`. Supports one-shot mode, REPL mode, `/clear`, `/exit` and Ctrl-C.
- **How:** `Session.messages` persists across turns, so turn 2 is sent with turn 1's history. `send()` takes a checkpoint and, on any exception including Ctrl-C, deletes the in-flight turn's messages.
- **Why:** modern harnesses are conversational, so the session is core design. Dropping the whole interrupted turn keeps history valid, since stopping between `tool_use` and `tool_result` would poison it.
- **Verified:** "17*23" then "multiply that by 2" gave 782. After `/clear`, the model no longer knew what "that" meant.

### 1.6 Streaming — 🟢
- **What:** streaming inside `AnthropicModel.__call__`.
- **How:** `messages.stream` forwards text chunks to an `on_text` callback as they arrive. `get_final_message()` returns the assembled tool-use blocks, so the loop sees the same `ModelReply` either way.
- **Why:** replies appear token by token without the loop knowing about streaming.
- **Note:** the SDK assembles tool-use blocks from stream events for us. We did not hand-parse raw events. That is simpler, and a fine place to dig deeper later.

---

## Phase 2: Tools — 🟢

Notes and verify steps: [`phases/02-tools.md`](phases/02-tools.md).

| Sub-phase | Goal | Status |
|---|---|---|
| 2.1 Registry and decorator | Declare a tool once; derive schema and dispatch | 🟢 |
| 2.2 Read-only tools | `list_dir`, `read_file`, `grep` | 🟢 |
| 2.3 Write tools | `write_file`, `edit_file` | 🟢 |
| 2.4 Shell tool | `bash` with timeout and output cap | 🟢 |
| 2.5 Errors as data | Validation errors become `tool_result` errors | 🟢 |

### 2.1 Registry and decorator — 🟢
- **What:** `tools/registry.py` (`Registry`, `@registry.tool`) and `tools/toy.py` (`calculator`, `clock` moved onto it). `toy_tools.py` was deleted.
- **How:** the decorator reads the function name, docstring and type hints (`Annotated[str, "..."]` for parameter descriptions) and builds the API schema. `registry.run(name, input)` looks the function up and calls it with `**input`. Unknown names, bad arguments and exceptions all come back as `(text, True)`. `registry.schemas` and `registry.run` plug into `Session` exactly where the old schema list and `run_tool` went, so `loop.py` and `session.py` are untouched.
- **Why:** one source of truth stops the schema and the code drifting apart. Returning errors as text (listing the real tool names for an unknown one) lets the model fix its own call. A missing docstring or duplicate name fails at import time, not mid-run.
- **Known gaps:** only `str`/`int`/`float`/`bool` parameters; no type validation of model input (2.5).
- **Verified:** 19 offline tests pass (11 old, 8 new); a real-model run called both tools in 2 model calls. Not run: the interactive REPL steps.

### 2.2 Read-only tools — 🟢
- **What:** `tools/fs.py`: `list_dir`, `read_file` (1-based `start_line`/`end_line`, numbered output) and `grep` (regex, `file:line: text`, capped at 100 matches). Also `resolve_path`, which every file tool uses.
- **How:** each path is joined to the workspace root and resolved (symlinks too). If the result is not inside the root, it raises `PermissionError`, which the registry turns into an error result. `grep` skips hidden paths and binary files.
- **Why:** the model cannot edit what it cannot see. Line numbers let it ask for a slice of a big file instead of the whole thing. The match cap keeps one bad pattern from flooding context. Error texts name the next step ("use list_dir").
- **Design choice:** the workspace root comes from `HARNESS_WORKSPACE` (default `<repo>/workspace`), read per call, so tests use a temp dir.
- **Known gap:** the path check is a minimal guard; real sandboxing is Phase 5. `read_file` has no size cap yet (Phase 3.2).

### 2.3 Write tools — 🟢
- **What:** `write_file` (create or overwrite) and `edit_file` (exact-match replace) in `tools/fs.py`.
- **How:** both return a unified diff of what changed. `edit_file` counts occurrences of `old_string`: 0 or more than 1 raises a clear error and leaves the file untouched; exactly 1 is replaced.
- **Why:** refusing an ambiguous match is what makes edits safe, and the error ("matches 2 places, add surrounding lines") is what lets the model fix itself. The diff is the "show the diff" outcome and gives the model a check on its own edit.
- **Verified live:** "add a docstring to every function in workspace/utils.py" edited all three functions in 5 model calls; the model first used the wrong path `workspace/utils.py`, read the error and corrected it. Forced ambiguous edit: the tool returned "matches 2 places", the model retried with both lines and only the second changed.

### 2.4 Shell tool — 🟢
- **What:** `tools/shell.py::bash(command, timeout=30)`; output cap 10,000 chars; timeout max 120s.
- **How:** `subprocess.run(shell=True, cwd=workspace)` with stdout and stderr captured. Returns `exit code: N` plus output. A timeout raises, so it becomes an error result. Over-long output is cut with a "truncated: N more characters" marker.
- **Why:** running tests is how the agent checks its work (Phase 6). A non-zero exit is returned as normal data, not `is_error`, because a failing test run is information, not a broken tool call.
- **Known gap (important):** `cwd=workspace` does **not** confine the command; it can `cd ..` or `rm` anything you can. This is a learning shortcut. Permissions, allow-lists and approval are Phase 5. Treat this tool as unsafe.
- **Verified live:** asked to run `python -c 'print(6*7)'`; got exit code 0 and 42.

### 2.5 Errors as data — 🟢
- **What:** `_validate` in `tools/registry.py`, run before every dispatch, plus `Registry.merge` to combine per-module registries (used in `__main__.py`).
- **How:** checks that input is an object, no required parameter is missing, no unknown parameter is present (message lists the allowed ones), and each value matches its schema type (`bool` is not accepted as `int`). Any problem returns `Invalid input for 'tool': ...` with `is_error=True`, without calling the function.
- **Why:** a bare `TypeError` from `func(**input)` says little. A message naming the bad parameter and the allowed set lets the model correct itself. Wrong types used to slip through (`start_line="3"` would fail deep inside the tool).
- **Verified:** offline tests for each validation rule and for tool exceptions; 41 tests pass in total (19 older, 22 new).

## Phase 3: Context management — 🟠

| Sub-phase | Goal | Status |
|---|---|---|
| 3.1 Token accounting | Track tokens per turn | 🟠 |
| 3.2 Output truncation | Per-tool size caps with a marker | 🟠 |
| 3.3 Stale-result clearing | Placeholder for old tool results | 🟠 |
| 3.4 Compaction | Summarise old turns, automatic and `/compact` | 🟠 |
| 3.5 Measure it | Compare strategies | 🟠 |

## Phase 4: Instructions and memory — 🟠

| Sub-phase | Goal | Status |
|---|---|---|
| 4.1 Prompt builder | System prompt built from named sections | 🟠 |
| 4.2 Instruction files | Discover `AGENTS.md` | 🟠 |
| 4.3 Persistent memory | `remember` / `recall` | 🟠 |
| 4.4 Skills | `SKILL.md` and `load_skill` | 🟠 |
| 4.5 Session persistence | `--resume`, `/resume` | 🟠 |

## Phase 5: Guardrails — 🟠

| Sub-phase | Goal | Status |
|---|---|---|
| 5.1 Path sandbox | Reject path escapes | 🟠 |
| 5.2 Permission modes | allow / ask / deny; `plan`, `default`, `auto` | 🟠 |
| 5.3 Command policy | Allow/deny patterns for `bash` | 🟠 |
| 5.4 Hooks | `pre_tool` / `post_tool` callbacks | 🟠 |
| 5.5 Budgets | Max turns, tokens, time, cost | 🟠 |

## Phase 6: Feedback and verification — 🟠

| Sub-phase | Goal | Status |
|---|---|---|
| 6.1 Verifier interface | Pluggable `verify(workspace)` | 🟠 |
| 6.2 Verify-and-retry | Feed failures back on `end_turn` | 🟠 |
| 6.3 Eval tasks | 6–10 small tasks with checkers | 🟠 |
| 6.4 Eval runner | Fresh workspace per run, results table | 🟠 |
| 6.5 Ablation | Re-run with a feature off | 🟠 |

## Phase 7: Orchestration — 🟠

| Sub-phase | Goal | Status |
|---|---|---|
| 7.1 Subagent as a tool | `spawn_agent` runs a fresh `Session` | 🟠 |
| 7.2 Roles | Least-privilege presets | 🟠 |
| 7.3 Parallel fan-out | Concurrent subagents | 🟠 |
| 7.4 Task list and handoff | Shared task list, handoff format | 🟠 |
| 7.5 Capstone | Evals with orchestration on and off | 🟠 |
