"""Single-side inspection pipeline: bytes in -> findings, measurements, completeness, evidence out.

Stages: decode -> card detection -> rectification (+transform kept) -> centering -> multi-photo registration (ECC)
-> corner/edge/surface detectors -> artifact-vs-physical classification -> alteration indicators -> macro
registration (ORB) -> evidence crops from the original photos -> completeness.
"""
from __future__ import annotations

import cv2
import numpy as np

from ..findings import assign_ids, new_finding
from ..shots import check_slot
from ..smart_filtering import analyze_all_findings_with_best_technology, aggressive_filter_findings
from .centering import measure_centering
from .completeness import assess_completeness
from .context import make_ctx
from .corners import analyze_corners
from .detect import CARD_W_MM, choose_canvas_width, decode_image, detect_card, rectify
from .edges import analyze_edges
from .evidence import write_evidence
from .lighting import build_stack
from .prep import sha256
from .quality import assess_quality
from .register import register_ecc, register_orb
from . import surface as surf
from .view_analysis import new_view, inspect_pixels, record
from .optical import compare_registered
from ..vision_runtime import inspect_models


def to_py(obj):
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
    if abs(dev) > 0.025 and skew < 0.04 and not det.warnings:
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


def _view(data, side, role, img, slot=None, name=None, mask=None, ppm=None):
    row = new_view(data, side, role, slot, name)
    try:
        inspect_pixels(row, img, mask=mask, ppm=ppm)
        if mask is not None and row["status"] == "evaluated":
            vision = inspect_models(img, mask)
            if vision is not None:
                row["experimental_vision"] = vision
    except Exception as exc:
        row["requests"].append("Image inspection interrupted: " + type(exc).__name__)
        for check in row["checks"].values():
            if check["status"] == "unable_to_assess":
                check.update(status="failed", reason=type(exc).__name__)
    return row


def _geometry(row, det, cen=None, quality=None):
    record(row, "card_detected", bool(det and det.ok))
    if det and det.ok:
        record(row, "card_width_px", det.card_width_px)
        record(row, "card_height_px", det.card_height_px)
        record(row, "rectangularity", det.rectangularity)
        if quality:
            record(row, "perspective_skew", quality.get("perspective_skew"))
        if cen and cen.get("measurable"):
            record(row, "centering_horizontal", cen.get("lr_share_pct"))
            record(row, "centering_vertical", cen.get("tb_share_pct"))
            record(row, "centering_uncertainty", cen.get("uncertainty_pct"))


def _independent_full_view(row, rect, mask, cen, quality, det, side, ppm):
    """Run the classical condition detectors on this individual full view.
    These findings are advisory; the existing multi-light assessment remains authoritative.
    """
    if not quality.get("sufficient_for", {}).get("corners") or quality.get("sharpness_var",0)<20:
        return
    try:
        measurable=bool(cen.get("measurable"))
        ctx=make_ctx(rect,mask,cen.get("border_lab",[128.,128.,128.]),ppm,
                     det.card_width_px/CARD_W_MM,measurable)
        corners,cf,excl=analyze_corners(ctx,side,[])
        edges,ef=analyze_edges(ctx,side,[],excl)
        # The individual detectors can only support negative results where they measured the region.
        all_candidates=cf+ef
        local_ring=surf.build_ring(mask,cen,ppm) if measurable else None
        ring_ok=local_ring is not None and quality["sufficient_for"].get("ring_surface")
        if ring_ok:
            stack=build_stack(rect,mask,[],ppm)
            resid=[surf._ring_resid(cv2.cvtColor(rect,cv2.COLOR_BGR2LAB).astype(np.float32),local_ring,ppm)]
            sf,_=surf.detect_ring(ctx,local_ring,stack,side,resid)
            all_candidates+=sf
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
        # Do not mark negative layer-anomaly checks as measured without window-level coverage.
        summarize("edge_layer_anomaly",False)
        for cat in ("surface_linear_mark","surface_spot","surface_stain"):
            summarize(cat,bool(ring_ok))
        row["independent_condition"]={"scope":"Individual full-card view; surface checks limited to measurable border",
            "candidates":[{"category":f["category"],"box":f["box"],"classification":f["classification"],
                           "measurements":f["measurements"]} for f in all_candidates[:100]],
            "candidate_count":len(all_candidates),"canvas":[int(rect.shape[1]),int(rect.shape[0])],
            "note":"Single-view candidates, not added to the fused grade or counted twice."}
    except (cv2.error, ValueError, KeyError, ArithmeticError) as exc:
        row["requests"].append("Independent condition inspection unavailable: "+type(exc).__name__)


