# Cost and pricing

**Status: provisional. No real cost has been measured yet.** All AI calls so far used the deterministic
MockProvider, so there is no measured cost per user. The prices seeded in `billing/migrations/0002_seed_plans.py`
are placeholders so the billing flow can be built and tested. Do not publish them.

## How the real numbers will be produced
1. Run the staging stack with a real provider for a representative group of testers (Free/Starter/Pro limits on).
2. Export `UsageEvent` rows (provider, model, input/output tokens, key source) per workspace per day.
3. Multiply tokens by the provider's current price list (kept in a spreadsheet, dated) to get cost per active user.
4. Add fixed per-user costs: hosting, database, email/SMS, payment fees (card/mobile-banking %), support.
5. Pick plan prices so that the 90th-percentile user at the plan's hard limit still leaves a margin
   (target margin to be set by the owner), then set the limits in the Django admin (`billing.Plan`).

## Worst-case token cost per plan (formula, fill in once prices are known)
`monthly_tokens_limit x blended_price_per_token` is the most a Free/Starter/Pro workspace can cost the platform on
platform-paid models in a month. BYOK usage costs the platform nothing and is not limited by the plan.

| Plan | Monthly token limit (seed) | Seed price BDT | Seed price USD |
|---|---|---|---|
| Free | 300,000 | 0 | 0 |
| Starter | 2,000,000 | ৳499 | $4.99 |
| Pro | 8,000,000 | ৳1,499 | $14.99 |

## Open questions for the owner
- Target gross margin and whether Free should be limited to the mock/small model only.
- Payment fees for SSLCOMMERZ and Paddle accounts (obtain from the provider contracts).
- Whether `monthly_credits` should be spendable on premium models or voice minutes (M5).

The M4 roadmap item "docs/COST_AND_PRICING.md with measured cost per user and chosen prices" stays **unchecked**
until the steps above are done.
