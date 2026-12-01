# Phase 1: control loop and conversation

## Read in this order
1. `src/harness/loop.py` — one user turn; the whole idea is here.
2. `src/harness/session.py` — owns `messages` across turns; rolls back interrupted turns.
3. `src/harness/model.py` — the seam between the loop and the SDK (streaming).
4. `src/harness/toy_tools.py` — tools return `(text, is_error)`, never raise.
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
