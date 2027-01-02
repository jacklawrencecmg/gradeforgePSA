"""Single-side inspection pipeline: bytes in -> findings, measurements, completeness, evidence out.

Stages: decode -> card detection -> rectification (+transform kept) -> centering -> multi-photo registration (ECC)
-> corner/edge/surface detectors -> artifact-vs-physical classification -> alteration indicators -> macro
registration (ORB) -> evidence crops from the original photos -> completeness.
"""
from __future__ import annotations

from time import perf_counter
from math import isfinite
from .reuse import inspect_view, differential as reuse_differential
from .reuse import centering as reuse_centering, alignment, perimeter_key, perimeter as reuse_perimeter
import cv2
import numpy as np

from ..findings import assign_ids, new_finding
from ..shots import check_slot, matching_slot, slot_label
from ..smart_filtering import aggressive_filter_findings
from .centering import measure_centering
from .completeness import assess_completeness
from .context import make_ctx
from .corners import analyze_corners
from .detect import CARD_W_MM, choose_canvas_width, decode_image, detect_card, rectify
from .edges import analyze_edges
from .evidence import write_evidence
from .exterior import screen_exterior
from .lighting import build_stack
from .local_inspection import inspect_corner_crop, native_perimeter_signals, full_perimeter_observations
from .prep import sha256
from .quality import assess_quality
from .register import ECC_MAX_RESIDUAL_PX, artwork_features, orb_features, register_artwork, register_ecc, register_orb
from . import surface as surf
from .view_analysis import new_view, inspect_pixels, record
from .optical import compare_registered
from ..vision_runtime import inspect_models


