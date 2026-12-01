# Harness Engineering Learning Repo — Agent Instructions

One project, built in phases, to learn harness engineering by building a small coding agent
(read, search, edit and run code inside a sandbox directory).

## Developer Background

See [`my_background.md`](my_background.md). Read it before teaching a concept or writing code.
The developer reads the code you write, so it must be readable.

## The Plan

[`docs/PLAN.md`](docs/PLAN.md) is the source of truth: phases, sub-phases, goals, expected outcomes.
Work on one sub-phase at a time. Do not start a sub-phase the developer has not asked for.

## Decisions

### One growing package
A single package, `harness/`, grows phase by phase. Do not start new projects per phase.
Earlier phases must keep working when later ones land (tests prove it).

### Raw Anthropic SDK only
No LangChain, LangGraph or other agent frameworks. The aim is to see the mechanics.

### Provider
Anthropic SDK with `base_url="https://next.elitea.ai/llm"` and `auth_token=$ELITEA_PAT`
(sent as `Authorization: Bearer`). Model id: `global.anthropic.claude-sonnet-5-5`.
Never print, log or commit the PAT.

### Python tooling
Python 3.14, `uv`. Run `uv sync` before working.

### Agent sandbox
The agent under construction may only touch files under `workspace/`. Never point it at the repo root.

## Layout

```
learn-harness-engineering/
├── AGENTS.md / CLAUDE.md / my_background.md
├── docs/PLAN.md            ← the plan
├── docs/phases/NN-*.md     ← per-phase notes, written as each phase is built
├── src/harness/            ← the growing harness
├── tests/
├── workspace/              ← sandbox the agent works in
└── pyproject.toml
```

## Teaching Standards

For every phase and sub-phase, before building it, state:
1. **Goal** (what concept it teaches) and **Expected outcome** (what I can run or see afterwards).
2. **Why it matters** with a concrete failure scenario.
3. **How it works**, with a short diagram or numbered runtime walkthrough.
4. A **What changes** table of files.

After building it: show it running, give a "read these files in this order" guide, and ask 2–3
knowledge-check questions.

Also give a **"How to verify yourself"** section in the reply, taken from the phase's "How to verify"
block in PLAN.md: exact copy-pasteable commands for run, expected output, offline tests, and each
"break it" / interrupt / edge check, with what to look for. Do not substitute your own pasted
output for this. Say plainly which checks you could not run yourself (for example interactive
Ctrl-C), so the developer knows to run them. Mirror the same section in `docs/phases/NN-*.md`.

**Format of that section: never a table.** The developer copies the commands straight from the
terminal, and table borders and headers get copied with them. Use one numbered step per check:
a bold title line, then each command in its own fenced ```bash block containing only the command
(no `$` prompt, no comments, no table characters), then a plain "Expect:" line below the block.
For REPL steps, put the typed lines in the block one per line and say they are typed inside the REPL.

## Implementation Status Tracking

[`docs/implementation_status.md`](docs/implementation_status.md) tracks progress against the plan.
Update it every time a sub-phase starts, changes or finishes, in the same reply as the code.

- Status per phase and sub-phase: 🟢 completed, 🟡 work in progress, 🟠 yet to start (amber).
  A phase is 🟢 only when all its sub-phases are 🟢. Set a sub-phase to 🟡 when you begin it.
- For every built (🟢 or 🟡) sub-phase, write **What**, **How** and **Why** in the same style as the
  Phase 1 explanation: what was built (files, functions), how it works at runtime, why it was
  designed that way. Include design choices, known gaps and open items.
- Not-yet-built sub-phases keep only their goal from PLAN.md.
- Update the overview table, the "Last updated" date, and the link to the phase notes file.
- Keep it factual: record what was actually run and verified, and say so when something was not.

## Commit Message Suggestions

After you change files, end your reply with a suggested commit message. Do not stage or commit
unless the user asks.

- Format: `type(scope): short summary` (types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`),
  imperative, about 72 characters or fewer. Optional short bullet body for what and why.
- See if the previously suggested files are committed or not, if not then produce the final commit to includee those changes as well.
- Skip when you only answered a question or changed no files.
