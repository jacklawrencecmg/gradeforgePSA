"""FastAPI application: upload, analyze, history, outcomes, PDF reports, batch."""
from __future__ import annotations

from .photo_quality_validator import validate_photo
from .card_intelligence import identify_card, compare_cards
from .centering_side import inspect_centering_front
from .intelligence import api as intelligence_api
from .surface_research import reconstruct
from .evidence_backend import evidence_task
from .vision_runtime import readiness as vision_readiness

import io
import hashlib
import sqlite3
import json
import os
import cv2
import re
import time
import uuid
import zipfile
from pathlib import Path

from fastapi import Request, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exception_handlers import http_exception_handler
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from . import __version__
from .analyze import analyze_card
from .gem import FINISHES
from .report import build_pdf
from .standards import available_versions, load_standards
from .storage import Store
from . import privacy as privacy_guard
from . import accounts as acc_mod, billing, dataset_api, shots
from .config import Settings, load_env_file
from .storage_manager import get_storage_manager
from .progress_tracker import get_progress_tracker


MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_BATCH_CARDS = 100
MAX_ZIP_UNCOMPRESSED = 600 * 1024 * 1024
STATIC = Path(__file__).parent / "static"
IMG_RE = re.compile(r"^(?P<card>.+?)_(?P<side>front|back)\.(jpg|jpeg|png|webp|bmp|tif|tiff)$", re.I)



def _analysis_route() -> dict[str, str]:
    """Fly keeps progress in-process and SQLite on the machine's own volume."""
    machine = os.environ.get("FLY_MACHINE_ID", "")
    return {"analysis_instance": machine} if re.fullmatch(r"[0-9a-f]{14}", machine) else {}


class PerformanceMiddleware(BaseHTTPMiddleware):
    """Add performance optimization headers"""
    
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        path = request.url.path
        
        # Dynamic API responses (particularly progress) must never be served stale.
        if path.startswith('/api/'):
            response.headers['Cache-Control'] = 'private, no-store'
        elif path.startswith('/static/') and path.endswith(('.css', '.js', '.svg', '.png', '.jpg', '.jpeg', '.webp', '.gif')):
            # Asset filenames are not content hashed, so immutable caching is unsafe.
            response.headers['Cache-Control'] = 'public, max-age=0, must-revalidate'
            response.headers['X-Content-Type-Options'] = 'nosniff'
        else:
            response.headers['Cache-Control'] = 'private, no-store'

        # Security headers
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        
        # Enable compression
        response.headers.add_vary_header('Accept-Encoding')
        
        return response

class Review(BaseModel):
    action: str
    reviewer: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=1000)
    evidence_keys: list[str] = Field(default_factory=list, max_length=20)
    severity: str | None = None


class ManualFinding(BaseModel):
    box: list[float] = Field(min_length=4, max_length=4)
    target: str
    severity: str = "minor"
    note: str = Field(max_length=1000)
    reviewer: str = Field(default="", max_length=80)


class Outcome(BaseModel):
    psa_grade: int = Field(ge=1, le=10)
    note: str = Field(default="", max_length=500)
    qualifier: str | None = Field(default=None, max_length=8)           # OC, MK, ST, PD, OF, MC
    pre_submission_photos: bool = False                                    # must be explicitly true to count as training data
    submitted_on: str | None = Field(default=None, max_length=20)
    service: str | None = Field(default=None, max_length=40)
    cert: str | None = Field(default=None, max_length=20)
    excluded: bool = False
    exclude_reason: str = Field(default="", max_length=200)


async def _read(upload: UploadFile | None, *, archive=False) -> bytes | None:
    if upload is None or not upload.filename:
        return None
    mime=(upload.content_type or "").lower().split(";")[0]
    if not archive and mime and not (mime.startswith("image/") or mime=="application/octet-stream"):
        raise HTTPException(415,"Choose a supported photo file.")
    data = await upload.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, f"File exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB")
    return data or None


def _matches_front(front, back):
    """Conservative flip warning only. Dissimilarity never verifies a reverse."""
    # Compare rectified artwork, not the common tabletop or card outline.
    # High correlation alone would reject similar designs. Require local
    # agreement too, so a distinct printed panel can disprove a match.
    def artwork(image):
        small = cv2.resize(image, (192, 269), interpolation=cv2.INTER_AREA)
        return cv2.GaussianBlur(small, (7, 7), 1.5)[12:-12, 12:-12]
    reference, candidate = artwork(front), artwork(back)
    if max(cv2.meanStdDev(reference)[1].ravel()) < 8:
        return False  # Too little structure to infer a duplicate from appearance.
    for view in (candidate, cv2.flip(candidate, -1)):
        similarity = cv2.matchTemplate(reference, view, cv2.TM_CCOEFF_NORMED)[0, 0]
        if similarity >= .995 and cv2.boxFilter(cv2.absdiff(reference, view), -1, (9, 9)).max() <= 8:
            return True
    return False


ADMIN_ONLY = ("/api/dataset", "/api/gem", "/api/comparison", "/api/admin")
HISTORY_RE = re.compile(r"^/api/(?:history|valuation)/([^/]+)(/|$)")


class Credentials(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)
    code: str = Field(default="", max_length=64)