def _remaining_views(side, lighting, macros, reason):
    rows = []
    for i, data in enumerate(lighting or []):
        row = _view(data, side, f"light{i+1}", _safe_decode(data))
        row["requests"].append(reason)
        rows.append(row)
    for i, item in enumerate(macros or []):
        name, data, *extra = item if isinstance(item, tuple) else (f"macro{i+1}", item)
        row = _view(data, side, f"macro{i+1}", _safe_decode(data), extra[0] if extra else None, name)
        row["requests"].append(reason)
        rows.append(row)
    return rows


def analyze_side(data: bytes, side: str, lighting: list[bytes] | None = None, macros: list | None = None):
    """Returns (result_dict, artifacts). artifacts = {rect, evidence{name:bytes}, originals{role:bytes}}."""
    img = _safe_decode(data)
    base = {"side": side, "ok": False}
    if img is None:
        base["reason"] = "The file could not be decoded as an image."
        base["view_analysis"] = [_view(data, side, "primary", img)] + _remaining_views(side, lighting, macros, "Primary photo unavailable; cannot register this view.")
        return base, None
    det = detect_card(img)
    if not det.ok:
        base["reason"] = det.reason
        row = _view(data, side, "primary", img)
        _geometry(row, det)
        base["view_analysis"] = [row] + _remaining_views(side, lighting, macros, "Primary card not located; cannot register this view.")
        return base, None

    cw = choose_canvas_width(det)
    rect, mask, M = rectify(img, det, cw, with_transform=True)
    h, w = rect.shape[:2]
    ppm = cw / CARD_W_MM
    src_ppm = det.card_width_px / CARD_W_MM
    src_scale = max(1.0, det.card_width_px / cw)

    cen = measure_centering(rect)
    ring = surf.build_ring(mask, cen, ppm) if cen.get("measurable") else None
    glare = surf.glare_report(rect, mask, ring, ppm)
    quality = assess_quality(det, rect, mask, cen, glare)
    primary = _view(data, side, "primary", rect, mask=mask, ppm=ppm)
    primary["source_resolution"] = list(img.shape[:2][::-1])
    _geometry(primary, det, cen, quality)
    primary["usable"] = True
    _independent_full_view(primary, rect, mask, cen, quality, det, side, ppm)
    views = [primary]

    # ---- additional lighting photos: rectify at the same canvas width, then register to the primary ----
    reg_info, light_dicts, evidence_lights = [], [], []
    originals = {"primary": data}
    sources = [{"role": "primary", "sha256": sha256(data)}]
    for i, lb in enumerate(lighting or []):
        role = f"light{i + 1}"
        originals[role] = lb
        limg = _safe_decode(lb)
        ldet = detect_card(limg) if limg is not None else None
        if ldet is None or not ldet.ok:
            row = _view(lb, side, role, limg)
            views.append(row)
            _geometry(row, ldet)
            record(row, "registration", False)
            row["requests"].append("Retake: entire card not found in angled view.")
            reg_info.append({"role": role, "ok": False, "reason": "Card not found in this photo.", "sha256": sha256(lb)})
            continue
        lrect, lmask, Ml = rectify(limg, ldet, cw, with_transform=True)
        lcen = measure_centering(lrect)
        lring = surf.build_ring(lmask, lcen, ppm) if lcen.get("measurable") else None
        lquality = assess_quality(ldet, lrect, lmask, lcen, surf.glare_report(lrect, lmask, lring, ppm))
        row = _view(lb, side, role, lrect, mask=lmask, ppm=ppm)
        views.append(row)
        _geometry(row, ldet, lcen, lquality)
        _independent_full_view(row, lrect, lmask, lcen, lquality, ldet, side, ppm)
        row["source_resolution"] = list(limg.shape[:2][::-1])
        try:
            res = register_ecc(rect, lrect, mask)
        except (cv2.error, ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
            res = {"ok": False, "reason": "Registration failed: " + type(exc).__name__}
        record(row, "registration", bool(res["ok"]))
        row["usable"] = bool(res["ok"])
        if res["ok"]:
            record(row, "registered_region_comparison", res.get("cc"))
            try:
                valid = (mask > 0) & (res["valid"] > 0)
                for key, value in compare_registered(rect, res["aligned"], valid).items():
                    record(row, key, value)
            except (cv2.error, ValueError, KeyError) as exc:
                row["requests"].append("Registered optical comparison unavailable: " + type(exc).__name__)
        else:
            row["requests"].append("Retake: angled view did not align with primary.")
        reg_info.append({"role": role, "ok": res["ok"], "reason": res.get("reason", ""), "cc": round(res.get("cc", 0.0), 3),
                         "residual_shift_px": round(res.get("residual_shift_px", 0.0), 2), "sha256": sha256(lb)})
        originals[role] = lb
        sources.append({"role": role, "sha256": sha256(lb)})
        if res["ok"]:
            res["role"] = role
            light_dicts.append(res)
            evidence_lights.append({"role": role, "img": limg, "to_canvas": res["to_template"] @ Ml,
                                    "scale": max(1.0, ldet.card_width_px / cw)})
    aligned = [d["aligned"] for d in light_dicts]

    cen_ok = bool(cen.get("measurable"))
    ctx = make_ctx(rect, mask, cen["border_lab"] if cen_ok else [128.0, 128.0, 128.0], ppm, src_ppm, cen_ok)

    corners, cfind, excl = analyze_corners(ctx, side, aligned)
    edges, efind = analyze_edges(ctx, side, aligned, excl)
    if not cen_ok:
        for c in corners:
            c["status"] = "not_measurable"
            c["notes"] = ["Border could not be measured, so whitening cannot be judged."]
        for e in edges:
            e["status"] = "not_measurable"
            e["notes"] = ["Border could not be measured, so whitening cannot be judged."]
    wear = {"corners": corners, "edges": edges, "border_is_light": bool(ctx.light_border)}

    stack = build_stack(rect, mask, light_dicts, ppm)
    sfind = []
    ring_assessed = False
    if ring is not None and quality["sufficient_for"]["ring_surface"]:
        ring_assessed = True
        imgs = [rect] + aligned
        resid = [surf._ring_resid(cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32), ring, ppm) for im in imgs]
        rf, taken = surf.detect_ring(ctx, ring, stack, side, resid)
        sfind += rf
    else:
        taken = [np.zeros((h, w), np.uint8)]
    relief_assessed = bool(stack.count >= 2 and stack.diversity_ok and quality["sufficient_for"]["corners"])
    if relief_assessed:
        sfind += surf.detect_differential(ctx, stack, side, taken[0])
    gfind = surf.glare_findings(ctx, stack, [rect] + aligned, side)
    afind = _alteration_indicators(det, side, w, h)

    findings = cfind + efind + sfind + gfind + afind

    # Smart filtering: automatically eliminate dust, noise, and artifacts
    filter_result = aggressive_filter_findings(findings)
    # Preserve original detector findings and classifications for review. The heuristic
    # filter is advisory: it cannot establish that a candidate is dust or noise.
    quality_feedback = filter_result.get("quality_issues", [])

    assign_ids(findings, side)

    # ---- macro photos: registered by ORB so findings can show a closer look ----
    macro_out = []
    for i, item in enumerate(macros or []):
        slot = None
        if isinstance(item, tuple):
            name, mb, *rest = item
            slot = rest[0] if rest else None
        else:
            name, mb = f"macro{i + 1}", item
        m = {"index": i, "name": name, "slot": slot, "sha256": sha256(mb), "registered": False}
        mimg = _safe_decode(mb)
        if mimg is None:
            m["reason"] = "Could not decode."
        else:
            try:
                r = register_orb(rect, mimg)
            except (cv2.error, ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
                r = {"ok": False, "reason": "Registration failed: " + type(exc).__name__}
            m["inliers"] = r.get("inliers", 0)
            if r.get("ok"):
                H = r["to_template"]
                mh, mw = mimg.shape[:2]
                pts = cv2.perspectiveTransform(np.float32([[[0, 0], [mw, 0], [mw, mh], [0, mh]]]), H.astype(np.float32))[0]
                x0, y0 = pts.min(axis=0); x1, y1 = pts.max(axis=0)
                scale = 1.0 / float(np.sqrt(abs(np.linalg.det(H[:2, :2])) + 1e-12))
                if (x1 - x0) * (y1 - y0) <= 1.5 * w * h and scale >= 1.0:
                    footprint = [float(x0), float(y0), float(x1), float(y1)]
                    chk = check_slot(slot, footprint, w, h) if slot else {"ok": True, "note": ""}
                    m.update(registered=True, footprint=footprint, slot_valid=chk["ok"],
                             to_canvas=H, scale=scale, img=mimg, macro_px_per_mm=round(scale * ppm, 1))
                    if not chk["ok"]:
                        m["reason"] = chk["note"]
                else:
                    m["reason"] = "Registration was geometrically implausible; not used."
            else:
                m["reason"] = r.get("reason", "")
        if m.get("registered") and m.get("slot_valid", True):
            # Analyze native close-up pixels within the registered card silhouette.
            try:
                inv = np.linalg.inv(m["to_canvas"])
                native_mask = cv2.warpPerspective(mask, inv, (mimg.shape[1], mimg.shape[0]), flags=cv2.INTER_NEAREST)
                row = _view(mb, side, f"macro{i+1}", mimg, slot, name, native_mask, m["macro_px_per_mm"])
                row["usable"] = row["status"] == "evaluated" and bool(np.any(native_mask))
                row["footprint"] = m["footprint"]
                record(row, "registered_region_comparison", m["inliers"])
                # Warp only for matched-region comparison; native-resolution metrics remain separate.
                aligned_macro = cv2.warpPerspective(mimg, m["to_canvas"], (w,h))
                footprint_mask = cv2.warpPerspective(np.ones(mimg.shape[:2],np.uint8),
                                                     m["to_canvas"],(w,h),flags=cv2.INTER_NEAREST)
                for key, value in compare_registered(rect, aligned_macro, (mask>0)&(footprint_mask>0)).items():
                    record(row, key, value)
            except (cv2.error, np.linalg.LinAlgError):
                row = _view(mb, side, f"macro{i+1}", mimg, slot, name)
                row["requests"].append("Retake: close-up transform could not be verified.")
        else:
            row = _view(mb, side, f"macro{i+1}", mimg, slot, name)
            row["requests"].append(m.get("reason") or "Retake: close-up could not be matched to the card.")
        record(row, "registration", row["usable"])
        views.append(row)
        macro_out.append(m)
        originals[f"macro{i + 1}"] = mb
        sources.append({"role": f"macro{i + 1}", "sha256": m["sha256"]})

    evidence_files = write_evidence(findings, side, rect, img, M, src_scale, evidence_lights, stack,
                                    [m for m in macro_out if m.get("registered") and m.get("slot_valid", True)], sources)

    comp = assess_completeness(quality, ctx, stack, wear, macro_out, reg_info)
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
        "detection": {"card_width_px": round(det.card_width_px), "canvas": [w, h], "px_per_mm": round(ppm, 2),
                      "source_px_per_mm": round(src_ppm, 2), "source_scale": round(src_scale, 4),
                      "transform_original_to_canvas": np.asarray(M).round(8).tolist(), "rectangularity": round(det.rectangularity, 3),
                      "warnings": det.warnings, "source_sha256": sources[0]["sha256"]},
        "resolution": {"min_resolvable_feature_mm": round(res_floor, 3),
                       "note": f"Features narrower than about {res_floor:.2f} mm are below what this photo can resolve; "
                               "none are reported as physical damage."},
        "quality": quality, "centering": cen, "wear": wear, "surface": surface,
        "registration": {"lighting": reg_info, "lighting_stack": {
            "images": stack.count, "diversity_ratio": round(float(stack.diversity_ratio), 2), "diversity_ok": stack.diversity_ok,
            "noise_sigma": round(float(stack.noise_sigma), 3), "max_residual_px": round(float(stack.max_residual_px), 2)},
            "macros": macro_out},
        "completeness": comp, "findings": findings, "view_analysis": views,
        "overlays": _overlays(cen, findings, glare, w, h),
        "detector_note": "All detectors are hand-written classical image-processing rules (OpenCV/numpy). No trained "
                         "or pretrained defect model is used, and thresholds are uncalibrated until validated on labeled outcomes.",
    }
    return to_py(result), {"rect": rect, "evidence": evidence_files, "originals": originals}
