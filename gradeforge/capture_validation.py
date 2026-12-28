"""Post-decode capture decisions. An accepted view still requires independent evidence checks."""
from math import isfinite
from numbers import Real

from .cv.quality import MIN_PX_ANY, MIN_PX_FINE


def full_view(quality, glare, *, centering=False):
    width = MIN_PX_ANY if centering else MIN_PX_FINE
    required = [quality.get(k) for k in ("card_width_px", "sharpness_var", "perspective_skew")]
    required.append(glare.get("clipped_fraction"))
    if not all(isinstance(v, Real) and not isinstance(v, bool) and isfinite(v) for v in required):
        return "unavailable", "The photo could not be checked. Try another view."
    if quality["card_width_px"] < width:
        return "resolution", "Move closer for more detail while keeping all four edges visible."
    if quality["perspective_skew"] > .08:
        return "perspective", "Keep the camera directly above the flat card."
    if glare["clipped_fraction"] > .04 or glare.get("border_overexposed"):
        return "glare", "Move the light to reduce glare on the card."
    if quality["sharpness_var"] < 20:
        return "focus", "Hold steady and refocus on the printed borders."
    return "ready", ""


def explain(slot, decision):
    """Classify the check at its actual scope. Cross-photo recovery is decided later."""
    if slot.endswith("_full"):
        category = "geometry"
    elif "_corner_" in slot:
        category = "corners"
    elif "_edge_" in slot:
        category = "edges"
    elif slot.startswith("angled_") or slot in ("back_light_1", "detail"):
        category = "surface"
    else:
        category = "detail"
    decision.setdefault("reason_code", "ready" if decision["accepted"] else "region_unverified")
    decision.update(region=slot, characteristic=category, stage="capture_check",
                    recovery="not_needed" if decision["accepted"] else "pending_evidence_review")
    return decision
