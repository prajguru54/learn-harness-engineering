# Implementation status

Tracks progress against [`PLAN.md`](PLAN.md). Built sub-phases explain **what** was built, **how** it works and **why** it was done that way. Not-yet-built ones only list their goal.

**Legend:** 🟢 completed · 🟡 work in progress · 🟠 yet to start

**Last updated:** 2026-12-02

## Overview

| Phase | Concept | Status | Notes |
|---|---|---|---|
| 0 | Setup and connectivity | 🟢 | Probe passes: plain call, tool use, streaming, usage |
| 1 | Control loop and conversation | 🟢 | 11 offline tests pass; verified against the real model. Awaiting your review and commit |
| 2 | Tools | 🟡 | 2.1 built (19 offline tests pass, real model verified). 2.2 to 2.5 not started |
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
- **What:** `trace.py`, a `Tracer` writing `traces/<timestamp>.jsonl`, plus a `NullTracer` for tests.
- **How:** one JSON line per model call: turn and call number, request summary, stop reason, content, usage, latency and tool results.
- **Why:** you can't improve what you can't replay. Records hold no credentials.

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

## Phase 2: Tools — 🟡

Notes and verify steps: [`phases/02-tools.md`](phases/02-tools.md).

| Sub-phase | Goal | Status |
|---|---|---|
| 2.1 Registry and decorator | Declare a tool once; derive schema and dispatch | 🟢 |
| 2.2 Read-only tools | `list_dir`, `read_file`, `grep` | 🟠 |
| 2.3 Write tools | `write_file`, `edit_file` | 🟠 |
| 2.4 Shell tool | `bash` with timeout and output cap | 🟠 |
| 2.5 Errors as data | Validation errors become `tool_result` errors | 🟠 |

### 2.1 Registry and decorator — 🟢
- **What:** `tools/registry.py` (`Registry`, `@registry.tool`) and `tools/toy.py` (`calculator`, `clock` moved onto it). `toy_tools.py` was deleted.
- **How:** the decorator reads the function name, docstring and type hints (`Annotated[str, "..."]` for parameter descriptions) and builds the API schema. `registry.run(name, input)` looks the function up and calls it with `**input`. Unknown names, bad arguments and exceptions all come back as `(text, True)`. `registry.schemas` and `registry.run` plug into `Session` exactly where the old schema list and `run_tool` went, so `loop.py` and `session.py` are untouched.
- **Why:** one source of truth stops the schema and the code drifting apart. Returning errors as text (listing the real tool names for an unknown one) lets the model fix its own call. A missing docstring or duplicate name fails at import time, not mid-run.
- **Known gaps:** only `str`/`int`/`float`/`bool` parameters; no type validation of model input (2.5).
- **Verified:** 19 offline tests pass (11 old, 8 new); a real-model run called both tools in 2 model calls. Not run: the interactive REPL steps.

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
