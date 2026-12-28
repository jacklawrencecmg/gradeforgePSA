"""Short-lived, opt-in Smart capture snapshots. No database or billing writes."""
from hashlib import sha256
from secrets import token_hex
from threading import Lock, Timer
from time import monotonic

from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.concurrency import run_in_threadpool
from .cv.decode import decode

from . import accounts
from .intelligence.api import editor
from .smart_capture import PREVIEW_SLOTS

TTL = 900
LIMIT = 64 * 1024 * 1024
CAPACITY = 128 * 1024 * 1024


class Snapshots:
    def __init__(self):
        self.entries = {}
        self.lock = Lock()

    def save(self, owner, files):
        size = sum(len(data) for _, _, data in files)
        key = token_hex(32)
        with self.lock:
            used = sum(row[2] for row in self.entries.values() if row[0] != owner)
            if size > LIMIT or used + size > CAPACITY:
                raise HTTPException(507, "Temporary storage full. Keep this tab open.")
            for old, row in list(self.entries.items()):
                if row[0] == owner:
                    self.entries.pop(old)[4].cancel()
            timer = Timer(TTL, self.expire, args=(key,))
            timer.daemon = True
            self.entries[key] = (owner, monotonic()+TTL, size, files, timer)
            timer.start()
        return key

    def expire(self, key):
        with self.lock:
            self.entries.pop(key, None)

    def read(self, owner, key, delete=False):
        with self.lock:
            row = self.entries.get(key)
            if not row or row[0] != owner or row[1] <= monotonic():
                raise HTTPException(404, "Saved photos unavailable.")
            if delete:
                self.entries.pop(key)[4].cancel()
            return row[3]


def mount(app, cfg, acct, read_file, route):
    snapshots = Snapshots()
    admission = Lock()

    def owner(request, response):
        if not cfg.smart_capture:
            raise HTTPException(404)
        session = request.cookies.get(accounts.COOKIE_SESSION, "")
        user = acct.from_request(request) if acct else None
        if acct and session and not user:
            raise HTTPException(401, "Session expired.")
        return (editor(request, response), user["id"] if user else None,
                sha256(session.encode()).digest())

    @app.post("/api/smart/draft")
    async def save(request: Request, response: Response):
        scope = owner(request, response)
        if not admission.acquire(False):
            raise HTTPException(429, "Try saving again shortly.")
        try:
            files, seen, total = [], set(), 0
            async with request.form(max_files=len(PREVIEW_SLOTS), max_fields=1) as form:
                hint = ""
                for slot, photo in form.multi_items():
                    if slot == "card_hint" and isinstance(photo, str):
                        if len(photo) > 120 or not photo.isprintable():
                            raise HTTPException(400, "Invalid card name.")
                        hint = photo.strip()
                        continue
                    if slot not in PREVIEW_SLOTS or slot in seen or not hasattr(photo, "read"):
                        raise HTTPException(400, "Invalid capture slot.")
                    data = await read_file(photo)
                    if not data:
                        raise HTTPException(400, "Empty photograph.")
                    total += len(data)
                    if total > LIMIT:
                        raise HTTPException(413, "Temporary save is limited to 64 MB.")
                    if not await run_in_threadpool(lambda: decode(data) is not None):
                        raise HTTPException(400, "Choose a readable photo.")
                    seen.add(slot)
                    method = photo.filename if photo.filename in ("automatic","manual") else "library"
                    files.append((slot, method, data))
            if not files:
                raise HTTPException(400, "Choose photos first.")
            if hint:
                files.append(("card_hint", "text", hint.encode()))
            return dict(key=snapshots.save(scope, files), ttl=TTL, **route())
        finally:
            admission.release()

    @app.delete("/api/smart/draft")
    def discard(request: Request, response: Response):
        snapshots.read(owner(request, response), request.headers.get("X-Capture-Key"), True)
        return {"discarded": True}

    @app.get("/api/smart/draft")
    def restore(request: Request, response: Response):
        files = snapshots.read(owner(request, response), request.headers.get("X-Capture-Key"))
        boundary = token_hex(24)

        def parts():
            for slot, method, data in files:
                if slot == "card_hint":
                    yield f'--{boundary}\r\nContent-Disposition: form-data; name="card_hint"\r\n\r\n'.encode()
                    yield data + b"\r\n"
                    continue
                yield (f'--{boundary}\r\nContent-Disposition: form-data; name="{slot}"; '
                       f'filename="{method}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
                yield data
                yield b"\r\n"
            yield f"--{boundary}--\r\n".encode()
        return StreamingResponse(parts(), media_type="multipart/form-data; boundary="+boundary,
                                 headers={"X-Content-Type-Options":"nosniff", "Cache-Control":"private, no-store"})
