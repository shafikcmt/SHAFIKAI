# ADR 0003: Agent runtime, approvals and memory

- Status: Accepted (M3)
- Date: 2026-12-10

## Decision
1. **LangGraph graph `agent ⇄ tools`.** Each `agent` step is one model call through
   `ai_gateway.prepare()/run()`, so every step reserves budget first and records a usage event
   (`purpose=agent`). Text streams to the browser through LangGraph's custom stream.
2. **Caps per run:** `AGENT_MAX_STEPS` (default 6) and `AGENT_MAX_COST_MICROS` (default
   0.05 USD), plus a LangGraph recursion limit as a backstop. Hitting a cap ends the run with a
   clear message (`AgentRun.status = stopped`). A reservation that is never used (cancel before
   the first call) is released.
3. **Tool risk policy.** Each tool declares `read`, `write`, `send`, `spend` or `device`. Only
   `read` runs immediately. Everything else becomes an `Approval`; it runs only when the user
   approves it (row-locked, so a double click cannot run it twice). Arguments are validated
   when proposed and again when approved.
4. **Memory.** `MemoryItem` rows hold text plus a 256-dim vector (pgvector, HNSW, cosine).
   The agent can only *propose* a memory (`remember` tool → approval). Retrieval filters by
   workspace **and** user before ranking. M3 uses a local feature-hashing embedder: no cost, no
   data leaves the server. A provider embedder can replace it through the gateway later.
5. **Threads and DB connections.** LangGraph runs streaming nodes on a worker thread. Nodes
   close that thread's DB connection when they finish. Agent tests therefore use transactional
   tests (`transaction=True, serialized_rollback=True`).
6. **Daily brief** is built from the user's own reminders and approvals without an AI call
   (Celery beat, once per local day, row-locked).

## Consequences
- Web search returns "not set up" until a search provider is chosen (owner decision, may cost).
- Postgres needs the `vector` extension; the migration creates it (needs a role allowed to).
