# Developer Background & Learning Objectives

## 1. Developer Background

I am a Backend Developer with 6+ years of professional software engineering experience, primarily focused on Python backend development and Generative AI applications.

### Core Technical Skills
- **Programming:** Python
- **Backend Development:** FastAPI, REST APIs, GraphQL, Microservices
- **Generative AI:** LLM integration, Prompt Engineering, RAG, AI Agents
- **AI Frameworks:** LangChain, LangGraph
- **Agentic AI:** Tool Calling, MCP, FastMCP
- **Workflow Automation:** n8n
- **Databases:** PostgreSQL, SQLite, Chroma
- **DevOps & Infrastructure:** Docker, Git, basic cloud infrastructure

I have practical experience building backend services and integrating LLMs, vector databases, retrieval pipelines, and AI agents. I have used agent frameworks (LangChain, LangGraph) but have not built the agent runtime underneath them myself.

## 2. Current Learning Goal: Harness Engineering

I keep hearing the term "harness engineering". I want to understand what it really is by building one from scratch, one concept at a time. I will not write the code myself: the coding agent builds it, and I read the code to understand it.

### Learning Objectives
Understand and build, in this order (each rung extends the previous one):
1. **Control loop**: how an agent plans, acts, observes and retries.
2. **Tools**: schemas, a registry, and safe file / search / shell tools.
3. **Context management**: token accounting, trimming, summarization.
4. **Instructions and memory**: system prompts, AGENTS.md-style files, persistent notes, skills.
5. **Guardrails**: sandboxing, permissions, hooks, budgets.
6. **Feedback and verification**: tests-as-feedback, retry loops, evals.
7. **Orchestration**: subagents, task splitting, handoffs.

## 3. Preferred Learning Approach

I strongly prefer **learning by building**, rather than following lengthy theoretical courses.

Follow these principles when assisting me:

- Start with a small, independently working program.
- Introduce one new concept (or a few closely related ones) at a time.
- Gradually enhance the same codebase instead of starting new projects.
- State the goal and expected outcome of every phase and sub-phase **before** building it.
- Use the raw Anthropic SDK before any abstraction framework. No LangChain / LangGraph here: the point is to see the mechanics those frameworks hide.
- Explain important design decisions, trade-offs and failure modes.
- Avoid unnecessary complexity or advanced concepts prematurely.
- Provide knowledge-check questions and a "read this file" guide after each milestone.

## 4. Technology Preferences

- Python 3.14 (already installed), managed with `uv`.
- Anthropic Python SDK pointed at the Elitea platform (`https://next.elitea.ai/llm`), authenticated with the `ELITEA_PAT` environment variable.
- Model: `global.anthropic.claude-sonnet-5-5` unless a phase needs another.

## 5. Guidance for Coding Agents

- Treat me as an experienced backend and GenAI developer who is new to harness internals.
- Do not explain basic Python, REST, Docker or "what is an LLM". Do explain harness-specific mechanics (message protocol, stop reasons, context windows, permission models).
- I read the code you write: favour small, well-named modules, short docstrings that say *why*, and no clever tricks.
- Write the code, run it, and show me it working. Then tell me which files to read and in what order.
- Keep each phase independently runnable. Tag each completed phase in git only when I ask.
- Clearly distinguish learning/demo choices from what a production harness would do.

**Overall Goal:** Be able to explain what a harness is, point at each of its parts in real code, and reason about why one harness makes the same model succeed where another fails.
