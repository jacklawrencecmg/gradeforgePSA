"""Smart Scan session decisions.

Turns photographs and existing capture advice into a bounded next action.
Does not grade, invent measurements, upscale evidence, or count crops as
photographs. A supported ceiling or a clean-looking photo is not a grade.
"""
from __future__ import annotations

EXPERIENCES = ("flat", "stand", "upload")
GROUPS = ("centering", "corners", "edges", "surface")
SIDES = ("front", "back")
MAX_AUTOMATIC_CAPTURES = 12

# Customer-facing states. They are not interchangeable.
# not_observed is never treated as clean.
CHARACTERISTIC_STATES = (
    "not_observed",
    "captured",
    "suitable",
    "visible",
    "measurable",
    "assessed",
    "confirmed",
    "sufficient",
)


def negotiate_camera(report: dict | None) -> dict:
    """Describe only controls and resolutions the caller actually measured.

    Requested, negotiated and delivered sizes stay separate. A video frame is
    never reported as a still photograph, and nothing is upscaled.
    """
    report = report if isinstance(report, dict) else {}

    def positive(*keys: str) -> int | None:
        for key in keys:
            value = report.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if value > 0 and (isinstance(value, int) or value.is_integer()):
                return int(value)
        return None

    supports_in = report.get("supports") if isinstance(report.get("supports"), dict) else {}
    supports = {
        key: bool(supports_in[key])
        for key in (
            "image_capture",
            "torch",
            "focus_mode",
            "exposure_compensation",
            "white_balance",
            "zoom",
            "device_orientation",
            "device_motion",
        )
        if key in supports_in
    }
    delivered = {
        "video_width": positive("video_width"),
        "video_height": positive("video_height"),
        "still_width": positive("still_width"),
        "still_height": positive("still_height"),
    }
    video_pixels = (
        delivered["video_width"] * delivered["video_height"]
        if delivered["video_width"] and delivered["video_height"] else None
    )
    still_pixels = (
        delivered["still_width"] * delivered["still_height"]
        if delivered["still_width"] and delivered["still_height"] else None
    )
    if not video_pixels:
        note = "Camera resolution is not available yet. Upload a full-resolution photo instead."
    elif not supports.get("image_capture"):
        note = "This browser did not expose still-photo capture. The scan uses the live camera frame, which is not a higher-resolution still."
    elif still_pixels and video_pixels and still_pixels > video_pixels:
        note = "A higher-resolution still was delivered. The video preview is only used for tracking."
    else:
        note = "Using the camera controls this browser actually exposes. No detail is added by enlargement."
    return {
        "requested": {
            "width": positive("requested_width"),
            "height": positive("requested_height"),
        },
        "negotiated": {
            "width": positive("negotiated_width", "settings_width"),
            "height": positive("negotiated_height", "settings_height"),
        },
        "delivered": delivered,
        "supports": supports,
        "video_pixels": video_pixels,
        "still_pixels": still_pixels,
        "video_is_still": False,
        "upscaling": False,
        "note": note,
    }


def motion_cue(dx: float, dy: float, tilt: float = 0.0, translated: bool = True) -> str:
    """Small movement above a stationary card.

    Tilting the phone without changing the camera position is not a new view.
    """
    if not translated and abs(float(tilt)) > 0.04:
        return "Tilt gently while moving the phone, not only rotating it."
    if abs(dx) < 0.04 and abs(dy) < 0.04:
        return "Hold steady."
    if abs(dx) >= abs(dy):
        return "Move slightly left." if dx > 0 else "Move slightly right."
    return "Move toward the top." if dy > 0 else "Move toward the bottom."


def near_duplicate(current, previous, limit: float = 0.08) -> bool:
    """True when two frame signatures are too alike to be new evidence."""
    if not current or not previous or len(current) != len(previous):
        return False
    try:
        distance = sum(abs(float(a) - float(b)) for a, b in zip(current, previous)) / len(current)
    except (TypeError, ValueError):
        return False
    return distance < limit


def _characteristic(identity: str, side: str, group: str, status: str, reason: str) -> dict:
    if status not in CHARACTERISTIC_STATES:
        raise ValueError(status)
    return {"id": identity, "side": side, "group": group, "status": status, "reason": reason}


