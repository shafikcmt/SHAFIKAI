# 0002 — Agent runtime, tool risk policy and memory

Status: accepted (M3)

## Decisions
- **LangGraph** drives each run as `plan -> (tool | approval | end)`. Caps are enforced in the `plan` node: `AGENT_MAX_STEPS` and `AGENT_MAX_TOKENS` end the run as `capped` with a clear message. One usage reservation covers the whole run and is settled with the tokens actually used, even when the run fails.
- **Planners are pluggable.** `MockPlanner` (rule-based, deterministic) is used for the mock model and in CI. `LLMPlanner` asks a live model for one JSON action per step; unparseable output becomes the final answer and unknown tool names are ignored (an LLM cannot invoke a tool that is not in the registry).
- **Tool risk policy.** Every tool declares a risk. `read` runs automatically; `propose` runs automatically but only stages data (a proposed memory is invisible to retrieval until the user accepts it); `write`, `send`, `spend`, `device` create an `Approval` and the graph stops. The handler is called only from `agents.services.decide` after a human approves. Decisions are final and idempotent, and are audited.
- **Approval resumes by completion, not graph replay.** Approving executes the single approved action and posts the result to the conversation. A multi-step plan after approval is a later improvement.
- **Memory.** `MemoryItem` stores a pgvector embedding (deterministic hashing embedding for now; `EMBEDDING_DIM=64`). Retrieval is always filtered by workspace and `status=saved`. Users can view, edit, accept, delete and export. The migration enables the `vector` extension, so the DB role needs permission to create it (the pgvector image's default user does).
- **Digest.** A Celery beat entry runs `tasks.tasks.send_daily_digests` for workspaces with `digest_enabled`. M3 stores the digest; delivery channels arrive in M6.

## Known limits
- Hashing embeddings are a stand-in for a real embedding model; swap `ai_gateway.embeddings.embed` and re-embed.
- Web search is a mock; a live provider needs its own explicit flag and key handling.
- Agent runs are synchronous (no streaming or Celery offload yet).
