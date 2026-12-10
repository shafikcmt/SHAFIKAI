# Cost and pricing

Status: **method ready, prices not chosen yet.** The owner sets plan limits and prices in admin.
No price lives in code (ADR 0006).

## 1. What costs money per user

| Cost | Where it is measured | Today (free-first, ADR 0004) |
|---|---|---|
| AI model calls (chat, agent steps, skill runs, test runs) | `UsageEvent.cost_micros` per call, from `AIModel` prices | Free plan default is `gemini-flash-free` (price 0); offline mock when live calls are off |
| Web search | Search backend quota (`WEB_SEARCH_DAILY_LIMIT` per workspace per day) | Tavily free plan or self-hosted SearXNG |
| Embeddings (memory, knowledge, samples) | None: local hashing embedder | 0 |
| Storage (Postgres rows, pgvector chunks) | Database size | Shared server |
| Payment fees | Provider statements (SSLCOMMERZ, Paddle) | Sandbox only |
| Server, email, backups | Monthly bills | Shared |

BYOK calls are recorded too (`key_source=byok`) but the customer's provider bills them, so they
are left out of platform cost.

## 2. How to measure cost per user

1. Run with real usage for at least two weeks (`AI_ALLOW_LIVE_CALLS=true`, model prices filled in
   admin → AI models).
2. Open **Admin → Platform overview** (staff only). It shows, for the last 30 days, AI calls,
   tokens and platform AI cost per user, and revenue per currency. It shows no customer content.
3. Per plan, take the **90th percentile** AI cost per active user, not the average, so heavy
   users are covered.
4. Add fixed costs per paying user: server and backups ÷ paying users, plus payment fee
   (percentage of price; check each provider's current rate before setting prices).

`cost per paying user = p90 AI cost + fixed cost share + payment fee`

## 3. Choosing prices (owner decision)

For each paid plan:

- Price must cover `cost per paying user` with margin; a common target is AI cost at most
  20–30% of the price.
- Plan limits (`monthly_token_limit`, `max_skills`, `max_documents`, `max_mailboxes`,
  `monthly_voice_minutes`, `monthly_ai_drafts`) should keep the p90 user inside that target.
- BDT and USD prices are separate rows (`PlanPrice`), so each market can be priced on its own.

| Plan | Limits | BDT / month | USD / month | Decided by | Date |
|---|---|---|---|---|---|
| Free | see admin (seeded) | 0 | 0 | seed | 2026-12-10 |
| Starter | — | not set | not set | owner | — |
| Pro | — | not set | not set | owner | — |

## 4. Going live

Real payments need, in order: the owner's written OK, production credentials for SSLCOMMERZ
and Paddle (Paddle also needs account verification), a new ADR, and code changes to allow
`BILLING_MODE=live` with the live endpoints. Until then `live` stops the app at start-up.
