"""Usage-limit enforcement under concurrency: one workspace, many parallel requests.

Requires the server's free plan to have daily_messages == LIMIT (default 30) and ample tokens.
Passes only if EXACTLY `limit` requests succeed and the rest are refused with 429.
"""

import asyncio
import sys
import uuid

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 else 30
PARALLEL = int(sys.argv[3]) if len(sys.argv) > 3 else 120


async def main():
    async with httpx.AsyncClient(base_url=BASE, timeout=60, limits=httpx.Limits(max_connections=PARALLEL)) as c:
        tok = (await c.get("/api/auth/csrf/")).json()["csrfToken"]
        h = {"X-CSRFToken": tok, "Referer": BASE + "/"}
        email = f"race-{uuid.uuid4().hex[:10]}@example.com"
        r = await c.post("/api/auth/signup/", json={"email": email, "password": "Str0ng-race-passphrase-1"}, headers=h)
        assert r.status_code == 201, r.text
        ws = (await c.get("/api/auth/me/")).json()["workspaces"][0]["id"]
        h["X-CSRFToken"] = (await c.get("/api/auth/csrf/")).json()["csrfToken"]
        rs = await asyncio.gather(
            *(c.post(f"/api/workspaces/{ws}/agent/runs/", json={"content": "hi"}, headers=h) for _ in range(PARALLEL))
        )
        codes = [x.status_code for x in rs]
        ok, limited, other = codes.count(201), codes.count(429), len(codes) - codes.count(201) - codes.count(429)
        usage = (await c.get(f"/api/workspaces/{ws}/usage/")).json()
        print({"parallel": PARALLEL, "limit": LIMIT, "succeeded": ok, "limited_429": limited, "other": other, "usage": usage["daily_messages"]})
        assert ok == LIMIT and other == 0, "LIMIT NOT ENFORCED EXACTLY"
        print("PASS")


asyncio.run(main())
