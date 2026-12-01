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

## Commit Message Suggestions

After you change files, end your reply with a suggested commit message. Do not stage or commit
unless the user asks.

- Format: `type(scope): short summary` (types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`),
  imperative, about 72 characters or fewer. Optional short bullet body for what and why.
- See if the previously suggested files are committed or not, if not then produce the final commit to includee those changes as well.
- Skip when you only answered a question or changed no files.
