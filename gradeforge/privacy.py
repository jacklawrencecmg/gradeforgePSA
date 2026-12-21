"""Anonymous history is private even when billing is disabled."""
import hashlib
import os
import re
import sqlite3
from collections import deque
from time import monotonic

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .intelligence.api import COOKIE


def guest_digest(request):
    token = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    return hashlib.sha256(token.encode()).hexdigest()


def install(app, store, accounts, settings, admin_paths):
    hosted = settings.trust_proxy or bool(os.getenv("FLY_APP_NAME")) or os.getenv("GRADEFORGE_HOSTED") == "1"
    with store._conn() as conn:
        conn.execute("CREATE INDEX IF NOT EXISTS ci_owner ON ci_editors(capability_digest,analysis_id)")

    def owns(aid, digest):
        with sqlite3.connect(store.db) as conn:
            return conn.execute("SELECT 1 FROM ci_editors WHERE analysis_id=? AND capability_digest=?",
                                (aid,digest)).fetchone() is not None

    def deny(code, reason):
        return JSONResponse({"detail":reason}, status_code=code, headers={"Cache-Control":"private, no-store"})

    # Bounded per-worker admission. No IP addresses or request content retained.
    recent = deque()
    busy = 0

    @app.middleware("http")
    async def private_api(request, call_next):
        nonlocal busy
        path = request.scope["path"]
        if not path.startswith("/api/"):
            return await call_next(request)
        if request.method not in ("GET","HEAD","OPTIONS") and path != "/api/billing/webhook":
            origin = request.headers.get("origin")
            expected = str(request.base_url).rstrip("/")
            if settings.trust_proxy and request.headers.get("x-forwarded-proto") == "https":
                expected = "https://" + request.headers.get("host", "")
            if origin and origin != expected:
                return deny(403,"Cross-origin request blocked.")
            if request.headers.get("sec-fetch-site") == "cross-site":
                return deny(403,"Cross-site request blocked.")
        if hosted and path.startswith((*admin_paths, "/api/storage")) and path != "/api/dataset/vocab":
            user = accounts.from_request(request) if accounts else None
            if not user or not user["is_admin"]:
                return deny(403,"Administrator access required.")
        match = re.match(r"^/api/(?:history|valuation)/([^/]+)",path)
        if match and not accounts:
            digest = guest_digest(request)
            if not digest or not await run_in_threadpool(owns,match[1],digest):
                if path.endswith("/identity"):
                    return deny(403,"Use the browser that created this analysis.")
                return deny(404,"Unknown analysis id")
        if request.method == "POST" and path in (
                "/api/analyze", "/api/smart/check", "/api/smart/draft", "/api/batch", "/api/card/surface", "/api/photo/validate",
                "/api/centering/check-front", "/api/card/identify", "/api/card/compare"):
            if hosted and "content-length" not in request.headers:
                return deny(411, "Photo uploads require a known request size.")
            size = request.headers.get("content-length","0")
            if not size.isdecimal() or len(size)>10 or int(size)>256*1024*1024:
                return deny(413,"Upload exceeds the request limit.")
            if hosted and path in ("/api/analyze","/api/smart/check", "/api/smart/draft","/api/batch","/api/card/surface"):
                now = monotonic()
                while recent and recent[0] <= now-60:
                    recent.popleft()
                if busy >= 2 or len(recent) >= 30:
                    return deny(429,"Analysis busy. Retry in a moment.")
                busy += 1
                recent.append(now)
                try:
                    return await call_next(request)
                finally:
                    busy -= 1
        return await call_next(request)
