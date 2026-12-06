# Load test (M9)

**Tool:** `tools/loadtest/loadtest.py` (closed-loop; each virtual user signs up, then loops a mix for 30 s with 0.3–1.2 s think time: 25 % `GET me`, 15 % usage, 10 % models, 15 % conversations, 20 % agent run, 15 % chat message over SSE). Raw results: `docs/perf/load-{10,25,50,100}.json`.

**Setup (single machine — the load generator shares the CPUs with the system under test):** 4 vCPU / 16 GB container; gunicorn 4 workers × 8 threads (gthread), PostgreSQL 16 + pgvector and Redis on the same host, Django `DEBUG=false`, PBKDF2 password hashing as in prod, **MockProvider** (no AI latency/cost), per-IP throttles lifted for the test (all users come from one IP), free-plan quotas raised so quota 429s don't mask throughput.

| Users | Requests | Req/s | 5xx / failures | Throttled | `GET me` p50/p95/p99 (ms) | Agent run p50/p95/p99 (ms) | Chat SSE p50/p95/p99 (ms) | Signup p50/p95 (ms) |
|---|---|---|---|---|---|---|---|---|
| 10 | 398 | 12.8 | **0** | 0 | 7.1 / 9.5 / 12.5 | 30 / 40 / 41 | 20 / 29 / 60 | 547 / 637 |
| 25 | 998 | 32.0 | **0** | 0 | 6.6 / 10.3 / 21.3 | 30 / 43 / 58 | 19 / 35 / 64 | 1062 / 1216 |
| 50 | 1,922 | 61.9 | **0** | 0 | 6.1 / 13.6 / 100.9 | 30 / 63 / 240 | 19 / 46 / 168 | 1458 / 2294 |
| 100 | 3,450 | 110.7 | **0** | 0 | 6.6 / 23.0 / 207 | 35 / 79 / 336 | 22 / 51 / 289 | 2818 / 4365 |

**Reading:** no errors and linear throughput scaling to 100 concurrent users on this box. Tail latency rises at 50–100 users (p99 ≈ 0.2–0.5 s), and **signup is the bottleneck** (CPU-bound PBKDF2: a burst of 100 simultaneous signups takes ~4.4 s p95). Everything else stays well under 100 ms p95.

**Concurrency correctness:** `tools/loadtest/limit_race.py` fires 120 parallel agent runs at one workspace limited to 30 messages/day. **Before the fix: 35 succeeded (limit exceeded, finding S02). After: exactly 30 succeeded, 90 refused with 429, in 3 of 3 runs.**

**Not measured / caveats:** real LLM/STT/TTS latency and provider rate limits; a database larger than ~15k rows; multi-node or managed Postgres; long soak (>30 s) and memory growth; sustained SSE fan-out (hundreds of simultaneous open streams); the Next.js web tier under load (only the API was loaded); network latency (everything is loopback). Treat the numbers as a regression baseline, not a capacity plan.