def to_py(obj):
    # Most values in the report are already native scalars. Avoid repeating
    # numpy type checks on every landmark, without admitting nonfinite values.
    kind = type(obj)
    if kind is float:
        return obj if isfinite(obj) else None
    if obj is None or kind is str or kind is bool or kind is int:
        return obj
    if isinstance(obj, dict):
        return {k: to_py(v) for k, v in obj.items()
                if not (k in ("mask", "labels", "img", "aligned", "valid", "warp3", "to_template") and isinstance(v, np.ndarray))}
    if isinstance(obj, (list, tuple)):
        return [to_py(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return to_py(obj.tolist())
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if (f != f or f in (float("inf"), float("-inf"))) else f
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _overlays(cen, findings, glare, w, h):
    ov = []
    if cen.get("measurable"):
        l, r, t, b = cen["left_px"], cen["right_px"], cen["top_px"], cen["bottom_px"]
        ov += [{"kind": "line", "layer": "centering", "x1": l, "y1": 0, "x2": l, "y2": h, "label": "left border"},
               {"kind": "line", "layer": "centering", "x1": w - r, "y1": 0, "x2": w - r, "y2": h, "label": "right border"},
               {"kind": "line", "layer": "centering", "x1": 0, "y1": t, "x2": w, "y2": t, "label": "top border"},
               {"kind": "line", "layer": "centering", "x1": 0, "y1": h - b, "x2": w, "y2": h - b, "label": "bottom border"}]
    return ov


def _alteration_indicators(det, side, w, h):
    out = []
    ratio = det.card_height_px / max(det.card_width_px, 1e-6)
    expected = 88.9 / 63.5
    dev = (ratio - expected) / expected
    q = det.quad
    top = np.linalg.norm(q[1] - q[0]); bot = np.linalg.norm(q[2] - q[3])
    left = np.linalg.norm(q[3] - q[0]); right = np.linalg.norm(q[2] - q[1])
    skew = max(abs(top - bot) / max(top, bot), abs(left - right) / max(left, right))
    if skew >= 0.04 or det.warnings:
        return None  # An unreliable outline cannot establish absence of an anomaly.
    if abs(dev) > 0.025:
        out.append(new_finding(
            side, "alteration_indicator", "card_outline", [0, 0, w, h],
            {"aspect_ratio": round(ratio, 4), "expected_ratio": round(expected, 4), "deviation_pct": round(dev * 100, 2),
             "strength": abs(dev) * 100},
            "info", "geometry_measurement",
            ["Measured from one photo; a tilted camera or a non-standard card format gives the same signal."],
            "alteration.aspect_ratio",
            f"Card outline aspect ratio is {abs(dev) * 100:.1f}% {'taller' if dev > 0 else 'wider'} than 88.9 x 63.5 mm. "
            "Possible trimming, or a different card format. Not evidence of alteration by itself."))
    return out


def _safe_decode(data):
    try:
        return decode_image(data)
    except cv2.error:
        return None


def _view(data, side, role, img, slot=None, name=None, mask=None, ppm=None, *, source=None, quad=None, reuse_scope=None):
    row = new_view(data, side, role, slot, name)
    row["decoded"] = img is not None and bool(img.size)
    started = perf_counter()
    try:
        if inspect_view(reuse_scope, row, img, mask, ppm, source, quad, inspect_pixels):
            row["pixel_inspection_reused"] = True
        if mask is not None and row["status"] == "evaluated":
            try:
                vision = inspect_models(img, mask)
            except Exception as exc:
                # Optional model failures must not invalidate measured pixels.
                vision = None
                row["model_failure"] = type(exc).__name__
            if vision is not None:
                row["experimental_vision"] = vision
    except Exception as exc:
        row["status"] = "failed"
        row["requests"].append("Image inspection interrupted: " + type(exc).__name__)
        for check in row["checks"].values():
            if check["status"] == "unable_to_assess":
                check.update(status="failed", reason=type(exc).__name__)
    row["pixel_inspection_ms"] = round((perf_counter() - started) * 1000, 2)
    return row


def _geometry(row, det, cen=None, quality=None):
    from .precision import measure, geometry, GEOMETRY
    if det and det.ok:
        measure(row, GEOMETRY, geometry, det, cen, row.get("source_resolution"))
    if getattr(det, "recovered", False):
        row["outline_recovery"] = "grabcut_watershed"
    record(row, "card_detected", bool(det and det.ok))
    if det and det.ok:
        record(row, "card_width_px", det.card_width_px)
        record(row, "card_height_px", det.card_height_px)
        record(row, "rectangularity", det.rectangularity)
        if quality:
            record(row, "perspective_skew", quality.get("perspective_skew"))
        for key, axis in (("centering_horizontal", "lr"), ("centering_vertical", "tb")):
            partial = (cen or {}).get("partial_axes", {}).get(axis)
            if partial:
                record(row, key, max(partial["split"]))
                row["checks"][key]["uncertainty_pct"] = partial["uncertainty_pct"]
        if cen and cen.get("measurable"):
            record(row, "centering_horizontal", cen.get("lr_share_pct"))
            record(row, "centering_vertical", cen.get("tb_share_pct"))
            record(row, "centering_uncertainty", cen.get("uncertainty_pct"))


def _independent_full_view(row, rect, mask, cen, quality, det, side, ppm):
    """Run the classical condition detectors on this individual full view.
    These findings are advisory; the existing multi-light assessment remains authoritative.
    """
    if quality.get("sharpness_var", 0) < 20:
        return
    measurable = bool(cen.get("measurable"))
    ctx = make_ctx(rect, mask, cen.get("border_lab", [128.,128.,128.]), ppm,
                   det.card_width_px/CARD_W_MM, measurable)
    corners, edges, excl, candidates = [], [], {}, []
    ring_ok = False

    def attempt(component, run, fallback):
        try:
            value = run()
            row.setdefault("independent_execution", {})[component] = "evaluated"
            return value
        except PHOTO_ERRORS as exc:
            row.setdefault("independent_execution", {})[component] = "failed"
            row.setdefault("detector_failures", []).append(
                {"component": component, "error": type(exc).__name__})
            row["requests"].append("Independent " + component + " inspection interrupted.")
            return fallback

    sufficient = quality.get("sufficient_for", {})
    if sufficient.get("corners"):
        corners, cf, excl = attempt("corners", lambda: analyze_corners(ctx, side, []), ([], [], {}))
        candidates.extend(cf)
    if sufficient.get("edges"):
        edges, ef = attempt("edges", lambda: analyze_edges(ctx, side, [], excl), ([], []))
        candidates.extend(ef)

    def inspect_ring():
        local_ring = surf.build_ring(mask, cen, ppm)
        if local_ring is None or not local_ring.any():
            return [], False
        stack = build_stack(rect, mask, [], ppm)
        resid = [surf._ring_resid(cv2.cvtColor(rect, cv2.COLOR_BGR2LAB).astype(np.float32), local_ring, ppm)]
        sf, _ = surf.detect_ring(ctx, local_ring, stack, side, resid)
        return sf, True

    if measurable and sufficient.get("ring_surface"):
        sf, ring_ok = attempt("border_surface", inspect_ring, ([], False))
        candidates.extend(sf)
    _record_condition(row, rect, corners, edges, candidates, ring_ok)
    row["independent_wear"] = to_py({"corners": corners, "edges": edges})


def _record_condition(row, rect, corners, edges, all_candidates, ring_ok):
    def summarize(category,covered):
        candidates=[f for f in all_candidates if f["category"]==category]
        if candidates or covered:
            record(row,category,len(candidates))
    corner_complete=bool(corners) and all(x.get("radius_mm") is not None for x in corners)
    corner_color=bool(corners) and all(x.get("whitening_fraction") is not None for x in corners)
    edge_complete=bool(edges) and all(x.get("roughness_rms_mm") is not None for x in edges)
    edge_color=bool(edges) and all(x.get("whitening_fraction") is not None for x in edges)
    for cat in ("corner_rounding","corner_chip","corner_missing_stock"):
        summarize(cat,corner_complete)
    summarize("corner_fray",corner_complete and corner_color)
    summarize("corner_whitening",corner_color)
    summarize("corner_softness",sum(x.get("esf_width_px") is not None for x in corners)>=3)
    for cat in ("edge_rough_cut","edge_notch"):
        summarize(cat,edge_complete)
    summarize("edge_whitening",edge_color)
    # The brightness baseline requires at least four clean windows on each edge.
    summarize("edge_layer_anomaly", len(edges) == 4 and all(e.get("layer_windows_usable", 0) >= 4 for e in edges))
    for cat in ("surface_linear_mark","surface_spot","surface_stain"):
        summarize(cat,bool(ring_ok))
    row["independent_condition"]={"scope":"Individual full-card view; surface checks limited to measurable border",
        "candidates":[{"category":f["category"],"box":f["box"],"classification":f["classification"],
                       "measurements":f["measurements"]} for f in all_candidates[:100]],
        "candidate_count":len(all_candidates),"canvas":[int(rect.shape[1]),int(rect.shape[0])],
        "note":"Single-view candidates, not added to the fused grade or counted twice."}


# A bad capture must not prevent inspection of the other photos.
PHOTO_ERRORS = (cv2.error, ValueError, ArithmeticError, np.linalg.LinAlgError, KeyError, TypeError, RuntimeError)


def _full_view(data, side, role, img, det, cw, name=None, reuse_scope=None):
    """Inspect this capture on its own, before any registration to another image."""
    rect, mask, transform = rectify(img, det, cw, with_transform=True)
    ppm = cw / CARD_W_MM
    reused = False
    try:
        cen, reused = reuse_centering(reuse_scope, side, rect, measure_centering)
    except PHOTO_ERRORS as exc:
        cen = {"measurable": False, "reason": "Border measurement interrupted.",
               "failure": type(exc).__name__}
    ring = surf.build_ring(mask, cen, ppm) if cen.get("measurable") else None
    if ring is not None and not ring.any():
        ring = None
    glare = surf.glare_report(rect, mask, ring, ppm)
    quality = assess_quality(det, rect, mask, cen, glare)
    if cen.get("partial_axes") and (quality["resolution_class"] == "insufficient"
            or quality["perspective_skew"] > .15 or quality["sharpness_var"] < 20
            or glare["border_overexposed"] or glare["clipped_fraction"] > .04):
        cen.pop("partial_axes")
    if ring is None:
        quality["sufficient_for"]["ring_surface"] = False
    row = _view(data, side, role, rect, name=name, mask=mask, ppm=ppm, source=img, quad=det.quad, reuse_scope=reuse_scope)
    if reused:
        row["centering_reused"] = True
    row["source_resolution"] = list(img.shape[:2][::-1])
    row["source_to_view"] = transform.tolist()
    if role == "primary":
        row["view_to_card"] = np.eye(3).tolist()
    _geometry(row, det, cen, quality)
    if role != "primary" and cen.get("partial_axes"):
        row["partial_centering"] = to_py(cen["partial_axes"])
    if role != "primary" and cen.get("measurable") and quality["sufficient_for"].get("centering") and quality["sharpness_var"] >= 20:
        row["alternative_centering"] = to_py(cen)
    if cen.get("failure"):
        row["detector_failures"] = [{"component": "centering", "error": cen["failure"]}]
        for key in ("centering_horizontal", "centering_vertical", "centering_uncertainty"):
            row["checks"][key] = {"status": "failed", "reason": cen["failure"]}
    if row["status"] == "evaluated":
        try:
            strips = full_perimeter_observations(img, transform, rect.shape, quality, glare, row["sha256"])
            if strips:
                row["source_perimeter"] = strips
        except PHOTO_ERRORS as exc:
            row.setdefault("detector_failures", []).append(
                dict(component="source_perimeter", error=type(exc).__name__))
    outline = _alteration_indicators(det, side, cw, rect.shape[0])
    record(row, "alteration_indicator", len(outline) if outline is not None else None,
           "Retake square-on with all four edges clearly visible.")
    for category in surf.DIFFERENTIAL_CHECKS:
        record(row, category, None, "Requires usable registered views with different lighting on the same side.")
    if role != "primary":
        _independent_full_view(row, rect, mask, cen, quality, det, side, ppm)
    return row, rect, mask, transform, cen, ring, glare, quality, outline or []


def _comparison(row, rect, aligned, valid):
    try:
        for key, value in compare_registered(rect, aligned, valid).items():
            record(row, key, value)
    except PHOTO_ERRORS as exc:
        row["requests"].append("Registered optical comparison unavailable: " + type(exc).__name__)
        for key in ("registered_ssim", "registered_gradient_agreement"):
            row["checks"][key] = {"status": "failed", "reason": type(exc).__name__}


def _match_full(row, rect, mask, moving, moving_mask, duplicate, get_features=None):
    if duplicate:
        return {"ok": False, "reason": "Duplicate photograph. Supply a different exposure."}
    try:
        match = register_ecc(rect, moving, mask, moving_mask)
        if match["ok"]:
            valid = (mask > 0) & (match["valid"] > 0)
            row["view_to_card"] = match["to_template"].tolist()
            from .register import independent_landmark_validation, sift_landmark_matches
            sift_matches = sift_landmark_matches(rect, moving, get_features)
            row["landmark_validation"] = independent_landmark_validation(rect, moving, match["to_template"], sift_matches=sift_matches)
            if not row["landmark_validation"]["verified"]:
                from .register import refine_macro_artwork
                attempts = []
                refined = refine_macro_artwork(rect, moving, match["to_template"], diagnostics=attempts, sift_matches=sift_matches)
                row["lighting_recovery_attempts"] = attempts
                if refined is not None:
                    H = refined["to_template"]
                    witness = independent_landmark_validation(rect, moving, H, sift_matches=sift_matches)
                    row["lighting_recovery_validation"] = witness
                    if witness["verified"]:
                        h, w = rect.shape[:2]
                        aligned = cv2.warpPerspective(moving, H, (w, h))
                        valid_mask = cv2.warpPerspective(moving_mask, H, (w, h), flags=cv2.INTER_NEAREST)
                        check = register_ecc(rect, aligned, mask, valid_mask)
                        row["lighting_recovery_ecc"] = {k: v for k, v in check.items() if k in ("ok", "reason", "cc", "residual_shift_px", "interior_correlation", "rotation_deg")}
                        if check["ok"]:
                            final = check["to_template"] @ H
                            grid = np.float32([[[x,y] for x in (0,w/2,w-1) for y in (0,h/2,h-1)]])
                            shift = np.linalg.norm(cv2.perspectiveTransform(grid, final) -
                                                   cv2.perspectiveTransform(grid, match["to_template"]), axis=2)
                            final_witness = independent_landmark_validation(rect, moving, final, sift_matches=sift_matches)
                            row["lighting_recovery_final"] = {"validation": final_witness, "max_shift_px": float(shift.max()) if np.isfinite(shift).all() else None}
                            if final_witness["verified"] and np.isfinite(shift).all() and shift.max() <= 8:
                                aligned = cv2.warpPerspective(moving, final, (w,h))
                                valid_mask = cv2.warpPerspective(moving_mask, final, (w,h), flags=cv2.INTER_NEAREST)
                                match = dict(check, to_template=final, warp3=np.linalg.inv(final),
                                             aligned=aligned, valid=valid_mask,
                                             rotation_deg=match["rotation_deg"])
                                row["view_to_card"] = final.tolist()
                                row["landmark_validation"] = final_witness
                                valid = (mask > 0) & (match["valid"] > 0)
                if not row["landmark_validation"]["verified"]:
                    row.pop("view_to_card", None)
                    return dict(ok=False, reason="Independent ECC landmark validation failed.")
            record(row, "registered_region_comparison", match["cc"])
            _comparison(row, rect, match["aligned"], valid)
        return match
    except PHOTO_ERRORS as exc:
        return {"ok": False, "error": True, "reason": "Registration failed: " + type(exc).__name__}


def _finish_view(row, used, reason):
    row["usable"] = bool(used and row["status"] == "evaluated")
    record(row, "registration", row["usable"])
    if not row["usable"]:
        row["requests"].append(reason or "Retake this view with more of the card visible.")


def _inspect_light(data, side, role, rect, mask, duplicate, get_features, reuse_scope=None, *, witness_features=None):
    img = _safe_decode(data)
    row = None
    info = {"role": role, "ok": False, "sha256": sha256(data)}
    match = {}
    try:
        det = detect_card(img) if img is not None else None
        if det and det.ok:
            cw = rect.shape[1] if rect is not None else choose_canvas_width(det)
            row, moving, moving_mask, transform, *_ = _full_view(data, side, role, img, det, cw, reuse_scope=reuse_scope)
            if rect is None:
                info["reason"] = "Primary card unavailable. This exposure was inspected independently."
            else:
                match = _match_full(row, rect, mask, moving, moving_mask, duplicate, witness_features)
                info["full_view_witness"] = {key: row[key] for key in (
                    "landmark_validation", "lighting_recovery_attempts", "lighting_recovery_validation",
                    "lighting_recovery_ecc", "lighting_recovery_final") if key in row}
                info.update({key: match[key] for key in ("reason", "cc", "residual_shift_px",
                                                         "rotation_deg", "interior_correlation") if key in match})
                if match["ok"] and row["status"] == "evaluated":
                    evidence = {"role": role, "img": img, "to_canvas": match["to_template"] @ transform,
                                "scale": max(1., det.card_width_px / cw)}
                    match["role"] = role
                    info["ok"] = True
                    _finish_view(row, True, None)
                    return row, info, match, evidence
        else:
            row = _view(data, side, role, img)
            _geometry(row, det)
            info["reason"] = "Entire card not found in angled view."
        if (not duplicate and img is not None and rect is not None and row["status"] == "evaluated"
                and not match.get("error")):
            # Rectification can lose the artwork when an angled shot clips an
            # edge. Fit directly to the original, using only overlapping pixels.
            match = register_artwork(rect, img, get_features("sift"), angled=True)
            if match and match.get("landmark_validation",{}).get("verified"):
                H = match["to_template"]
                # A good artwork fit alone cannot explain artwork that has
                # shifted relative to a separately detected full card outline.
                if det and det.ok and not det.warnings and det.rectangularity >= .93:
                    h, w = rect.shape[:2]
                    center = np.float32([[[w/2, h/2]]])
                    mapped = cv2.perspectiveTransform(center, H @ np.linalg.inv(transform))
                    residual = float(np.linalg.norm(mapped - center))
                    if np.isfinite(residual) and residual > ECC_MAX_RESIDUAL_PX:
                        info.update(reason="Artwork and card outline disagree.",
                                    residual_shift_px=residual, method="outline_check")
                        _finish_view(row, False, info["reason"])
                        return row, info, None, None
                native = cv2.warpPerspective(mask, np.linalg.inv(H), img.shape[1::-1], flags=cv2.INTER_NEAREST)
                row = _view(data, side, role, img, mask=native, reuse_scope=reuse_scope)
                valid = (match["valid"] > 0) & (mask > 0)
                record(row, "registered_region_comparison", match["cc"])
                row["view_to_card"] = H.tolist()
                row["landmark_validation"] = match["landmark_validation"]
                info["landmark_validation"] = match["landmark_validation"]
                _comparison(row, rect, match["aligned"], valid)
                _finish_view(row, True, None)
                if row["usable"]:
                    info.pop("reason", None)
                    info.update({key: match[key] for key in ("method", "cc", "inliers", "inlier_ratio",
                                 "residual_shift_px", "coverage", "interior_correlation")})
                    info["ok"] = True
                    match["role"] = role
                    evidence = {"role": role, "img": img, "to_canvas": H, "scale": 1.}
                    return row, info, match, evidence
    except PHOTO_ERRORS as exc:
        info["reason"] = "Angled photo unavailable: " + type(exc).__name__
    row = row or _view(data, side, role, img)
    _finish_view(row, False, info.get("reason"))
    return row, info, None, None


def _inspect_macro(item, index, side, rect, mask, get_features, duplicate, reuse_key=None, on_closeup=None, *, witness_features=None):
    role = f"macro{index + 1}"
    name, data, *rest = item if isinstance(item, tuple) else (role, item)
    slot = rest[0] if rest else None
    meta = {"index": index, "name": name, "slot": slot, "sha256": sha256(data), "registered": False}
    img = _safe_decode(data)
    row = None
    try:
        if img is None:
            meta["reason"] = "Could not decode."
        elif duplicate:
            meta["reason"] = "Duplicate photograph. Take a new close-up."
        else:
            # The two generic close-up slots explicitly request an entire card.
            # A genuine partial crop instead takes the multi-scale ORB path.
            det = detect_card(img) if not slot else None
            if det and det.ok and det.rectangularity >= .93 and not det.warnings:
                cw = rect.shape[1] if rect is not None else choose_canvas_width(det)
                row, moving, moving_mask, transform, *_ = _full_view(data, side, role, img, det, cw, name, reuse_key[0] if reuse_key else None)
                if rect is not None:
                    match = _match_full(row, rect, mask, moving, moving_mask, False, witness_features)
                    if match["ok"]:
                        scale = det.card_width_px / cw
                        meta.update(method="ecc", registered=True, slot_valid=True,
                                    to_canvas=match["to_template"] @ transform, scale=scale,
                                    footprint=[0, 0, cw, rect.shape[0]], macro_px_per_mm=round(det.card_width_px / CARD_W_MM, 1),
                                    cc=match["cc"], residual_shift_px=match["residual_shift_px"])
                    else:
                        meta["reason"] = match.get("reason")
            if rect is None:
                meta["reason"] = "The primary image is missing or unreadable. Cannot verify this region."
            elif not meta["registered"]:
                # Large phone crops benefit from scale-invariant matching before
                # running four ORB pyramid levels on the original photograph.
                large = max(img.shape[:2]) > max(2400, 1.25 * max(rect.shape[:2]))
                def compute():
                    from .register import independent_landmark_validation, sift_landmark_matches
                    from .local_inspection import validate_perimeter_registration
                    attempts = []
                    sift_matches = sift_landmark_matches(rect, img, witness_features)
                    wrong_slot_candidate = None
                    methods = ("sift", "orb") if large else ("orb", "sift")
                    for method in methods:
                        candidate = (register_artwork(rect, img, get_features("sift"), diagnostics=attempts)
                                     if method == "sift" else
                                     register_orb(rect, img, features=get_features("orb"), diagnostics=attempts))
                        if not candidate or not candidate.get("ok"):
                            attempts.append(dict(method=method, reason=(candidate or {}).get("reason", "No registration proposal")))
                            continue
                        validation = candidate.get("landmark_validation") or independent_landmark_validation(
                            rect, img, candidate["to_template"], partial=True, macro_recovery=True, sift_matches=sift_matches)
                        proposal_record = dict(method=method, stage="proposal", reason="Registration proposal generated", proposal=candidate, validation=validation)
                        attempts.append(proposal_record)
                        candidate = dict(candidate, landmark_validation=validation)
                        if method=="orb" and slot and slot.startswith(("corner_", "edge_")) and not validation.get("verified"):
                            from .register import refine_macro_artwork
                            refined=refine_macro_artwork(rect,img,candidate["to_template"], diagnostics=attempts, sift_matches=sift_matches)
                            if refined is not None:
                                candidate=refined
                                validation=refined["landmark_validation"]
                        if not validation.get("verified"):
                            proposal_record.update(reason="Independent macro landmark validation failed.",
                                                   validation=validation, stage="landmark_validation")
                            continue
                        h,w = mask.shape
                        if slot and not check_slot(slot,candidate["footprint"],w,h,candidate["polygon"])["ok"]:
                            attempts.append(dict(method=method,reason="Incorrect perimeter slot"))
                            if wrong_slot_candidate is None:
                                wrong_slot_candidate = candidate
                            continue
                        if slot and slot.startswith(("corner_", "edge_")):
                            perimeter = validate_perimeter_registration(rect,img,candidate["to_template"],slot,validation)
                            attempts.append(dict(method=method,stage="perimeter",reason="Perimeter validation passed" if perimeter["verified"] else "Perimeter validation failed",perimeter=perimeter))
                            if not perimeter["verified"]:
                                attempts.append(dict(method=method,reason="Perimeter validation failed",perimeter=perimeter))
                                from .register import refine_macro_artwork
                                refined = refine_macro_artwork(rect,img,candidate["to_template"], diagnostics=attempts, sift_matches=sift_matches) if candidate.get("method")!="sift_refined" else None
                                if refined is None or not refined["landmark_validation"]["verified"]:
                                    continue
                                if not check_slot(slot,refined["footprint"],w,h,refined["polygon"])["ok"]:
                                    attempts.append(dict(method="sift_refined",reason="Incorrect perimeter slot"))
                                    continue
                                refined_perimeter=validate_perimeter_registration(rect,img,refined["to_template"],slot,refined["landmark_validation"])
                                if not refined_perimeter["verified"]:
                                    attempts.append(dict(method="sift_refined",reason="Perimeter validation failed",perimeter=refined_perimeter))
                                    continue
                                candidate=refined
                        return dict(candidate,registration_attempts=attempts)
                    if wrong_slot_candidate is not None:
                        # Diagnostic comparison only; the downstream slot check rejects credit.
                        return dict(wrong_slot_candidate, registration_attempts=attempts)
                    return dict(ok=False,inliers=0,reason="No independently verified macro registration.",
                                registration_attempts=attempts)

                key = (*reuse_key,meta["sha256"],slot,"validated_macro_v7") if reuse_key else None
                match, reused = alignment(key, compute)
                if reused:
                    meta["alignment_reused"] = True
                meta.update(method=match.get("method", "orb"), inliers=match.get("inliers", 0),
                            registration_attempts=match.get("registration_attempts",[]))
                meta["landmark_validation"]=match.get("landmark_validation")
                if not match["ok"]:
                    meta["reason"] = match.get("reason")
                else:
                    meta.pop("reason", None)
                    h, w = mask.shape
                    H = match["to_template"]
                    native = cv2.warpPerspective(mask, np.linalg.inv(H), img.shape[1::-1], flags=cv2.INTER_NEAREST)
                    if cv2.countNonZero(native) < max(400, .10 * native.size):
                        raise ValueError("Insufficient card overlap")
                    ppm = match["scale"] * w / CARD_W_MM
                    row = _view(data, side, role, img, slot, name, native, ppm,
                                reuse_scope=reuse_key[0] if reuse_key else None)
                    row["view_to_card"] = H.tolist()
                    row["landmark_validation"] = match["landmark_validation"]
                    row["footprint"] = match["footprint"]
                    record(row, "registered_region_comparison", match["inliers"])
                    aligned = cv2.warpPerspective(img, H, (w, h))
                    support = cv2.warpPerspective(native, H, (w, h), flags=cv2.INTER_NEAREST)
                    _comparison(row, rect, aligned, (mask > 0) & (support > 0))
                    check = check_slot(slot, match["footprint"], w, h, match["polygon"]) if slot else {"ok": True}
                    meta.update({key: match[key] for key in ("footprint", "polygon", "scale", "overlap",
                                                              "inlier_ratio", "residual_shift_px")})
                    meta.update(registered=True, slot_valid=check["ok"], to_canvas=H,
                                macro_px_per_mm=round(ppm, 1))
                    if not check["ok"]:
                        meta["reason"] = check["note"]
                        target = matching_slot(slot, match["footprint"], w, h, match["polygon"])
                        if target:
                            row["suggested_slot"] = target
                            meta["reason"] = (f"Artwork matches the {slot_label(target).lower()}. "
                                              "Review the suggested move on the upload form before retaking.")
    except PHOTO_ERRORS as exc:
        meta.update(registered=False, error=True, reason="Close-up registration failed: " + type(exc).__name__)
    row = row or _view(data, side, role, img, slot, name)
    if row["status"] != "evaluated":
        meta["registered"] = False
    if meta["registered"]:
        validation = row.get("landmark_validation", {})
        meta["landmark_validation"] = validation
        if not validation.get("verified"):
            meta.update(registered=False, reason="Macro landmark validation unavailable.")
        elif slot and slot.startswith(("corner_", "edge_")):
            from .local_inspection import validate_perimeter_registration
            perimeter=validate_perimeter_registration(rect,img,meta["to_canvas"],slot,validation)
            meta["perimeter_validation"]=perimeter
            row["perimeter_validation"]=perimeter
            meta["local_registration_error_px"]=perimeter.get("local_error_px")
            if not perimeter["verified"]:
                meta.update(registered=False, reason="Perimeter site lacks verified outline and artwork support.")
    if not meta["registered"] or not meta.get("slot_valid",False):
        meta["registered"] = False
        meta.pop("to_canvas",None)
        row.pop("view_to_card",None)
    if (not duplicate and img is not None and slot and slot.startswith("corner_")
            and row["status"] == "evaluated" and meta.get("slot_valid", True)):
        try:
            detail = inspect_corner_crop(img, meta.get("to_canvas"), slot, mask.shape if mask is not None else None)
            if detail:
                row["corner_detail"] = detail
                if detail["location_verified"]:
                    meta["corner_angle_deg"] = detail["image_angle_deg"]
                elif detail.get("inspection") and not meta.get("error") and rect is not None:
                    meta["independent_detail"] = True
                    meta["reason"] = ("Corner inspected independently. To verify its location, include more "
                                      "of the surrounding artwork.")
        except PHOTO_ERRORS:
            row["requests"].append("Local corner outline unavailable.")
    _finish_view(row, meta["registered"] and meta.get("slot_valid", False), meta.get("reason"))
    if row["usable"] and slot and slot.startswith(("corner_", "edge_")):
        try:
            row["native_perimeter"] = native_perimeter_signals(
                img, meta["to_canvas"], slot, mask.shape)
        except PHOTO_ERRORS as exc:
            row.setdefault("detector_failures", []).append(
                dict(component="native_perimeter", error=type(exc).__name__))
    # Only use a registered, full-card close-up. Partial crops and corner or
    # edge matches have no authority to supply a card-level identifier.
    if (on_closeup and not slot and index == 0 and row["usable"] and meta.get("method") == "ecc"):
        on_closeup(side+"_closeup", moving)
    if meta.get("method") == "ecc" and row["usable"] and not slot:
        # Transient only. Preserve the exact pixels independently witnessed by ECC.
        meta["_exposure"] = (match["aligned"], match["valid"], img)
    return row, meta, data


def _macro_jobs(macros, inspect):
    """One optional helper per side. Bound speculation to a pair of small images."""
    import os
    from concurrent.futures import ThreadPoolExecutor
    from io import BytesIO
    from PIL import Image

    def small(item):
        data=item[1] if isinstance(item,tuple) else item
        try:
            with Image.open(BytesIO(data)) as photo:
                return photo.width*photo.height<=3_000_000
        except (OSError,TypeError,ValueError,Image.DecompressionBombError):
            return False

    parallel=os.getenv("GRADEFORGE_PARALLEL_MACROS","0")=="1" and len(macros)>1
    if not parallel:
        for i in range(len(macros)):
            yield inspect(i)
        return
    with ThreadPoolExecutor(max_workers=1) as helper:
        i=0
        while i<len(macros):
            if parallel and i+1<len(macros) and small(macros[i]) and small(macros[i+1]):
                pending=helper.submit(inspect,i+1)
                yield inspect(i)
                yield pending.result()
                i+=2
            else:
                yield inspect(i)
                i+=1


def _supplemental(side, lighting, macros, rect, mask, duplicates, report, reuse_key=None, on_closeup=None):
    """Process one side in input order and reuse the template only for that side."""
    rows, lights, evidence, registration, closeups, originals = [], [], [], [], [], {}
    from threading import Lock
    features = {}
    lock = Lock()

    def get_features(method):
        with lock:
            return cached(method)

    def cached(method):
        if method not in features:
            if method in ("witness_sift", "witness_raw"):
                features[method] = artwork_features(rect, enhance=method == "witness_sift")
            else:
                extract = artwork_features if method == "sift" else orb_features
                features[method] = extract(rect)
        return features[method]

    for i, data in enumerate(lighting or []):
        role = f"light{i + 1}"
        row, info, match, source = _inspect_light(data, side, role, rect, mask, role in duplicates, get_features, reuse_key[0] if reuse_key else None, witness_features=get_features)
        registration.append(info)
        if match:
            lights.append(match)
            evidence.append(source)
        originals[role] = data
        rows.append(row)
        report(row)
    def inspect(i):
        return _inspect_macro(macros[i], i, side, rect, mask, get_features, f"macro{i+1}" in duplicates, reuse_key, on_closeup, witness_features=get_features)

    for i, (row, meta, data) in enumerate(_macro_jobs(macros or [], inspect)):
        role = f"macro{i + 1}"
        closeups.append(meta)
        originals[role] = data
        rows.append(row)
        report(row)
    return rows, lights, evidence, registration, closeups, originals


def recover_full_back_exposure(rect, mask, rows, macros, originals, ppm, *, interior_only=False):
    """Reuse independently verified full-card close-ups, never partial crops."""
    primary_hash = sha256(originals["primary"])
    for meta in macros:
        role = f"macro{meta['index'] + 1}"
        row = next((r for r in rows if r["role"] == role), {})
        if (meta.get("slot") or meta.get("method") != "ecc" or not meta.get("registered")
                or not meta.get("slot_valid") or not row.get("usable") or row.get("duplicate_of")
                or not row.get("landmark_validation", {}).get("verified")
                or not row.get("sha256") or row["sha256"] == primary_hash):
            continue
        try:
            data = originals[role]
            if sha256(data) != row["sha256"]:
                continue
            H = np.asarray(meta["to_canvas"], dtype=np.float64)
            residual = float(meta["residual_shift_px"])
            if not np.isfinite(H).all() or not np.isfinite(residual) or not 0 <= residual <= ECC_MAX_RESIDUAL_PX:
                continue
            if "_exposure" in meta:
                aligned, valid, img = meta["_exposure"]
            else:
                img = _safe_decode(data)
                det = detect_card(img) if img is not None else None
                if not det or not det.ok or det.warnings or det.rectangularity < .93:
                    continue
                h, w = mask.shape
                _, native_rect, transform = rectify(img, det, w, with_transform=True)
                valid = cv2.warpPerspective(native_rect, H @ np.linalg.inv(transform), (w, h), flags=cv2.INTER_NEAREST)
                aligned = cv2.warpPerspective(img, H, (w, h))
            required = mask
            if interior_only:
                if meta.get("_same_light"):
                    continue
                # Same physical inset as detect_differential. Require every pixel
                # of this interior, even when the outline masks differ slightly.
                if "_exposure" not in meta:
                    continue
                width = 2 * int(.6 * ppm) + 1
                required = cv2.erode(mask, np.ones((width, width), np.uint8),
                                     borderType=cv2.BORDER_CONSTANT, borderValue=0)
            if not np.any(required) or not np.all(valid[required > 0] > 0):
                continue
            match = dict(ok=True, role=role, aligned=aligned, valid=valid, coverage=float(np.mean(valid[mask > 0] > 0)),
                         cc=meta["cc"], residual_shift_px=residual)
            verified_stack = build_stack(rect, mask, [match], ppm)
            if not verified_stack.diversity_ok:
                meta["_same_light"] = True
                continue
            match["_verified_stack"] = verified_stack
            return match, dict(role=role, img=img, to_canvas=H, scale=meta["scale"])
        except PHOTO_ERRORS:
            continue
    return None, None


def duplicate_roles(inputs):
    """Reserve each original once, preferring full views over detail uploads."""
    seen = {}
    duplicates = {side: {} for side in inputs}
    photos = [(side, "primary", data) for side, (data, _, _) in inputs.items() if data]
    for side, (_, lighting, macros) in inputs.items():
        photos.extend((side, f"light{i+1}", data) for i, data in enumerate(lighting or []))
        photos.extend((side, f"macro{i+1}", item[1] if isinstance(item, tuple) else item)
                      for i, item in enumerate(macros or []))
    for side, role, data in photos:
        digest = sha256(data)
        if digest in seen:
            duplicates[side][role] = seen[digest]
        else:
            seen[digest] = f"{side} {role}"
    return duplicates


_OPPOSITE_REGION = {
    "tl": "br", "br": "tl", "tr": "bl", "bl": "tr",
    "left": "right", "right": "left", "top": "bottom", "bottom": "top",
}


def _registered_turn(row):
    """Return the orientation of independently verified, same-size rectified views.

    ECC may rotate an exposure by 180 degrees. Measurements were made before
    registration, so their unsigned magnitudes survive but their directions
    need remapping. Require all corners to agree on the same orientation.
    """
    if (not row.get("usable") or row.get("duplicate_of")
            or not (row.get("landmark_validation") or {}).get("verified")):
        return None
    try:
        transform = np.asarray(row.get("view_to_card"), dtype=float)
        if transform.shape != (3, 3) or not np.isfinite(transform).all():
            return None
        if np.array_equal(transform, np.eye(3)):
            return 0
        w, h = row.get("resolution", ())
        if min(w, h) < 2 or not np.isfinite([w, h]).all():
            return None
    except (TypeError, ValueError):
        return None
    corners = np.array([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]], dtype=float)
    projected = corners @ transform[:, :2].T + transform[:, 2]
    if not (np.all(projected[:, 2] > 0) or np.all(projected[:, 2] < 0)):
        return None
    mapped = projected[:, :2] / projected[:, 2:]
    for degrees, expected in ((0, corners), (180, np.roll(corners, 2, axis=0))):
        if np.max(np.linalg.norm(mapped - expected, axis=1)) <= .1 * min(w, h):
            return degrees
    return None


def _turned_centering(measured):
    """Express signed borders and guide offsets in the primary card frame."""
    result = dict(measured)
    for axis in ("lr_split", "tb_split"):
        if axis in measured:
            if not isinstance(measured[axis], (list, tuple)) or len(measured[axis]) != 2:
                return None
            result[axis] = measured[axis][::-1]
    for a, b in (("left_px", "right_px"), ("top_px", "bottom_px")):
        if a in measured or b in measured:
            if a not in measured or b not in measured:
                return None
            result[a], result[b] = measured[b], measured[a]
    result["source_rotation_deg"] = 180
    return result


def recover_perimeter_measurements(wear, rois, rows):
    """Retain measured geometry from registered full views; never infer absence of damage."""
    recovered = []
    oriented = [(row, _registered_turn(row)) for row in rows if row.get("independent_wear")]
    for group, prefix, metric in (("corners", "corner_", "radius_mm"),
                                  ("edges", "edge_", "roughness_rms_mm")):
        for item in wear[group]:
            if item.get(metric) is not None:
                continue
            roi = next((r for r in rois if r["id"] == prefix + item["id"]), None)
            if roi is None:
                continue
            alternatives = []
            seen = set()
            for row, turn in oriented:
                if turn is None or not row.get("sha256") or row["sha256"] in seen:
                    continue
                source_id = _OPPOSITE_REGION[item["id"]] if turn else item["id"]
                seen.add(row["sha256"])
                for candidate in row.get("independent_wear", {}).get(group, []):
                    value = candidate.get(metric)
                    if (candidate["id"] == source_id and candidate.get("status") != "not_measurable"
                            and isinstance(value, (int, float)) and np.isfinite(value) and value >= 0):
                        alternatives.append(dict(role=row["role"], sha256=row["sha256"], value=value,
                                                 source_region=source_id, source_rotation_deg=turn))
            if not alternatives:
                continue
            # No calibrated inter-view uncertainty for wear yet: preserve all observations
            # and abstain from a scalar when they disagree.
            roi["alternative_measurements"] = alternatives
            values = {a["value"] for a in alternatives}
            if len(values) != 1:
                roi["reasons"].append("Alternative physical measurements disagree.")
                continue
            item[metric] = alternatives[0]["value"]
            item.setdefault("measurement_sources", {})[metric] = alternatives
            if roi["inspectable"] == "no":
                roi["inspectable"] = "partial"
            roi["reasons"].append("Alternative full-card geometry measured; wear classification remains limited.")
            recovered.append(dict(component=roi["id"], status="partial", metric=metric,
                                  sources=alternatives))
    return recovered


def reconcile_perimeter_observations(rois, rows):
    """Attach verified local geometry without asserting that unmeasured wear is absent."""
    recovered = []
    for roi in rois:
        if not roi["id"].startswith("corner_") or roi["inspectable"] != "no":
            continue
        for row in rows:
            detail = row.get("corner_detail") or {}
            if (not row.get("usable") or row.get("duplicate_of") or
                    row.get("slot") != roi["id"] or not row.get("view_to_card") or
                    not row.get("landmark_validation",{}).get("verified") or
                    not detail.get("location_verified")):
                continue
            angle = detail.get("image_angle_deg")
            if not isinstance(angle, (int, float)) or not np.isfinite(angle) or not 0 < angle < 180:
                continue
            roi["inspectable"] = "partial"
            roi["alternative_geometry"] = dict(role=row["role"], sha256=row["sha256"],
                                               image_angle_deg=angle)
            roi["reasons"].append("Registered close-up shows two corner edges; wear remains unverified.")
            recovered.append(dict(component=roi["id"], status="partial", source_role=row["role"]))
            break
    return recovered


def _axis_witnesses(primary, rows, eligible):
    """Keep every signed interval until both full and per-axis decisions are made."""
    candidates = {"lr": [], "tb": []}
    for axis, obs in primary.get("partial_axes", {}).items():
        candidates[axis].append(obs)
    for row in rows:
        turn = _registered_turn(row)
        if turn is None:
            continue
        for axis, observation in row.get("partial_centering", {}).items():
            candidate = dict(observation, source_role=row["role"])
            if turn:
                candidate.update(split=observation["split"][::-1], source_rotation_deg=turn)
            candidates[axis].append(candidate)
    for uncertainty, _, role, measured in eligible:
        for axis in candidates:
            split = measured.get(axis + "_split")
            if split is not None:
                candidates[axis].append(dict(split=split, uncertainty_pct=uncertainty,
                                             source_role=role, source_rotation_deg=measured.get("source_rotation_deg", 0)))
    return candidates


def _consistent_axis(observations):
    lower, upper = 0, 100
    for observation in observations:
        split = observation.get("split")
        u = observation.get("uncertainty_pct")
        if (not isinstance(split, (tuple, list)) or len(split) != 2
                or not all(isinstance(x, (int, float)) and np.isfinite(x) and 0 < x < 100 for x in split)
                or abs(sum(split) - 100) > .101
                or not isinstance(u, (int, float)) or not np.isfinite(u) or u < 0):
            return False
        lower = max(lower, split[0] - u)
        upper = min(upper, split[0] + u)
    return lower <= upper


def recover_partial_axes(primary, rows):
    """A single consistent axis is display evidence only, never a full grade input."""
    return _agreed_axes(_axis_witnesses(primary, rows, _full_candidates(rows)))


def _agreed_axes(candidates):
    axes = {}
    for axis, observations in candidates.items():
        if not observations:
            continue
        if _consistent_axis(observations):
            axes[axis] = min(observations, key=lambda o: o["uncertainty_pct"])
    return axes


def _full_candidates(rows):
    eligible = []
    for row in rows:
        c = row.get("alternative_centering")
        if not c or not c.get("measurable"):
            continue
        turn = _registered_turn(row)
        if turn is None:
            continue
        if turn:
            c = _turned_centering(c)
            if c is None:
                continue
        try:
            pct, unc = float(c["worst_pct"]), float(c["uncertainty_pct"])
            if not np.isfinite([pct, unc]).all() or not 50 <= pct <= 100 or unc < 0:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        eligible.append((unc, pct, row["role"], c))
    return eligible


def recover_centering(primary, quality, rows):
    if primary.get("measurable") and quality.get("sufficient_for", {}).get("centering"):
        return None
    eligible = _full_candidates(rows)
    return _resolve_full(eligible, _axis_witnesses(primary, rows, eligible))


def _resolve_full(eligible, witnesses):
    if not eligible:
        return None
    # Conflicting uncertainty intervals are not a basis for recovery.
    if max(p-u for u,p,_,_ in eligible) > min(p+u for u,p,_,_ in eligible):
        return None
    # Equal worst shares can hide opposite offsets or disagreement on
    # the other axis. Compare signed splits as well as worst magnitudes.
    if not all(_consistent_axis(obs) for obs in witnesses.values()):
        return None
    _, _, role, c = min(eligible, key=lambda x: (x[0], -x[1], x[2]))
    return dict(c), role


def analyze_side(data: bytes | None, side: str, lighting: list[bytes] | None = None, macros: list | None = None,
                 *, duplicates=None, on_photo=None, on_primary=None, on_closeup=None, reuse_scope=None, preview_only=False):
    """Returns the side assessment and artifacts. Missing primaries never hide additional uploads."""
    if duplicates is None:
        duplicates = duplicate_roles({side: (data, lighting, macros)})[side]

    def report(row):
        if row["role"] in duplicates:
            row["duplicate_of"] = duplicates[row["role"]]
            row["usable"] = False
            row["requests"].append("Duplicate photograph of " + row["duplicate_of"] + ".")
        if on_photo:
            on_photo(row)

    img = _safe_decode(data) if data else None
    det = detect_card(img) if img is not None and "primary" not in duplicates else None
    if not det or not det.ok or "primary" in duplicates:
        reason = det.reason if det else ("The file could not be decoded as an image." if data else "Primary photo missing.")
        if "primary" in duplicates:
            reason = f"Duplicate of {duplicates['primary']}. Supply a distinct {side} photograph."
        views = []
        if data:
            primary = _view(data, side, "primary", img)
            if "primary" not in duplicates:
                _geometry(primary, det)
            views.append(primary)
            report(primary)
        extra, _, _, reg_info, macro_out, _ = _supplemental(side, lighting, macros, None, None, duplicates, report)
        return to_py({"side": side, "ok": False, "reason": reason, "view_analysis": views + extra,
                      "registration": {"lighting": reg_info, "macros": macro_out}}), None

    cw = choose_canvas_width(det)
    primary, rect, mask, M, cen, ring, glare, quality, afind = _full_view(data, side, "primary", img, det, cw, reuse_scope=reuse_scope)
    h, w = rect.shape[:2]
    ppm = cw / CARD_W_MM
    src_ppm = det.card_width_px / CARD_W_MM
    src_scale = max(1.0, det.card_width_px / cw)
    primary["usable"] = primary["status"] == "evaluated"
    report(primary)
    if on_primary and primary["usable"]:
        # Read-only snapshot before any slow supplemental registrations.
        on_primary(side, rect, quality, primary["checks"].copy())
    extra, light_dicts, evidence_lights, reg_info, macro_out, originals = _supplemental(
        side, lighting, macros, rect, mask, duplicates, report,
        (reuse_scope, side, primary["sha256"], rect.shape) if reuse_scope else None, on_closeup)
    views = [primary] + extra
    originals["primary"] = data
    recovered_exposure = None
    verified_stack = None
    if not light_dicts:
        match, evidence = recover_full_back_exposure(rect, mask, extra, macro_out, originals, ppm)
        if match is not None:
            verified_stack = match.pop("_verified_stack")
            light_dicts.append(match)
            evidence_lights.append(evidence)
            recovered_exposure = match["role"]
            reg_info.append(dict(role=recovered_exposure, ok=True, source="full_card_closeup",
                                 cc=match["cc"], residual_shift_px=match["residual_shift_px"]))
    sources = [{"role": row["role"], "sha256": row["sha256"]} for row in views]
    if light_dicts:
        _independent_full_view(primary, rect, mask, cen, quality, det, side, ppm)
    aligned = [d["aligned"] for d in light_dicts]

    cen_ok = bool(cen.get("measurable"))
    ctx = make_ctx(rect, mask, cen["border_lab"] if cen_ok else [128.0, 128.0, 128.0], ppm, src_ppm, cen_ok)

    # Only the differential detectors understand partial validity masks.
    # Do not corroborate perimeter wear with a clipped exposure.
    perimeter = [d["aligned"] for d in light_dicts if d.get("coverage", 1.) == 1.]
    # Retry a failed multi-view inspection once on the primary. Without
    # corroborating exposures, coverage must stay limited even if it succeeds.
    region_key = perimeter_key(reuse_scope, side, primary["sha256"], rect, mask, perimeter, cen, src_ppm)
    def inspect_region(component, detector, *extra):
        started = perf_counter()
        attempted = []
        reused = False
        for exposures in ([perimeter, []] if perimeter else [[]]):
            try:
                key = (region_key, component, detector, repr(extra)) if region_key and not attempted else None
                values, reused = reuse_perimeter(key, lambda: detector(ctx, side, exposures, *extra))
                status = "recovered" if attempted else "evaluated"
                break
            except PHOTO_ERRORS as exc:
                attempted.append(type(exc).__name__)
        else:
            status = "failed"
            primary.setdefault("detector_failures", []).append({"component": component, "error": attempted[-1]})
            values = ([], [], {}) if component == "corners" else ([], [])
            for key in primary["checks"]:
                if key.startswith(component[:-1]+"_"):
                    primary["checks"][key] = {"status": "failed", "reason": attempted[-1]}
        primary.setdefault("region_execution", {})[component] = {
            "status": status, "errors": attempted, "reused": reused,
            "duration_ms": round((perf_counter()-started)*1000, 2),
            "regions_returned": len(values[0]), "lighting_views": len(exposures)}
        return values

    corners, cfind, excl = inspect_region("corners", analyze_corners)
    edges, efind = inspect_region("edges", analyze_edges, excl)
    # The detectors already withhold whitening for light/unmeasured borders.
    # Preserve independent outline candidates and their original notes.
    wear = {"corners": corners, "edges": edges, "border_is_light": bool(ctx.light_border)}

    # Bounded recovery: keep the original pixels and never invent lighting diversity.
    recovery = []
    try:
        stack = verified_stack or build_stack(rect, mask, light_dicts, ppm)
    except PHOTO_ERRORS as exc:
        recovery.append(dict(component="lighting_stack", error=type(exc).__name__,
                             fallback="primary_only"))
        stack = build_stack(rect, mask, [], ppm)
    sfind = []
    ring_assessed = False
    if ring is not None and quality["sufficient_for"]["ring_surface"]:
        for use_lights in ([True, False] if aligned and stack.count == len(aligned) + 1 else [False]):
            try:
                imgs = [rect] + (aligned if use_lights else [])
                ring_stack = stack if use_lights or not aligned else build_stack(rect, mask, [], ppm)
                resid = [surf._ring_resid(cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32), ring, ppm) for im in imgs]
                rf, taken = surf.detect_ring(ctx, ring, ring_stack, side, resid)
                sfind += rf
                # Preserve joint border measurements even when the independent
                # primary wear pass is skipped because registered lights exist.
                for category in ("surface_stain", "surface_spot", "surface_linear_mark"):
                    record(primary, category, sum(f["category"] == category for f in rf))
                    primary["checks"][category]["compared_views"] = list(ring_stack.roles)
                ring_assessed = True
                if not use_lights and aligned:
                    recovery.append(dict(component="border_surface", status="recovered",
                                         fallback="primary_only"))
                break
            except PHOTO_ERRORS as exc:
                recovery.append(dict(component="border_surface", error=type(exc).__name__,
                                     attempt="multi_view" if use_lights else "primary_only"))
        if not ring_assessed:
            quality["sufficient_for"]["ring_surface"] = False
            primary.setdefault("detector_failures", []).append({"component": "border_surface", "error": recovery[-1]["error"]})
            for key in ("surface_linear_mark", "surface_spot", "surface_stain"):
                primary["checks"][key] = {"status": "failed", "reason": recovery[-1]["error"]}
    if not stack.diversity_ok:
        match, source = recover_full_back_exposure(
            rect, mask, extra, macro_out, originals, ppm, interior_only=True)
        if match is not None:
            # Do not use a limited mask as perimeter or ring evidence.
            stack = match.pop("_verified_stack")
            recovered_exposure = match["role"]
            aligned = [match["aligned"]]
            evidence_lights.append(source)
            reg_info.append(dict(role=recovered_exposure, ok=True, source="registered_interior",
                                 coverage=match["coverage"], cc=match["cc"],
                                 residual_shift_px=match["residual_shift_px"]))
    for meta in macro_out:
        meta.pop("_exposure", None)
        meta.pop("_same_light", None)
    if recovered_exposure:
        recovery.append(dict(component="lighting_stack", status="recovered", source_role=recovered_exposure))
    primary["autonomous_recovery"] = recovery
    if not ring_assessed:
        taken = [np.zeros((h, w), np.uint8)]
    compared = set()
    if stack.count >= 2 and stack.diversity_ok and quality["sufficient_for"]["corners"]:
        try:
            (differential, compared), reused = reuse_differential(
                region_key if not primary.get("detector_failures") else None,
                aligned, ctx, stack, side, taken[0], surf.detect_differential)
            if reused:
                primary["differential_reused"] = True
        except PHOTO_ERRORS as exc:
            differential = []
            compared.clear()
            primary.setdefault("detector_failures", []).append({"component": "multi_light", "error": type(exc).__name__})
            for key in surf.DIFFERENTIAL_CHECKS:
                primary["checks"][key] = {"status": "failed", "reason": type(exc).__name__}
        sfind += differential
        # These are joint results. Account for each once, on the reference view,
        # without treating the other light angles as additional independent detections.
        for category in surf.DIFFERENTIAL_CHECKS:
            count = sum(f["category"] == category for f in differential)
            if category in compared or count:
                record(primary, category, count)
                primary["checks"][category]["compared_views"] = list(stack.roles)
    relief_assessed = "surface_relief_line" in compared
    try:
        gfind = surf.glare_findings(ctx, stack, [rect] + aligned, side)
    except PHOTO_ERRORS as exc:
        gfind = []
        primary.setdefault("detector_failures", []).append(dict(component="glare_findings", error=type(exc).__name__))

    if not aligned and quality["sufficient_for"]["corners"] and quality["sharpness_var"] >= 20:
        # With no other lights, the primary detectors already ran independently.
        _record_condition(primary, rect, corners, edges, cfind + efind + sfind, ring_assessed)
    findings = cfind + efind + sfind + gfind + afind

    # Smart filtering: automatically eliminate dust, noise, and artifacts
    filter_result = aggressive_filter_findings(findings)
    # Preserve original detector findings and classifications for review. The heuristic
    # filter is advisory: it cannot establish that a candidate is dust or noise.
    quality_feedback = filter_result.get("quality_issues", [])

    from .uncertainty import annotate_finding, interval
    from .register import local_landmark_error
    registered_rows=[r for r in extra if r.get("usable") and (r["role"].startswith("light") or r["role"] == recovered_exposure)]
    for finding in findings:
        if registered_rows and finding.get("category") in ("surface_linear_mark","surface_relief_line","corner_relief","corner_fray","corner_rounding","corner_missing_stock","edge_notch","edge_whitening"):
            errors=[local_landmark_error(r.get("landmark_validation",{}),finding["box"]) for r in registered_rows]
            if all(e is not None for e in errors):
                annotate_finding(finding,max(errors),ppm)
            else:
                finding["registration_uncertainty_unavailable"]=True
    from ..findings import resolve_automatic_evidence
    for finding in findings:
        finding["automatic_resolution"] = resolve_automatic_evidence(
            finding, views, {"diversity_ok": stack.diversity_ok and stack.count >= 2})
    assign_ids(findings, side)
    from ..precision import reconcile_registered_condition
    physical_reconciliation = reconcile_registered_condition(side, views, reg_info)

    evidence_files = {} if preview_only else write_evidence(findings, side, rect, img, M, src_scale, evidence_lights, stack,
                                    [dict(m, original=originals[f"macro{m['index'] + 1}"]) for m in macro_out
                                     if m.get("registered") and m.get("slot_valid")], sources)

    comp = assess_completeness(quality, ctx, stack, wear, macro_out, reg_info,
                               execution=primary["region_execution"], relief_measured=relief_assessed)
    primary["autonomous_recovery"].extend(recover_perimeter_measurements(wear, comp["rois"], extra))
    primary["autonomous_recovery"].extend(reconcile_perimeter_observations(comp["rois"], extra))
    for group,prefix,metric in (("corners","corner_","radius_mm"),("edges","edge_","roughness_rms_mm")):
        for item in wear[group]:
            if item.get(metric) is None:
                continue
            region_sources=[m for m in macro_out if m.get("registered") and m.get("slot_valid")
                     and m.get("slot")==prefix+item["id"] and m.get("local_registration_error_px") is not None]
            if region_sources:
                item["registration_sensitivity_interval"]=interval(item[metric],max(m["local_registration_error_px"] for m in region_sources),ppm)

    # Recover only missing centering, from a distinct registered full-card view.
    # Never overwrite a valid primary measurement or choose the most flattering split.
    recovered_centering = None
    if not (cen.get("measurable") and quality["sufficient_for"].get("centering")):
        eligible = _full_candidates(extra)
        witnesses = _axis_witnesses(cen, extra, eligible)
        recovered_centering = _resolve_full(eligible, witnesses)
        if not recovered_centering and not cen.get("measurable") and any(witnesses.values()):
            axes = _agreed_axes(witnesses)
            cen = dict(cen, partial_axes=axes)
            conflicts = [axis for axis, obs in witnesses.items() if obs and axis not in axes]
            if conflicts:
                cen["conflicting_axes"] = conflicts
                cen["reason"] = "The photos disagree on border placement. Check the full card in even light."
            elif any(axis.get("source_role") for axis in axes.values()):
                cen["reason"] = "Verified views support individual axes only. A full centering assessment remains unavailable."
    if recovered_centering:
        cen, source_role = recovered_centering
        cen["source_role"] = source_role
        quality["sufficient_for"]["centering"] = True
        primary["autonomous_recovery"].append(dict(component="centering", status="recovered",
                                                   source_role=source_role))
        for roi in comp.get("rois", []):
            if roi["id"] == "centering":
                roi["inspectable"] = "yes"
                roi["reasons"] = ["Measured on registered alternative full-card photograph."]
                roi["requests"] = []
    states = [r["inspectable"] for r in comp["rois"] if r["id"] != "artwork_print_and_stain"]
    comp["level"] = "complete" if all(v == "yes" for v in states) else "insufficient" if "no" in states else "partial"
    comp["requests"] = list(dict.fromkeys(q for r in comp["rois"] for q in r["requests"]))

    res_floor = 2.0 / src_ppm
    surface = {
        "ring": {"assessed": ring_assessed, "reason": "" if ring_assessed else "Border could not be measured or the photo is too small/overexposed."},
        "glare": glare, "lighting_images_used": len(light_dicts),
        "artwork_relief_assessed": relief_assessed,
        "artwork_print_and_stain_assessed": False,
        "artwork_note": "Artwork relief is judged only from differences between registered lighting photos. Print lines, "
                        "staining and foil damage inside the artwork cannot be separated from artwork content in photos.",
        "quality_feedback": quality_feedback,
    }
    result = {
        "side": side, "ok": True,
        "exterior_screen": screen_exterior(img, det.quad),
        "detection": {"card_width_px": round(det.card_width_px), "canvas": [w, h], "px_per_mm": round(ppm, 2),
                      "source_px_per_mm": round(src_ppm, 2), "source_scale": round(src_scale, 4),
                      "transform_original_to_canvas": np.asarray(M).round(8).tolist(), "rectangularity": round(det.rectangularity, 3),
                      "warnings": det.warnings, "source_sha256": primary["sha256"]},
        "resolution": {"min_resolvable_feature_mm": round(res_floor, 3),
                       "note": f"Features narrower than about {res_floor:.2f} mm are below what this photo can resolve; "
                               "none are reported as physical damage."},
        "quality": quality, "centering": cen, "wear": wear, "surface": surface,
        "registration": {"lighting": reg_info, "lighting_stack": {
            "illumination": stack.illumination,
            "images": stack.count, "diversity_ratio": round(float(stack.diversity_ratio), 2), "diversity_ok": stack.diversity_ok,
            "noise_sigma": round(float(stack.noise_sigma), 3), "max_residual_px": round(float(stack.max_residual_px), 2)},
            "macros": macro_out},
        "completeness": comp, "findings": findings, "view_analysis": views,
        "physical_reconciliation": physical_reconciliation,
        "overlays": _overlays(cen, findings, glare, w, h),
        "detector_note": "All detectors are hand-written classical image-processing rules (OpenCV/numpy). No trained "
                         "or pretrained defect model is used, and thresholds are uncalibrated until validated on labeled outcomes.",
    }
    return to_py(result), {"rect": rect, "evidence": evidence_files, "originals": originals}
