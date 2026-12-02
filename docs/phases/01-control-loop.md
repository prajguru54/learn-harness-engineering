# Phase 1: control loop and conversation

## How to verify yourself
Run from the repo root. `ELITEA_PAT` must be in `.env` or exported.

**1. Offline tests (no network)**
```bash
uv run pytest -v
```
Expect: all tests pass (11 for Phase 1; more once later phases land).

**2. One-shot tool loop**
```bash
uv run python -m harness "what is 17*23 and what time is it?"
```
Expect: streamed answer with 391 and the current time; footer says `2 model call(s)`.

**3. Trace of that run**
```bash
cat $(ls -t traces/info/*.jsonl | head -1) | python -m json.tool --json-lines
```
Expect: a `run_start` line, then `model_call` lines: the first `response.stop_reason` is `tool_use`, the last is `end_turn`; each has `usage` and `latency_ms`, with a `tool_exec` line after each tool run.

**4. Conversation (follow-up uses earlier context)**
```bash
uv run python -m harness
```
Then type inside the REPL, one line at a time:
```
what is 17*23?
now multiply that by 2
```
Expect: the second answer is 782.

**5. `/clear` forgets history** (same REPL as step 4)
```
/clear
now multiply that by 2
```
Expect: the model asks what "that" refers to.

**6. Ctrl-C interrupt** (same REPL)
```
count slowly from 1 to 200, one number per line
```
Press Ctrl-C while it streams, then type:
```
what did I just ask you?
```
Expect: `[interrupted: turn discarded, session kept]`, then the model knows your earlier questions but not the interrupted one.

**7. Call cap**
```bash
uv run python -m harness --max-turns 1 "what is 17*23 and what time is it?"
```
Expect: `[stopped: model-call limit reached ...]`, no hang or crash.

**8. Missing PAT**
```bash
ELITEA_PAT= uv run python -m harness "hi"
```
Expect: clear error, exit code 1, no secret printed.

**9. Exit**
Type `/exit` (or press Ctrl-D) in the REPL. Expect: clean exit.

Not run interactively by the assistant: check 6 (needs a real terminal). The rollback logic behind
it is covered offline by `test_interrupt_discards_turn_but_keeps_session`.

## Read in this order
1. `src/harness/loop.py` — one user turn; the whole idea is here.
2. `src/harness/session.py` — owns `messages` across turns; rolls back interrupted turns.
3. `src/harness/model.py` — the seam between the loop and the SDK (streaming).
4. `src/harness/tools/toy.py` — (moved in Phase 2.1) tools return `(text, is_error)`, never raise.
5. `src/harness/trace.py`, `repl.py`, `__main__.py` — plumbing.
6. `tests/test_loop.py` — each test pins one rule of the protocol.

## Key diagram
```
Session.send(user_text)
  messages += user
  loop (<= max_calls):
     reply = model(messages)            # streams text to the screen
     messages += assistant(reply.content)
     tool_use  -> run all tools -> messages += ONE user msg of tool_results -> loop
     end_turn  -> return
     other     -> return with explicit stop reason
```

## Decisions worth remembering
- `--max-turns` caps **model calls per user turn**, not user turns.
- At the cap, pending `tool_use` blocks still get an error `tool_result`, otherwise history is invalid.
- Non-tool stops drop `tool_use` blocks (a `max_tokens` cut can leave a partial one).
- Ctrl-C deletes the whole in-flight turn; stopping between `tool_use` and `tool_result` would poison history.
- Learning choice: tools run sequentially; the history grows unbounded (Phase 3 fixes that).

## Check questions
1. Why must the assistant message be appended verbatim before running tools?
2. What does the API do if a `tool_use` id has no matching `tool_result`, and where does our code prevent it?
3. Why does `/clear` make "multiply that by 2" fail, and what does that tell you about where "memory" lives?
