from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import aiosqlite
import time
import os

DB_PATH = os.getenv("DB_PATH", "knowledge.db")

# Config (requests per window)
RATE_LIMITS = {
    "/chat":  {"limit": 30,  "window": 60},   # 30 req/min
    "/auth":  {"limit": 10,  "window": 60},   # 10 req/min
    "/keys":  {"limit": 20,  "window": 60},   # 20 req/min
    "default":{"limit": 100, "window": 60},   # 100 req/min
}

class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Determine which limit to apply
        path = request.url.path
        config = RATE_LIMITS.get("default")
        for prefix, cfg in RATE_LIMITS.items():
            if path.startswith(prefix):
                config = cfg
                break

        # Build rate limit key: IP + path prefix
        client_ip = request.client.host if request.client else "unknown"
        prefix_key = next((p for p in RATE_LIMITS if path.startswith(p) and p != "default"), "default")
        rl_key = f"{client_ip}:{prefix_key}"

        now = time.time()
        window = config["window"]
        limit = config["limit"]

        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    "SELECT count, window_start FROM rate_limits WHERE key = ?", (rl_key,)
                ) as cur:
                    row = await cur.fetchone()

                if row is None:
                    await db.execute(
                        "INSERT INTO rate_limits (key, count, window_start) VALUES (?, 1, ?)",
                        (rl_key, now)
                    )
                    count = 1
                else:
                    count, window_start = row
                    if now - window_start > window:
                        # Reset window
                        await db.execute(
                            "UPDATE rate_limits SET count = 1, window_start = ? WHERE key = ?",
                            (now, rl_key)
                        )
                        count = 1
                    else:
                        count += 1
                        await db.execute(
                            "UPDATE rate_limits SET count = ? WHERE key = ?",
                            (count, rl_key)
                        )
                await db.commit()
        except Exception:
            # If DB not ready yet, skip rate limiting
            count = 0

        if count > limit:
            return Response(
                content='{"detail":"Rate limit exceeded. Please slow down."}',
                status_code=429,
                headers={
                    "Content-Type": "application/json",
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "Retry-After": str(window),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - count))
        return response
