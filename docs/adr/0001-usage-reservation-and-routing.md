# 0001 — Usage reservation, routing and BYOK

Status: accepted (M2)

## Decisions
- **Reserve, then settle.** Before any platform-paid call, `usage.services.reserve` checks daily messages, daily tokens and monthly tokens (spent + held reservations + this call's worst case) under a row lock on the workspace. After the call (complete, cancelled or errored) `settle` writes an append-only `UsageEvent` (provider, model, key source, tokens) and releases the hold. Holds older than 10 minutes are ignored so a crashed worker cannot block a workspace forever.
- **BYOK is not metered against the plan.** Calls using a workspace's own key still produce a `UsageEvent` (`key_source=byok`) but skip platform limits, since the platform pays nothing.
- **No silent fallback.** `ai_gateway.router.resolve` returns exactly the requested model or raises `RoutingError` (HTTP 403 with a clear message). A BYOK key is used for that provider's models; a model outside the plan without a key is refused, never swapped for another.
- **Live calls are opt-in.** Non-mock providers require `AI_ALLOW_LIVE_CALLS=true`; LiteLLM is an optional dependency (`requirements-live.txt`) imported lazily. CI uses the MockProvider only.
- **BYOK keys** are Fernet-encrypted with `FIELD_ENCRYPTION_KEY`, never returned after save (only last 4), never logged; audit metadata is redacted.
- **Plan limits and default models** live in settings for now (`PLAN_LIMITS`, `PLAN_DEFAULT_MODELS`); M4 moves them to DB-driven plans.
- **Streaming** is SSE over a Django `StreamingHttpResponse`. A client disconnect raises `GeneratorExit` in the generator; its `finally` stores the partial assistant message as `cancelled` and settles usage.

## Known limits
- Streaming uses a synchronous worker per open stream; move to ASGI/async if concurrency demands it.
- Token counts for the mock provider are word counts, not real tokenizer counts.
