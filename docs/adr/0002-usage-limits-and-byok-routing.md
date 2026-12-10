# ADR 0002: Usage limits and BYOK routing

- Status: Accepted (M2)
- Date: 2026-12-10

## Context
M2 adds paid AI calls. We must check budget before each call, record usage after, and never
move a user's call from their own key (or a free model) onto the platform's paid key.

## Decision
1. **One path.** Every AI call goes `ai_gateway.services.prepare()` (route + reserve) then
   `run()` (stream + settle). Views never call providers directly.
2. **Routing.** If the workspace saved a key for the model's vendor, that key is used
   (`key_source=byok`). Otherwise the platform key is used only when the model is marked
   `allow_platform_key`. Otherwise the call is refused with "needs your own API key". A failed
   BYOK call is reported to the user and **never retried** on the platform key.
3. **Limits.** `usage.Plan` holds daily and monthly token limits and the default model. Limits
   count only `key_source=platform` usage. A reservation (prompt estimate + max output tokens)
   is taken under a row lock on the workspace before the call; settlement records real tokens,
   cost (integer micro-USD), provider, model and outcome (ok / error / cancelled).
4. **Plans live in `usage` for now.** M4 `billing` adds Subscription and prices and sets
   `WorkspacePlan`; it does not move the limit fields.
5. **Live calls are off by default** (`AI_ALLOW_LIVE_CALLS=false`). CI and tests only use the
   mock provider.

## Consequences
- BYOK users are not limited by plan tokens; M4 may add a separate request cap if needed.
- Reservations expire after 10 minutes, so a crashed stream does not hold allowance forever.