def create_app(data_dir: str | Path | None = None, settings: Settings | None = None, stripe: billing.Stripe | None = None) -> FastAPI:
    app = FastAPI(title="GemGradeIQ", version=__version__)
    app.add_middleware(PerformanceMiddleware)
    store = Store(Path(data_dir) if data_dir else None)
    cfg = settings or Settings.from_env()
    acct = acc_mod.Accounts(store.dir, cfg) if cfg.paywall else None
    from . import learning
    store.registry_only = bool(cfg.paywall or cfg.trust_proxy or os.getenv("FLY_APP_NAME") or os.getenv("GRADEFORGE_HOSTED")=="1")
    learning.mount(app,store,acct)
    intelligence_api.mount(app, store, acct)
    privacy_guard.install(app, store, acct, cfg, ADMIN_ONLY)
    from . import capture_drafts
    capture_drafts.mount(app, cfg, acct, _read, _analysis_route)
    storage_mgr = get_storage_manager(store.dir)  # Start automatic cleanup
    pay = stripe or billing.Stripe(cfg.stripe_secret, cfg.stripe_price_id, cfg.price_cents, cfg.currency, per_grade_cents=cfg.per_grade_cents)

    def set_cookie(request: Request, response: Response, name: str, value: str, days: int = 365):
        response.set_cookie(name, value, max_age=days * 86400, httponly=True, samesite="lax", secure=acct.secure(request), path="/")

    def deny(code: str, message: str, status: int = 402):
        raise HTTPException(status, detail={"code": code, "message": message, "price": cfg.price_label})

    if acct:
        @app.middleware("http")
        async def guard(request: Request, call_next):
            path = request.url.path
            if path in ("/", "/admin") and request.method == "GET":
                try:
                    acct.log_visit(request)
                except Exception:
                    pass
            if path.startswith("/api/"):
                if request.method not in ("GET", "HEAD", "OPTIONS") and path != "/api/billing/webhook":
                    origin = request.headers.get("origin")
                    if origin and origin.split("://", 1)[-1] != request.headers.get("host", ""):
                        return JSONResponse({"detail": "Cross-site request blocked."}, status_code=403)
                user = acct.from_request(request)
                if path.startswith(ADMIN_ONLY) and cfg.admin_emails and path != "/api/dataset/vocab" and not (user and user["is_admin"]):
                    return JSONResponse({"detail": "Administrator access only."}, status_code=403 if user else 401)
                m = HISTORY_RE.match(path)
                if m and not acct.can_access(m.group(1), request, user):
                    return JSONResponse({"detail": "Unknown analysis id"}, status_code=404)
            return await call_next(request)

        @app.get("/api/me")
        def me(request: Request):
            u = acct.from_request(request)
            return {"paywall": True, "price": cfg.price_label, "billing_ready": cfg.billing_configured,
                    "per_grade": cfg.per_grade_label, "packs": [{"qty": q, "total": f"${q * cfg.per_grade_cents / 100:.2f}"} for q in cfg.credit_packs],
                    "free_available": (not u) and acct.free_available(request),
                    "user": ({"email": u["email"], "subscribed": u["subscribed"], "status": u["sub_status"], "period_end": u["period_end"],
                             "is_admin": u["is_admin"], "credits": u["credits"], "can_manage": bool(u["stripe_customer"])} if u else None)}

        def _login_response(request, response, u):
            set_cookie(request, response, acc_mod.COOKIE_SESSION, acct.new_session(u["id"]), acc_mod.SESSION_DAYS)
            acct.claim_anon(request.cookies.get(acc_mod.COOKIE_ANON), u["id"])
            return {"ok": True, "email": u["email"], "subscribed": u["subscribed"]}

        @app.get("/api/admin/stats")
        def admin_stats(days: int = 30, tz: int = 0):
            return acct.stats(store, days, tz)

        @app.get("/api/admin/grades.csv")
        def admin_csv(tz: int = 0):
            import csv
            s = acct.stats(store, 365, tz, recent=100000)
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["time_utc", "card", "who", "source", "country", "referrer", "verdict", "best_possible", "floor", "most_likely", "actual_psa", "analysis_id"])
            for r in s["recent"]:
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(r["ts"])), r["card"], r["who"], r["source"], r["country"], r["referrer"], r["verdict"],
                            r["best_possible"], r["floor"], r["most_likely"], r["actual_psa"], r["analysis_id"]])
            return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="gradeforge_grades.csv"'})

        @app.post("/api/auth/signup")
        def signup(body: Credentials, request: Request, response: Response):
            try:
                return _login_response(request, response, acct.signup(body.email, body.password, request, body.code))
            except acc_mod.AuthError as e:
                raise HTTPException(e.status, e.message)

        @app.post("/api/auth/login")
        def login(body: Credentials, request: Request, response: Response):
            try:
                return _login_response(request, response, acct.login(body.email, body.password, request))
            except acc_mod.AuthError as e:
                raise HTTPException(e.status, e.message)

        @app.post("/api/auth/logout")
        def logout(request: Request, response: Response):
            acct.end_session(request.cookies.get(acc_mod.COOKIE_SESSION))
            response.delete_cookie(acc_mod.COOKIE_SESSION, path="/")
            return {"ok": True}
        @app.post("/api/auth/reset-password")
        def reset_password(body: Credentials):
            """Reset admin password with setup code"""
            try:
                result = acct.reset_admin_password(body.email, body.code)
                return result
            except acc_mod.AuthError as e:
                raise HTTPException(e.status, e.message)

        def _base(request: Request) -> str:
            return cfg.base_url or str(request.base_url).rstrip("/")

        @app.post("/api/billing/checkout")
        def checkout(request: Request):
            u = acct.from_request(request)
            if not u:
                raise HTTPException(401, "Log in or create an account first.")
            if u["subscribed"]:
                raise HTTPException(409, "This account is already subscribed.")
            try:
                s = pay.checkout(u, f"{_base(request)}/?checkout=success&session_id={{CHECKOUT_SESSION_ID}}", f"{_base(request)}/?checkout=cancel")
            except billing.BillingError as e:
                raise HTTPException(e.status, e.message)
            return {"url": s["url"]}

        @app.post("/api/billing/credits")
        def buy_credits(request: Request, qty: int = 1):
            u = acct.from_request(request)
            if not u:
                raise HTTPException(401, "Log in or create an account first.")
            if qty not in cfg.credit_packs:
                raise HTTPException(400, "Choose one of the offered packs.")
            try:
                s = pay.checkout_credits(u, qty, f"{_base(request)}/?checkout=success&session_id={{CHECKOUT_SESSION_ID}}", f"{_base(request)}/?checkout=cancel")
            except billing.BillingError as e:
                raise HTTPException(e.status, e.message)
            return {"url": s["url"]}

        @app.post("/api/billing/portal")
        def portal(request: Request):
            u = acct.from_request(request)
            if not u or not u["stripe_customer"]:
                raise HTTPException(404, "No billing account yet.")
            try:
                return {"url": pay.portal(u["stripe_customer"], _base(request))["url"]}
            except billing.BillingError as e:
                raise HTTPException(e.status, e.message)

        @app.post("/api/billing/confirm")
        def confirm(request: Request, session_id: str):
            """Called when the customer returns from Stripe: asks Stripe directly, so access starts even before the webhook arrives."""
            u = acct.from_request(request)
            if not u:
                raise HTTPException(401, "Log in first.")
            try:
                s = pay.get_checkout_session(session_id)
            except billing.BillingError as e:
                raise HTTPException(e.status, e.message)
            if s.get("client_reference_id") != u["id"] or s.get("mode") not in ("subscription", "payment"):
                raise HTTPException(403, "That checkout belongs to a different account.")
            if s.get("mode") == "payment":
                md = s.get("metadata") or {}
                qty = int(md.get("qty") or 0)
                if s.get("payment_status") == "paid" and md.get("kind") == "credits" and 0 < qty <= 100:
                    acct.add_credits(u["id"], qty, s.get("id", ""))
                nu = acct.user(u["id"])
                return {"subscribed": bool(nu["subscribed"]), "credits": nu["credits"]}
            sub = s.get("subscription")
            if isinstance(sub, dict) and sub.get("status") in acc_mod.ACTIVE:
                acct.set_subscription(u["id"], customer=s.get("customer"), sub=sub.get("id"), status=sub["status"], period_end=billing.period_end(sub))
            return {"subscribed": bool(acct.user(u["id"])["subscribed"])}

        @app.post("/api/billing/webhook")
        async def webhook(request: Request):
            payload = await request.body()
            try:
                event = billing.verify_webhook(payload, request.headers.get("stripe-signature", ""), cfg.stripe_webhook_secret)
            except billing.BillingError as e:
                raise HTTPException(e.status, e.message)
            return {"result": billing.apply_event(acct, event)}
    else:
        @app.get("/api/me")
        def me_open():
            return {"paywall": False}

    @app.get("/api/health")
    def health():
        data = {"status": "ok", "version": __version__, "standards_versions": available_versions()}
        revision = os.environ.get("GRADEFORGE_BUILD_REVISION", "")
        if re.fullmatch("[0-9a-f]{40}", revision):
            data["revision"] = revision
        return data
    
    @app.get("/api/storage/status")
    def storage_status():
        """Get disk space and cleanup statistics."""
        return storage_mgr.status()

    @app.post("/api/storage/cleanup")
    def trigger_cleanup():
        """Manually trigger evidence cleanup."""
        result = storage_mgr.cleanup_old_evidence(force=True)
        return {"status": "cleaned", "details": result}

    @app.get("/api/smart")
    def smart_available():
        options = {"enabled": cfg.smart_capture, "default": cfg.smart_capture and cfg.smart_default}
        if cfg.smart_capture and cfg.adaptive_profiles:
            options["adaptive_profiles"] = True
        return options

    from threading import BoundedSemaphore
    preview_capacity = BoundedSemaphore(1)
    # A browser abort does not stop a running OpenCV operation. Hold the
    # permit inside the worker until it really exits, even on disconnect.
    capture_capacity = BoundedSemaphore(2)

    def inspection_scope(request, response, existing=None):
        # Keep cache keys distinct from tokens used to authorize report access.
        browser = existing or intelligence_api.editor(request, response)
        session = request.cookies.get(acc_mod.COOKIE_SESSION, "")
        user = acct.from_request(request) if acct else None
        return hashlib.sha256(f"inspection:{id(store)}:{browser}:{session}:{user and user['id']}".encode()).digest()

    @app.post("/api/smart/check")
    async def smart_check(request: Request, response: Response):
        from .smart_capture import PREVIEW_SLOTS, preview
        if not cfg.smart_capture:
            raise HTTPException(404, "Smart capture is disabled.")
        if not preview_capacity.acquire(blocking=False):
            raise HTTPException(429, "Photo check busy. Retry shortly.")
        try:
            return await check_photos(request, PREVIEW_SLOTS, preview, inspection_scope(request,response))
        finally:
            preview_capacity.release()

    async def check_photos(request, slots, preview, scope):
        files = {}
        experience, camera = "flat", None
        async with request.form(max_files=len(slots), max_fields=5) as form:
            for key, upload in form.multi_items():
                if key in ("finish", "identify", "profiles", "experience", "camera") and isinstance(upload, str):
                    if key == "experience":
                        experience = upload[:16]
                    elif key == "camera":
                        try:
                            parsed = json.loads(upload[:800])
                        except json.JSONDecodeError:
                            parsed = None
                        camera = parsed if isinstance(parsed, dict) else None
                    continue
                if key not in slots or key in files or not hasattr(upload, "read"):
                    raise HTTPException(400, "Check the selected views.")
                data = await _read(upload)
                if not data:
                    raise HTTPException(400, "Empty photo.")
                if sum(map(len, files.values())) + len(data) > 180 * 1024 * 1024:
                    raise HTTPException(413, "Photo set exceeds preview capacity.")
                files[key] = data
            for key in files:
                side = "back" if key.startswith("back_") else "front"
                if side+"_full" not in files:
                    raise HTTPException(400, "Include the full photo for this side.")
            if not files:
                raise HTTPException(400, "Choose a photo.")
            advice = await run_in_threadpool(preview, files, store.intelligence,
                                            str(form.get("finish", ""))[:80], form.get("identify") == "1", scope,
                                            str(form.get("profiles", ""))[:512].split("|"),
                                            experience=experience, camera=camera)
        advice["slots"] = sorted(files)
        print(json.dumps(dict(event="smart_check", sides=sorted(advice["sides"]), photos=len(files), seconds=advice["seconds"], reused=advice["reused"],
                              suggestions=sum(len(v["suggestions"]) for v in advice["sides"].values()))), flush=True)
        return advice

    @app.post("/api/analyze/start")
    async def analyze_start(request: Request, response: Response, total_photos: int = 2):
        """Create a new analysis progress tracker."""
        if not acct:
            intelligence_api.editor(request, response)
        elif not request.cookies.get(acc_mod.COOKIE_ANON) and not acct.from_request(request):
            set_cookie(request, response, acc_mod.COOKIE_ANON, uuid.uuid4().hex)
        progress_tracker = get_progress_tracker()
        analysis_id = progress_tracker.create_progress(total_photos=max(1, min(100, total_photos)))
        return {"analysis_id": analysis_id, "total_features": progress_tracker.get_progress(analysis_id).total_features,
                **_analysis_route()}

    @app.get("/api/analyze/{analysis_id}/progress")
    async def analyze_progress(analysis_id: str):
        """Get current analysis progress."""
        progress_tracker = get_progress_tracker()
        progress = progress_tracker.get_progress(analysis_id)
        if not progress:
            raise HTTPException(404, "Analysis not found")
        return progress.to_dict()

    @app.get("/api/photo-guide")
    def photo_guide():
        return {"headers": shots.HEADERS, "howto": shots.HOWTO, "why": shots.WHY}

    @app.post("/api/photo/validate")
    async def validate_photo_endpoint(photo: UploadFile = File(...), photo_type: str = Form("close_up")):
        """Validate a single photo's quality before analysis."""
        photo_bytes = await _read(photo)
        if photo_bytes is None:
            raise HTTPException(400, "Photo file is required or too large.")
        try:
            result = await run_in_threadpool(validate_photo, photo_bytes, photo_type)
            score = result["quality_score"]
            result["quality_class"] = ("Unusable" if not result["metrics"] or score<35 else
                                       "Excellent" if score>=85 else "Acceptable" if score>=65 else "Marginal")
            return result
        except Exception as e:
            error_msg = "Photo validation failed."
            raise HTTPException(500, detail={"code": "validation_error", "message": error_msg})

    @app.post("/api/photo/capture-check")
    async def capture_check(request: Request, response: Response, scan: bool = Form(False), photo: UploadFile = File(...), slot: str = Form(...),
                            primary: UploadFile | None = File(None)):
        """Use the grading pipeline itself; no stored analysis or grade."""
        from .capture_validation import explain, full_view
        from .smart_capture import PREVIEW_SLOTS, inputs_for
        from .cv.pipeline import analyze_side, duplicate_roles
        from .cv.quality import MIN_PX_ANY
        if slot not in PREVIEW_SLOTS:
            raise HTTPException(400, "Unknown photo slot")
        data = await _read(photo)
        if not data:
            raise HTTPException(400, "Photo required")
        side = "back" if slot.startswith("back_") else "front"
        full = side + "_full"
        files = {slot: data}
        check_flip = slot == "back_full" and primary is not None
        front = await _read(primary) if check_flip else None
        if slot != full:
            reference = await _read(primary) if primary else None
            if not reference:
                return explain(slot, dict(accepted=False, reason_code="missing_primary", reason="Capture the full card first to verify this region."))
            files[full] = reference
        inputs = inputs_for(files, side)
        # Reuse only exact, scoped intermediates. No identity or grade is cached.
        scope = inspection_scope(request, response) if cfg.smart_capture else None
        def inspect():
            primary_view = []
            def remember(_side, rect, quality, checks):
                primary_view.append((rect, quality, checks))
            identify = scan and cfg.smart_capture and slot == "front_full"
            inventory = {"front": (front, [], []), "back": inputs} if check_flip else {side: inputs}
            duplicates = duplicate_roles(inventory)[side]
            repeated = dict(accepted=False, reason_code="duplicate_front",
                            reason="This matches the front photo. Flip your card and show the back.")
            if check_flip and "primary" in duplicates:
                return repeated
            front_rect = None
            if check_flip:
                from .card_intelligence import _card
                try:
                    if not front:
                        raise ValueError("Empty reference")
                    front_rect, _ = _card(front, 384)
                except (ValueError, cv2.error):
                    return dict(accepted=False, reason_code="front_unavailable",
                                reason="Front photo unavailable for comparison. Check your front photo.")
            result, _ = analyze_side(*inputs[:1], side, *inputs[1:],
                duplicates=duplicates, preview_only=True,
                on_primary=remember if identify or check_flip else None, reuse_scope=scope)
            if not result.get("ok"):
                return dict(accepted=False, reason_code="outline", reason=result.get("reason") or "Show all four edges against a contrasting background.")
            quality = result["quality"]
            glare = result["surface"]["glare"]
            if slot == full:
                code, reason = full_view(quality, glare)
                accepted = code == "ready"
                extra = {}
                if accepted and check_flip and primary_view and _matches_front(front_rect, primary_view[0][0]):
                    return repeated
                if identify and primary_view:
                    from .smart_capture import scan_front
                    try:
                        extra["scan"] = scan_front(store.intelligence, *primary_view[0])
                    except (RuntimeError, ValueError, OSError, KeyError, TypeError, cv2.error, sqlite3.Error):
                        extra["scan"] = {"scan_status": "unavailable"}
                return dict(**extra, accepted=accepted, quality=quality, glare={k: glare[k] for k in ("border_overexposed", "clipped_fraction")},
                            reason_code=code, reason=reason)
            registration = result.get("registration") or {}
            lighting = slot.startswith("angled_") or slot == "back_light_1"
            matches = registration.get("lighting" if lighting else "macros", [])
            match = matches[0] if matches else {}
            accepted = bool(match.get("ok") if lighting else match.get("registered") and match.get("slot_valid", False))
            role = "light1" if lighting else "macro1"
            row = next((r for r in result.get("view_analysis", []) if r["role"] == role), {})
            checks = row.get("checks", {})
            def measured(key):
                item = checks.get(key, {})
                return item.get("value") if item.get("status") == "evaluated" else None
            optics = {k: measured(k) for k in ("width_px", "height_px", "laplacian_variance",
                                                "highlight_fraction", "shadow_fraction")}
            # Full-view registration can enlarge a small upload to the primary
            # canvas. Both the source and inspected view must support detail.
            native = row.get("source_resolution")
            optical_ok = (all(v is not None for v in optics.values()) and
                          min(optics["width_px"], optics["height_px"]) >= MIN_PX_ANY and
                          (native is None or min(native) >= MIN_PX_ANY) and
                          optics["laplacian_variance"] >= 20 and
                          optics["highlight_fraction"] <= .10 and optics["shadow_fraction"] <= .35)
            accepted = accepted and bool(row.get("usable")) and optical_ok
            if lighting and accepted:
                stack = registration.get("lighting_stack") or {}
                comparison = stack.get("illumination", {}).get(role, {})
                verified = bool(stack.get("diversity_ok") and comparison.get("directional")
                                and row.get("landmark_validation", {}).get("verified"))
                return dict(accepted=verified, optics=optics, source_resolution=native,
                            reason_code="ready" if verified else "lighting_diversity",
                            lighting=comparison, reason="" if verified else
                            "Keep the card flat and move the light to a different side.")
            return dict(accepted=accepted, optics=optics, source_resolution=native,
                        reason_code="ready" if accepted else "registration" if not match.get("ok" if lighting else "registered") else "region_unverified",
                        reason="" if accepted else
                        "Region registration or optical detail is insufficient. Include surrounding artwork, refocus and adjust lighting.")

        def bounded_inspect():
            if not capture_capacity.acquire(blocking=False):
                raise HTTPException(429, "Photo check busy. Your photo can still be reviewed during analysis.")
            try:
                return inspect()
            finally:
                capture_capacity.release()

        return explain(slot, await run_in_threadpool(bounded_inspect))

    @app.post("/api/centering/check-front")
    async def check_centering_front(photo: UploadFile = File(...)):
        """Verify the front-side cues without creating a stored analysis."""
        data = await _read(photo)
        if not data:
            raise HTTPException(400, "A front photo is required.")
        try:
            return await run_in_threadpool(inspect_centering_front, data)
        except (ValueError, cv2.error):
            return {"side": "unknown", "reason": "The complete card could not be located. Retake a clear front photo."}

    @app.post("/api/card/identify")
    async def card_identify(photo: UploadFile = File(...)):
        data = await _read(photo)
        if not data:
            raise HTTPException(400, "Photo required")
        try:
            observed = await run_in_threadpool(identify_card, data)
            if observed.get("recognized_lines"):
                observed["identification"] = store.intelligence.lookup(" ".join(observed["recognized_lines"]))
            return observed
        except (ValueError, cv2.error) as exc:
            raise HTTPException(422, "Card could not be inspected. Retake a clear full-card photo.") from exc

    @app.post("/api/card/compare")
    async def card_compare(photo: UploadFile = File(...), reference: UploadFile = File(...)):
        first, second = await _read(photo), await _read(reference)
        if not first or not second:
            raise HTTPException(400, "Both images are required")
        try:
            return await run_in_threadpool(compare_cards, first, second)
        except (ValueError, cv2.error) as exc:
            raise HTTPException(422, "Both full-card views must be clear and measurable.") from exc

    @app.get("/api/card/vision-readiness")
    def card_vision_readiness():
        return vision_readiness()

    @app.post("/api/card/surface")
    async def card_surface(right: UploadFile = File(...), left: UploadFile = File(...),
                           bottom: UploadFile = File(...), top: UploadFile = File(...)):
        photos = [await _read(p) for p in (right, left, bottom, top)]
        if not all(photos):
            raise HTTPException(400, "Four calibrated directional-light images are required")
        try:
            return await run_in_threadpool(reconstruct, photos)
        except (ValueError, cv2.error) as exc:
            raise HTTPException(422, "Surface reconstruction could not be completed") from exc

    @app.get("/api/standards")
    def standards():
        std = load_standards()
        return {"meta": std.meta(), "grades": std.data["grades"], "leeway_note": std.data.get("leeway_note")}

    def analysis_response(payload, response):
        # Stored reports already passed strict JSON serialization at publication.
        # Avoid recursively rebuilding large landmark arrays on the event loop.
        result = JSONResponse(payload)
        result.raw_headers.extend(response.raw_headers)  # preserve every Set-Cookie
        return result

    @app.get("/api/analyze/result")
    def completed_analysis(request: Request, response: Response):
        """Recover a lost response. An attempt key alone never grants report access."""
        key = request.headers.get("Idempotency-Key", "")
        missing = HTTPException(404, "No completed report available.")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{24,96}", key):
            raise missing
        aid = store.completed_attempt(hashlib.sha256(key.encode()).hexdigest())
        if not aid:
            raise missing
        allowed = (acct.can_access(aid, request, acct.from_request(request)) if acct else
                   store.guest_owns(aid, intelligence_api.editor(request, response)))
        if not allowed:
            raise missing
        saved = store.get_public(aid)
        if not saved:
            raise missing
        return analysis_response({"id": aid, "label": saved["label"],
                                  **saved["result"], **_analysis_route()}, response)

    @app.post("/api/analyze")
    async def analyze(request: Request, response: Response, front: UploadFile = File(...), back: UploadFile | None = File(None),
                      front_light: list[UploadFile] = File(default=[]), back_light: list[UploadFile] = File(default=[]),
                      front_macro: list[UploadFile] = File(default=[]), back_macro: list[UploadFile] = File(default=[]),
                      label: str = Form(""), card_description: str = Form("unknown")):
        fb = await _read(front)
        if fb is None:
            raise HTTPException(400, "A front image is required.")
        bb = await _read(back)
        ticket = claim = None
        user = acct.from_request(request) if acct else None
        try:
            async def many(files, cap):
                got = []
                for u in files[:cap]:
                    d = await _read(u)
                    if d:
                        got.append(((u.filename or "photo")[:120], d))
                return got

            async def named(files, cap):
                out = []
                for i, u in enumerate(files[:cap]):
                    d = await _read(u)
                    if d:
                        out.append(((u.filename or f"macro{i + 1}")[:120], d))
                return out

            fl_n, bl_n = await many(front_light, 4), await many(back_light, 4)
            fl, bl = [d for _, d in fl_n], [d for _, d in bl_n]
            fm, bm = await named(front_macro, 6), await named(back_macro, 6)
            # photos uploaded under a named close-up category: shot__<front|back>__<slot>
            form = await request.form()
            per_side = {"front": fm, "back": bm}
            counts: dict = {}
            for key, val in form.multi_items():
                parts = key.split("__")
                if len(parts) != 3 or parts[0] != "shot" or parts[1] not in per_side or parts[2] not in shots.CLOSEUP_SLOTS or not hasattr(val, "read"):
                    continue
                side_k, slot = parts[1], parts[2]
                counts[(side_k, slot)] = counts.get((side_k, slot), 0) + 1
                if counts[(side_k, slot)] > (shots.SURFACE_MAX if slot == "surface" else 1):
                    continue
                d = await _read(val)
                if d:
                    per_side[side_k].append(((val.filename or slot)[:120], d, slot))
            uploads = {"front": {"primary": front.filename, "lights": [n for n, _ in fl_n]},
                       "back": {"primary": back.filename if back else None, "lights": [n for n, _ in bl_n]}}
            traits = {"finish": card_description if card_description in FINISHES else "unknown"}
            # Get progress ID from query params if provided
            progress_id = request.query_params.get("progress_id")
            
            # Count the actual multipart uploads before accepting a reservation.
            files = [(k, v) for k, v in form.multi_items() if getattr(v, "filename", None)]
            received = 1 + bool(bb) + len(fl) + len(bl) + len(fm) + len(bm)
            if len(files) != received:
                raise HTTPException(400, "A photo is empty, duplicated in a slot or unsupported. Check your selection.")
            submission = {"mode": "unspecified", "methods": {}}
            if "capture_inventory" in form:
                try:
                    inventory = json.loads(form["capture_inventory"])
                    if not isinstance(inventory, dict) or len(inventory) != received:
                        raise ValueError()
                    fields = []
                    for slot, method in inventory.items():
                        if method not in ("automatic", "manual", "library", "unknown"):
                            raise ValueError()
                        if slot in ("angled_1", "angled_2"):
                            fields.append("front_light")
                        elif slot == "back_light_1":
                            fields.append("back_light")
                        elif slot == "detail":
                            fields.append("shot__front__surface")
                        elif re.fullmatch(r"(front|back)_(full|closeup|corner_(tl|tr|bl|br)|edge_(top|bottom|left|right))", slot):
                            side, part = slot.split("_", 1)
                            fields.append(side if part == "full" else side+"_macro" if part == "closeup"
                                          else f"shot__{side}__{part}")
                        else:
                            raise ValueError()
                    if sorted(fields) != sorted(k for k, _ in files):
                        raise ValueError()
                except (TypeError, ValueError, RecursionError):
                    raise HTTPException(400, "Photo selection changed. Check your photos and resubmit.")
                submission = {"methods": inventory, "second_only": "angled_2" in inventory and "angled_1" not in inventory,
                              "mode": "partial" if form.get("analysis_mode") == "partial" else "comprehensive"}
            if form.get("analysis_mode") == "smart":
                if not cfg.smart_capture or not bb or not submission["methods"]:
                    raise HTTPException(400, "Smart Analysis needs the front and back.")
                submission["mode"] = "smart"
            editor = None if acct else intelligence_api.editor(request,response)
            reuse = inspection_scope(request, response, editor) if submission["mode"] == "smart" else editor
            key = request.headers.get("Idempotency-Key")
            if key:
                if not re.fullmatch(r"[a-zA-Z0-9_-]{24,96}", key):
                    raise HTTPException(400, "Invalid retry reference.")
                token = hashlib.sha256(key.encode()).hexdigest()
                parts = [("front", fb), ("back", bb)] + [("front_light", d) for d in fl] + [("back_light", d) for d in bl]
                for side, items in per_side.items():
                    parts.extend((side+"_"+(item[2] if len(item)>2 else "macro"), item[1]) for item in items)
                digest = hashlib.sha256(json.dumps([submission, label, traits], sort_keys=True).encode())
                for slot, data in parts:
                    digest.update(slot.encode())
                    digest.update(hashlib.sha256(data or b"").digest())
                previous = await run_in_threadpool(store.claim_attempt, token, digest.hexdigest())
                if previous is not None:
                    print(json.dumps(dict(event="analysis_retry", state="saved" if previous else "conflict")), flush=True)
                    if previous and (acct.can_access(previous, request, user) if acct else store.guest_owns(previous, editor)):
                        saved = await run_in_threadpool(evidence_task, store.get_public, previous)
                        if saved:
                            return await run_in_threadpool(analysis_response, {"id": previous, "label": saved["label"], **saved["result"], **_analysis_route()}, response)
                    raise HTTPException(409, "This request is already in progress or unavailable. Check saved reports before retrying.")
                claim = token
            if acct:
                try:
                    ticket = acct.reserve(request)
                except acc_mod.Paywall as e:
                    deny(e.code, e.message)
            from .publication_gate import capture
            selected_model, authorization = await run_in_threadpool(evidence_task, capture, store)
            reliability = await run_in_threadpool(evidence_task, store.reliability)
            result, arts = await run_in_threadpool(analyze_card, fb, bb, fl or None, bl or None, per_side["front"] or None, per_side["back"] or None, None, traits,
                                                   selected_model, reliability, progress_id, store.intelligence, label, reuse, submission)
            if selected_model is not None and await run_in_threadpool(evidence_task, store.load_model) != selected_model:
                raise HTTPException(409,"Model authorization changed during analysis; retry required")
            # This preference describes collection only. Never use it for billing,
            # gate selection, grade calculation or the analysis retry key.
            strategy = request.headers.get("X-Capture-Strategy")
            if (cfg.smart_capture and cfg.adaptive_profiles and submission["mode"] == "smart"
                    and strategy in {"quick", "smart", "precision"}):
                result["capture_strategy"] = strategy
            result["photos"] = shots.build_inventory(result, uploads)
            if progress_id:
                progress = get_progress_tracker().get_progress(progress_id)
                if progress:
                    result["final_stages"] = [{"name": s.name, "status": s.status} for s in progress.stages]
            saving = time.monotonic()
            print(json.dumps({"event": "analysis_save_started", "photos": len(files)}), flush=True)
            aid = await run_in_threadpool(
                evidence_task, store.save, label.strip()[:120], result, arts, editor,
                attempt=claim, authorization=authorization)
            print(json.dumps({"event": "analysis_save_completed",
                              "seconds": round(time.monotonic() - saving, 3)}), flush=True)
            ledger = result["photo_analysis"]
            # Untrusted pilot diagnostics stay outside billing, request identity and grading.
            metrics = request.headers.get("X-Capture-Summary", "")
            capture = None
            if re.fullmatch(r"[0-9]{1,5},[0-9]{1,4},[0-9]{1,4}", metrics):
                capture = dict(zip(("elapsed_s", "control_clicks", "prompts"), map(int, metrics.split(","))))
            print(json.dumps(dict(event="analysis_integrity", capture=capture, reference=aid, version=__version__, mode=submission["mode"],
                                  received=received, decoded=ledger["photos_decoded"],
                                  measured=ledger["photos_with_measurements"], failed=ledger["counts"]["failed"],
                                  verified=result["integrity"]["verified_photos"],
                                  outcome=result["integrity"]["outcome"],
                                  recovered=result["integrity"]["recovered"],
                                  duplicates=sum(bool(v.get("duplicate_of")) for v in ledger["photos"]),
                                  rejected_views=sum(v["role"]!="primary" and not v["verified_evidence"]
                                                     for v in ledger["photos"]),
                                  missing=result["integrity"]["missing_core"],
                                  failures=[f["component"] for f in result["processing_failures"]],
                                  seconds=result["processing"]["total_pipeline_seconds"])), flush=True)
        except Exception as e:
            if acct:
                acct.refund(ticket)
            if claim:
                await run_in_threadpool(store.release_attempt, claim)
            progress_id = request.query_params.get("progress_id")
            reference = uuid.uuid4().hex[:12]
            tracker = get_progress_tracker()
            progress = tracker.get_progress(progress_id) if progress_id else None
            stage = progress.current_stage if progress and progress.current_stage else "Photo processing"
            print(f"[GemGradeIQ] Analysis error {reference}: {stage}: {type(e).__name__}", flush=True)
            # Log code locations only, never exception arguments, locals or request data.
            import traceback
            frames = traceback.extract_tb(e.__traceback__)
            locations = [{"file": f.filename.rsplit("/", 1)[-1], "line": f.lineno, "function": f.name} for f in frames]
            print(json.dumps({"event": "analysis_failure_location", "reference": reference,
                              "exception": type(e).__name__, "frames": locations}), flush=True)
            if progress:
                tracker.fail_stage(progress_id, stage, "Processing failed. Reference: " + reference)
            if isinstance(e, HTTPException):
                raise
            raise HTTPException(500, detail={"code": "analysis_error", "message": "Processing failed at " + stage + ". Try again or provide this reference to support.", "reference": reference})
        if acct:
            anon = request.cookies.get(acc_mod.COOKIE_ANON) or (None if user else uuid.uuid4().hex)
            acct.set_owner(aid, ticket, anon, user)
            # Preserve intentional front-only submissions. A failed requested
            # side or zero assessed card characteristics cannot consume a grade.
            assessed = result["analysis_confidence"]["assessed_sides"]
            measured = "front" in assessed and (not bb or "back" in assessed)
            if not measured:
                acct.refund(ticket)
            if measured:
                acct.log_grade(aid, {"free": "free", "credit": "credit"}.get(ticket["kind"]) or ("admin" if user and user["is_admin"] else "subscriber"), request, user)
            if not user:
                set_cookie(request, response, acc_mod.COOKIE_ANON, anon)
                if measured:
                    set_cookie(request, response, acc_mod.COOKIE_FREE, "1")
        if progress_id:
            tracker = get_progress_tracker()
            tracker.complete_analysis(progress_id)
            progress = tracker.get_progress(progress_id)
            if progress:
                result["final_stages"] = [{"name": s.name, "status": s.status} for s in progress.stages]
        return await run_in_threadpool(analysis_response, {"id": aid, "label": label.strip()[:120], **result, **_analysis_route()}, response)

    @app.post("/api/batch")
    async def batch(request: Request, response: Response, archive: UploadFile = File(...)):
        data = await _read(archive,archive=True)
        if not data:
            raise HTTPException(400, "Upload a .zip containing <card>_front.jpg and <card>_back.jpg files.")
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise HTTPException(400, "That file is not a valid zip archive.")
        infos = zf.infolist()
        if sum(i.file_size for i in infos) > MAX_ZIP_UNCOMPRESSED:
            raise HTTPException(413, "Archive expands to more than 600 MB.")
        cards: dict[str, dict] = {}
        for info in infos:
            m = IMG_RE.match(Path(info.filename).name)
            if info.is_dir() or not m or info.file_size > MAX_FILE_BYTES:
                continue
            cards.setdefault(m["card"], {})[m["side"].lower()] = info
        if not cards:
            raise HTTPException(400, "No files named <card>_front.<ext> / <card>_back.<ext> found.")
        if len(cards) > MAX_BATCH_CARDS:
            raise HTTPException(413, f"At most {MAX_BATCH_CARDS} cards per batch.")
        ticket = user = None
        if acct:
            try:
                ticket = acct.reserve(request, len(cards))
            except acc_mod.Paywall as e:
                deny(e.code, e.message)
            user = acct.from_request(request)
        rows = []
        editor = None if acct else intelligence_api.editor(request,response)
        for card, sides in sorted(cards.items()):
            fb = zf.read(sides["front"]) if "front" in sides else None
            bb = zf.read(sides["back"]) if "back" in sides else None
            try:
                from .publication_gate import capture
                selected_model, authorization = capture(store)
                result, arts = await run_in_threadpool(analyze_card, fb, bb, None, None, None, None, None, None,
                                                       selected_model, store.reliability(), None, store.intelligence, card)
            except BaseException as e:
                if acct and not rows:
                    acct.refund(ticket)
                print(f"[GemGradeIQ] Batch analysis error {type(e).__name__}", flush=True)
                raise
            if selected_model is not None and store.load_model()!=selected_model:
                if acct and not rows:acct.refund(ticket)
                raise HTTPException(409,"Model authorization changed during analysis; retry required")
            aid = store.save(card[:120], result, arts, editor, authorization=authorization)
            if acct:
                acct.set_owner(aid, ticket, None, user)
                acct.log_grade(aid, "batch", request, user)
            a = result["assessment"]
            rows.append({"id": aid, "card": card, "status": a["prediction_status"], **_analysis_route(),
                         "conservative": a.get("conservative_ceiling"), "optimistic": a.get("optimistic_ceiling"),
                         "psa10": a["psa10_eligibility"]["status"], "reasons": a.get("reasons", [])})
        return {"count": len(rows), "results": rows}

    @app.get("/api/history")
    def history(request: Request):
        if not acct:
            digest = privacy_guard.guest_digest(request)
            return {"items": store.history(editor=digest) if digest else []}
        items = store.history(100000)
        if acct:
            u = acct.from_request(request)
            if not (u and u["is_admin"]):
                mine = acct.owned_ids(request, u)
                items = [i for i in items if i["id"] in mine]
            items = items[:200]
        return {"items": items}

    @app.get("/api/history/{aid}")
    def history_item(aid: str, request: Request, response: Response):
        rec = store.get_public(aid)
        if rec is None:
            raise HTTPException(404, "Unknown analysis id")
        response.headers["Vary"] = "Accept"
        response.headers["Cache-Control"] = "private, no-store"
        if request.headers.get("accept") == "application/vnd.gemgradeiq.economics+json":
            # Project only after ownership and publication checks. Never transmit
            # the full landmark arrays, evidence ledger or outcomes to the calculator.
            result = rec["result"]
            confidence = result.get("analysis_confidence") or {}
            decision = (result.get("gem") or {}).get("most_likely") or {}
            supported = (confidence.get("projection_supported") is True
                         and confidence.get("grade_available") is True)
            summary = {
                "analysis_confidence": {"projection_supported": supported},
                "gem": {"most_likely": {"grade": decision.get("grade") if supported else None}},
            }
            identity = result.get("identification")
            if identity:
                summary["identification"] = {key: identity.get(key) for key in
                    ("identity", "revision", "requires_confirmation", "market_query")}
            return {"id": aid, "result": summary}
        return analysis_response(rec, response)

    @app.post("/api/history/{aid}/outcome")
    def outcome(aid: str, body: Outcome):
        if not store.set_outcome(aid, body.psa_grade, body.note, qualifier=body.qualifier,
                                 pre_submission_photos=body.pre_submission_photos, submitted_on=body.submitted_on,
                                 service=body.service, cert=body.cert, excluded=body.excluded, exclude_reason=body.exclude_reason):
            raise HTTPException(404, "Unknown analysis id")
        return {"ok": True, "counts_for_training": bool(not store.registry_only and body.pre_submission_photos and not body.excluded)}

    @app.get("/api/gem/reliability")
    def gem_reliability():
        return store.reliability()

    @app.get("/api/gem/model")
    def gem_model_info():
        m = store.load_model()
        if not m:
            return {"trained": False, "message": "No model has been trained.", "gate": store.reliability()["training_gate"]}
        return {k: v for k, v in m.items() if k not in ("weights", "mu", "sd", "impute")}

    @app.post("/api/gem/model/train")
    def gem_model_train():
        r = store.train_model()
        return {k: v for k, v in r.items() if k not in ("weights", "mu", "sd", "impute")}

    @app.get("/api/gem/training.csv")
    def gem_training_csv():
        return Response(store.training_csv(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="gradeforge_training_rows.csv"'})

    @app.get("/api/comparison")
    def comparison():
        return store.comparison()

    @app.get("/api/history/{aid}/image/{side}")
    def image(aid: str, side: str):
        p = store.image_bytes(aid, side)
        if p is None:
            raise HTTPException(404, "No such image")
        return Response(p, media_type="image/png")

    @app.get("/api/history/{aid}/evidence/{name}")
    def evidence(aid: str, name: str):
        p = store.evidence_bytes(aid, name)
        if p is None:
            raise HTTPException(404, "No such evidence file")
        return Response(p, media_type="image/png")

    @app.get("/api/history/{aid}/original/{side}/{role}")
    def original(aid: str, side: str, role: str):
        p = store.original_bytes(aid, side, role)
        if p is None:
            raise HTTPException(404, "No such original")
        from fastapi.responses import Response
        return Response(p, media_type="application/octet-stream")

    @app.post("/api/history/{aid}/{side}/findings/{fid}/review")
    def review(aid: str, side: str, fid: str, body: Review):
        try:
            result = store.review_finding(aid, side, fid, body.action, body.reviewer, body.note, body.evidence_keys, body.severity)
        except KeyError:
            raise HTTPException(404, "Unknown analysis id")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return {"ok": True, "assessment": result["assessment"], "gem": result.get("gem"), "plain": result.get("plain"), "findings": result[side]["findings"]}

    @app.post("/api/history/{aid}/{side}/findings")
    def add_finding(aid: str, side: str, body: ManualFinding):
        try:
            result = store.add_manual_finding(aid, side, body.box, body.target, body.severity, body.note, body.reviewer)
        except KeyError:
            raise HTTPException(404, "Unknown analysis id")
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return {"ok": True, "assessment": result["assessment"], "gem": result.get("gem"), "plain": result.get("plain"), "findings": result[side]["findings"]}

    @app.get("/api/history/{aid}/audit")
    def audit(aid: str):
        return {"items": store.audit_log(aid)}

    @app.get("/api/history/{aid}/report.pdf")
    def report(aid: str):
        from .evidence_backend import required
        from .derived_evidence import verify_binding
        from .publication_gate import generation, digest, publication_transaction
        binding=None
        if required():
            with store._conn() as c:
                binding=(verify_binding(c,aid),generation(c))
        rec = store.get_public(aid)
        if rec is None:
            raise HTTPException(404, "Unknown analysis id")
        paths = {s: store.image_bytes(aid, s) for s in ("front", "back")}
        pdf = build_pdf(rec, paths, lambda name:store.evidence_bytes(aid,name))
        from .evidence_backend import required
        if required():
            import hashlib
            from .derived_evidence import seal
            with publication_transaction(store) as c:
                if binding!=(verify_binding(c,aid),generation(c)):
                    raise HTTPException(409,"Assessment or authorization changed")
                pdf=seal(c,aid,"report/"+digest(binding)+"/"+hashlib.sha256(pdf).hexdigest(),pdf)
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="gradeforge_{aid}.pdf"'})

    ds, _ = dataset_api.register(app, store)
    from . import ordinal_api
    ordinal_api.register(app, ds, acct)
    from . import defect_api
    defect_api.register(app, store, acct)
    from . import duplicate_admin
    duplicate_admin.register(app, store, acct)

    @app.exception_handler(404)
    async def page_not_found(request: Request, exc):
        # Offer recovery links on browser navigations while preserving JSON API errors.
        if (request.method == "GET" and "text/html" in request.headers.get("accept", "")
                and not request.url.path.startswith(("/api/", "/static/"))):
            return FileResponse(STATIC / "404.html", status_code=404, headers={"Vary": "Accept"})
        return await http_exception_handler(request, exc)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def landing():
        return FileResponse(STATIC / "landing.html")

    @app.get("/calculator")
    def calculator():
        return FileResponse(STATIC / "calculator.html")

    @app.get("/profitability-calc")
    def profitability_calc():
        return FileResponse(STATIC / "profitability-calc.html")

    @app.get("/guides")
    def guides():
        return FileResponse(STATIC / "guides.html")

    @app.get("/guide/{guide_id}")
    def guide(guide_id: str):
        filename = f"guides/{guide_id}.html"
        filepath = STATIC / filename
        if not filepath.exists():
            raise HTTPException(404, "Guide not found")
        return FileResponse(filepath)

    @app.get("/app")
    @app.get("/admin")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/about")
    def about():
        return FileResponse(STATIC / "about.html")

    @app.get("/faq")
    def faq():
        return FileResponse(STATIC / "faq.html")

    @app.get("/pricing")
    def pricing():
        return FileResponse(STATIC / "pricing.html")

    @app.get("/contact")
    def contact():
        return FileResponse(STATIC / "contact.html")

    @app.get("/terms")
    def terms():
        return FileResponse(STATIC / "terms.html")

    @app.get("/privacy")
    def privacy():
        return FileResponse(STATIC / "privacy.html")

    @app.get("/robots.txt", response_class=PlainTextResponse)
    def robots_txt():
        """Serve robots.txt for search engine crawlers."""
        return FileResponse(STATIC / "robots.txt", media_type="text/plain")

    @app.get("/sitemap.xml", response_class=PlainTextResponse)
    def sitemap_xml():
        """Serve sitemap.xml for search engine crawlers."""
        return FileResponse(STATIC / "sitemap.xml", media_type="application/xml")

    return app

load_env_file()
app = create_app()

