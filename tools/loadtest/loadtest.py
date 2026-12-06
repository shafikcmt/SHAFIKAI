"""Closed-loop load test: N virtual users, each signs up then loops a realistic mix for D seconds.

    python tools/loadtest/loadtest.py --base http://127.0.0.1:8000 --users 50 --duration 30

Uses the deterministic MockProvider (no AI cost). Prints per-endpoint latency percentiles, error
counts and throughput as JSON. Needs `pip install httpx`. Run against a non-production server only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import time
import uuid
from collections import defaultdict

import httpx

PASSWORD = "Str0ng-load-passphrase-1"


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


class Stats:
    def __init__(self):
        self.lat: dict[str, list[float]] = defaultdict(list)
        self.status: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        self.errors: dict[str, int] = defaultdict(int)

    def add(self, name: str, ms: float, code: int):
        self.lat[name].append(ms)
        self.status[name][code] += 1

    def summary(self, elapsed: float) -> dict:
        out = {}
        for name, vals in self.lat.items():
            codes = self.status[name]
            bad = sum(n for c, n in codes.items() if c >= 500 or c == 0)
            out[name] = {
                "n": len(vals),
                "p50_ms": round(pct(vals, 50), 1),
                "p95_ms": round(pct(vals, 95), 1),
                "p99_ms": round(pct(vals, 99), 1),
                "max_ms": round(max(vals), 1),
                "status": dict(codes),
                "server_errors": bad,
            }
        total = sum(len(v) for v in self.lat.values())
        out["_total"] = {
            "requests": total,
            "rps": round(total / elapsed, 1),
            "server_errors": sum(v["server_errors"] for k, v in out.items() if k != "_total"),
            "non_2xx_non_429": sum(
                n
                for per in self.status.values()
                for c, n in per.items()
                if not (200 <= c < 300) and c != 429
            ),
            "throttled_429": sum(per.get(429, 0) for per in self.status.values()),
        }
        return out


async def timed(stats: Stats, name: str, coro_factory):
    t = time.perf_counter()
    try:
        r = await coro_factory()
        code = r.status_code
    except Exception:
        r, code = None, 0
    stats.add(name, (time.perf_counter() - t) * 1000, code)
    return r


async def user_session(base: str, stop_at: float, stats: Stats, idx: int):
    async with httpx.AsyncClient(base_url=base, timeout=30) as c:
        async def csrf():
            r = await c.get("/api/auth/csrf/")
            return r.json()["csrfToken"]

        def hdr(tok):
            return {"X-CSRFToken": tok, "Referer": base + "/"}

        tok = await csrf()
        email = f"load-{uuid.uuid4().hex[:12]}@example.com"
        r = await timed(
            stats,
            "signup",
            lambda: c.post("/api/auth/signup/", json={"email": email, "password": PASSWORD, "first_name": f"U{idx}"}, headers=hdr(tok)),
        )
        if r is None or r.status_code != 201:
            return
        tok = await csrf()
        me = (await c.get("/api/auth/me/")).json()
        ws = me["workspaces"][0]["id"]
        w = f"/api/workspaces/{ws}"
        conv = None
        while time.monotonic() < stop_at:
            roll = random.random()
            if roll < 0.25:
                await timed(stats, "GET me", lambda: c.get("/api/auth/me/"))
            elif roll < 0.40:
                await timed(stats, "GET usage", lambda: c.get(f"{w}/usage/"))
            elif roll < 0.50:
                await timed(stats, "GET models", lambda: c.get(f"{w}/models/"))
            elif roll < 0.65:
                await timed(stats, "GET conversations", lambda: c.get(f"{w}/conversations/"))
            elif roll < 0.85:
                r = await timed(
                    stats,
                    "POST agent run",
                    lambda: c.post(f"{w}/agent/runs/", json={"content": "remind me to call mom"}, headers=hdr(tok)),
                )
            else:
                if conv is None:
                    r = await timed(stats, "POST conversation", lambda: c.post(f"{w}/conversations/", json={}, headers=hdr(tok)))
                    if r is not None and r.status_code == 201:
                        conv = r.json()["id"]
                if conv:
                    await timed(
                        stats,
                        "POST chat message (SSE)",
                        lambda: c.post(f"{w}/conversations/{conv}/messages/", json={"content": "hello there"}, headers=hdr(tok)),
                    )
            await asyncio.sleep(random.uniform(0.3, 1.2))  # think time


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--users", type=int, required=True)
    ap.add_argument("--duration", type=int, default=30)
    a = ap.parse_args()
    stats = Stats()
    start = time.monotonic()
    stop_at = start + a.duration
    await asyncio.gather(*(user_session(a.base, stop_at, stats, i) for i in range(a.users)))
    elapsed = time.monotonic() - start
    print(json.dumps({"users": a.users, "duration_s": round(elapsed, 1), "results": stats.summary(elapsed)}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
