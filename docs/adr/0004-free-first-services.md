# ADR 0004: Free-first external services

- Status: Accepted (M3)
- Date: 2026-12-10

## Context
The owner asked to run every external service on a free plan for now, and upgrade later.

## Decision
1. **Web search** goes through one adapter (`apps/api/search/backends.py`). Backends: `tavily`
   (free plan key), `searxng` (self-hosted, no key), `mock` (tests), `none` (default). Results are
   trimmed before they reach the model. A per-workspace daily cap (`WEB_SEARCH_DAILY_LIMIT`)
   keeps us inside free quotas; quota and key errors become short user-facing messages.
2. **Default AI model** for the Free plan is `gemini-flash-free` (Gemini free tier, price 0),
   seeded by a data migration. When live calls are off or the model is disabled, the gateway
   uses the offline mock model, never a paid one (CLAUDE.md rule 7).
3. Upgrading is a settings or data change (new key, new backend, new plan default), not code.

## Consequences
- Free tiers have rate limits; a busy day can hit them and the user sees a clear message.
- Gemini's free tier may use prompts to improve Google products, so mail data (M5) must use
  a paid or BYOK model. This is revisited before M5.