def readiness(sides: dict | None, *, photos: int, experience: str = "flat",
              captures: int | None = None, obstructed: tuple | list = (),
              camera: dict | None = None) -> dict:
    """Evidence readiness for one physical card.

    ``coverage`` is the share of listed characteristics that are assessed.
    It is not the probability that a grade is correct, and this report never
    marks a grade available.
    """
    experience = experience if experience in EXPERIENCES else "flat"
    photos = max(0, int(photos or 0))
    captures = photos if captures is None else max(0, int(captures))
    sides = sides if isinstance(sides, dict) else {}
    hidden = {str(item) for item in obstructed or ()}
    characteristics = []
    suggestions = []
    limitations = []
    for side in SIDES:
        face = sides.get(side) if isinstance(sides.get(side), dict) else None
        ready = face.get("ready") if isinstance(face, dict) and isinstance(face.get("ready"), dict) else {}
        if isinstance(face, dict):
            suggestions.extend(item for item in face.get("suggestions") or [] if isinstance(item, dict))
            limitations.extend(note for note in face.get("limitations") or [] if isinstance(note, str) and note)
        for group in GROUPS:
            identity = f"{side}_{group}"
            if identity in hidden or f"{side}_stand" in hidden:
                status, reason = "not_observed", "A stand or other object covers this area. It is not treated as clean."
            elif face is None:
                status, reason = "not_observed", "No accepted photograph of this side yet."
            elif ready.get(group) is True:
                status, reason = "assessed", "Checked from accepted photographs. This is not a grade."
            else:
                status, reason = "visible", "This side was photographed, but the characteristic is not fully assessed."
            characteristics.append(_characteristic(identity, side, group, status, reason))
        structure = face.get("structure") if isinstance(face, dict) else None
        if f"{side}_structure" in hidden or f"{side}_stand" in hidden:
            struct_status, struct_reason = "not_observed", "Structure is hidden. It is not treated as intact."
        elif structure == "visible_outline_only":
            struct_status, struct_reason = "measurable", "Outline geometry is visible. Wear is not confirmed."
        elif face is None:
            struct_status, struct_reason = "not_observed", "No accepted photograph of this side yet."
        elif structure == "visible":
            struct_status, struct_reason = "assessed", "Structural observations use accepted photographs only."
        else:
            struct_status, struct_reason = "captured", "This photograph does not establish a usable outline."
        characteristics.append(_characteristic(f"{side}_structure", side, "structure", struct_status, struct_reason))

    assessed = sum(item["status"] in ("assessed", "sufficient", "confirmed") for item in characteristics)
    total = len(characteristics) or 1
    ranked = sorted(
        (item for item in suggestions if item.get("slot")),
        key=lambda item: (-int(item.get("priority") or 0), str(item.get("slot"))),
    )
    # One slot, one next action. Repeating the same slot is not new evidence.
    seen = set()
    unique = []
    for item in ranked:
        if item["slot"] in seen:
            continue
        seen.add(item["slot"])
        unique.append(item)
    nxt = unique[0] if unique else None
    stopped = bool(nxt and experience != "upload" and captures >= MAX_AUTOMATIC_CAPTURES)
    if stopped:
        nxt = None
    # An observable outline permits analysis without certifying hidden
    # structural condition. Failed or obstructed measurements do not.
    groups_ready = all(item["status"] in ("assessed", "measurable")
                       for item in characteristics) and not hidden
    if groups_ready and not nxt and not stopped:
        status = "ready_to_analyze"
        summary = "Enough checked evidence to analyze. A numerical grade appears only when the measurements support one."
    elif stopped:
        status = "stopped"
        summary = "Scanning stopped at the capture limit. Accepted photos are kept. Use photo upload for anything still unresolved."
    elif nxt:
        status = "collecting"
        summary = nxt.get("message") or "Follow the guide for the next photograph."
    elif sides.get("front") and not sides.get("back"):
        status = "needs_flip"
        summary = "Flip the card once, then scan the back."
    elif not sides.get("front"):
        status = "needs_front"
        summary = "Place the card face up on a clean surface and hold the phone above it."
    else:
        status = "collecting"
        summary = "No further automatic view is recommended. Review your photos or continue with a limited assessment."
    if experience == "stand":
        limitations.append("Areas hidden by the stand stay uninspected. They are not marked clean.")
    elif experience == "flat":
        limitations.append("A flat scan can hide the card's edge thickness. Another photo is requested only when that missing view can change the assessment.")
    camera_report = negotiate_camera(camera) if camera else None
    return {
        "experience": experience,
        "status": status,
        "summary": summary,
        "photographs": photos,
        "crops_counted_as_photographs": False,
        "automatic_capture_limit": MAX_AUTOMATIC_CAPTURES,
        "capture_limit_reached": stopped,
        "characteristics": characteristics,
        "assessed": assessed,
        "characteristic_count": total,
        "coverage": round(assessed / total, 3),
        "coverage_meaning": "Share of listed characteristics assessed from accepted photographs. Not a grade probability.",
        "grade_available": False,
        "next": None if nxt is None else {
            "slot": nxt.get("slot"),
            "message": nxt.get("message"),
            "category": nxt.get("category"),
        },
        "limitations": list(dict.fromkeys(limitations))[:6],
        "unresolved": [item["id"] for item in characteristics if item["status"] not in ("assessed", "sufficient", "confirmed")],
        "camera": camera_report,
    }
