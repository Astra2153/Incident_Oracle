# Incident Oracle

**An LLM-powered production incident analysis system that investigates first and answers second — using retrieval, autonomous tool use, and cost-aware model routing, not a single prompt-and-response call.**

> Currently backend-only, running locally via Docker (Postgres + pgvector, Redis, FastAPI). Public deployment (Railway) and a frontend (React, via Lovable) are in progress — this README will get live links once both exist.

---

## What this actually is

Most "AI incident tool" portfolio projects wrap one prompt around an LLM API and call it done. This one is built around three things that a single prompt can't give you:

1. **A retrieval layer backed by a real vector database, not a keyword search pretending to be one.** A 39-entry knowledge base of real SRE incident patterns (connection pool exhaustion, memory leaks, replica lag, cache stampedes, deadlocks, and more) is embedded with TF-IDF + truncated SVD and stored in a genuine `pgvector` column in Postgres. Querying "payment API timing out, connection pool exhausted" returns the correct pattern at 0.90 cosine similarity, with the next-closest *unrelated* pattern scoring 0.35 — verified directly, not assumed.

2. **An agent that has to actually investigate, because it isn't given the answer up front.** The incident-analysis agent receives only a title, service, and severity — no logs, no metrics — and must decide for itself which tools to call (`fetch_logs`, `fetch_metrics`, `fetch_code_diff`, `kb_search`) before it's allowed to conclude. This is a ReAct-style think → act → observe → repeat loop, built from scratch rather than reached for off a framework, specifically so every step of the reasoning is inspectable and testable. The full tool-call trace is persisted with every analysis.

3. **A cost-aware two-tier model router, reused across every feature.** A cheap triage call scores each incident's complexity and routes the real work to a fast or deep model tier accordingly — the same routing logic powers both the incident-investigation agent and the general-purpose chatbot, rather than being duplicated per feature.

## Real bugs found and fixed while building this

Stated plainly, because this is the part that actually demonstrates debugging skill rather than following a tutorial:

- The complexity-scoring heuristic was accidentally scanning its own system prompt (which contains words like "cascading" and "security" *as scoring criteria*) instead of just the incident data — every single incident was scoring as maximally complex regardless of content. Fixed by restricting the scan to the actual incident text.
- A prompt-template label, `"Has Code Diff: Yes/No"`, always contained the literal substring `"code diff"` — which meant the same false-positive complexity trigger fired on every incident a second, unrelated way. Fixed by tightening the match condition.
- A timezone-aware vs. timezone-naive datetime mismatch passed every local test (SQLite doesn't enforce the distinction) and only broke the moment it hit a real Postgres database: `can't subtract offset-naive and offset-aware datetimes`. A reminder that "tests pass" and "works against the real database" are not the same claim.
- The Docker image was never actually installing the test suite's SQLite driver (`aiosqlite`) — Swagger-based manual testing worked fine since it hits the real Postgres database, but `pytest` inside the container failed outright. Caught by actually running the full suite in Docker, not just trusting manual endpoint checks.

## Features (API-level — no frontend yet)

| Endpoint group | What it does |
|---|---|
| `POST /api/incidents` + `GET /api/incidents` | Submit and list incidents (title, service, severity, logs, metrics, code diff) |
| `POST /api/incidents/{id}/analyze` | Runs the autonomous investigation agent — multi-step tool use, full trace returned (`tool_calls_made`, `iterations`) |
| `GET /api/knowledge-base/search` | Direct RAG search over the 39-entry SRE knowledge base |
| `POST /api/chat` + `GET /api/chat/{id}` | Conversational agent — same ReAct architecture, generalized to answer open-ended questions across all incidents and system stats, with full multi-turn history |

## Architecture

```
FastAPI (async Python)
        │
        ├── PostgreSQL (SQLAlchemy async) ── pgvector column for the knowledge base
        ├── Redis                         ── caches repeated analyses
        └── LLM provider abstraction
                    │
                    ├── MockLLMProvider     (free, deterministic, active by default)
                    └── AnthropicLLMProvider (Claude Sonnet fast-tier + Opus deep-tier, one config line to activate)
```

**Why the provider abstraction matters:** the entire system — agent, chatbot, complexity routing — is written against an `LLMProvider` interface, not a specific vendor's SDK. Switching from the free mock provider to real Claude is a one-line `.env` change (`LLM_PROVIDER=anthropic`); nothing else in the codebase changes.

## Tech stack

**Backend:** Python, FastAPI, PostgreSQL + pgvector, SQLAlchemy (async), Redis, scikit-learn (TF-IDF + SVD embeddings), Anthropic API (Claude Sonnet + Opus), Docker
**Testing:** pytest, pytest-asyncio, httpx, in-memory SQLite for fast DB-less integration tests
**Frontend (planned):** React + TypeScript, built via Lovable, deployed on Vercel

## LLM & agentic AI, specifically

- **Provider abstraction** — an `LLMProvider` interface with two implementations (free mock, real Anthropic), swappable with one config line and zero code changes elsewhere
- **Complexity-based model routing** — a cheap triage call decides fast-tier vs. deep-tier per request, avoiding the cost of running every request through the most expensive model available
- **RAG** — TF-IDF + truncated SVD embeddings (deliberately lightweight — no torch, no model downloads, ~1 second to fit) stored in a real `pgvector` column, with a cross-dialect fallback (plain JSON on SQLite) so the exact same retrieval code is unit-tested without needing Postgres running
- **Custom ReAct agent loop** — think → call a tool → observe the result → repeat, capped at a small number of steps, built from scratch specifically to keep every reasoning step inspectable; the same loop generalizes from single-incident investigation to open-ended chat by changing only the tool set and prompt, not the control flow
- **Tool calling with schema validation** — every tool call the agent proposes is validated against a Pydantic schema before it's allowed to execute, and the full trace (which tools, what inputs, in what order) is saved with the result

## Known limitations

Stated plainly rather than glossed over:

- **Runs on a free mock LLM provider by default.** The mock's tool-call ordering is deterministic (not genuinely autonomous) so the whole pipeline is testable at zero cost — switching `LLM_PROVIDER=anthropic` makes the agent's reasoning and tool selection genuinely autonomous, but costs real API credits.
- **No frontend yet.** Everything above is verified through Swagger (`/docs`) and the automated test suite; a React frontend is the next step.
- **No authentication on any endpoint.** Fine for local development; would need addressing before any public deployment.
- **Not yet deployed publicly.** Currently runs via `docker compose up` on localhost only.
- **Embeddings are TF-IDF + SVD, not a transformer-based model.** A deliberate tradeoff for Docker build speed and image size over marginal retrieval-quality gains — swappable later behind the same `EmbeddingProvider` interface if needed.

## Running it locally

Needs Docker Desktop.

```bash
git clone <this-repo-url>
cd incident-oracle/backend

copy .env.example .env      # (or `cp` on macOS/Linux)
docker compose up --build
```

Wait for `Uvicorn running on http://0.0.0.0:8000`, then in a second terminal:

```bash
docker compose exec api python scripts/seed_knowledge_base.py
docker compose exec api python scripts/seed_incidents.py
docker compose exec api pytest tests/ -v
```

Expected: **41 passed**. Then open `http://localhost:8000/docs` to try every endpoint directly.

## Author

Ashmit Sanjay Katale
