"""Per-photo execution ledger: actual pixel measurements plus existing detector evidence.

Quality/texture statistics are diagnostic observations, not validated physical defect labels.
Partial views never pretend to measure whole-card geometry.
"""
from __future__ import annotations

import math
import cv2
import numpy as np

from ..deep_photo_analysis import deep_photo_analysis
from .prep import sha256
from .optical import OPTICAL_CHECKS, optical_metrics
from .precision import measure, texture as texture_metrics, TEXTURE
from .local_inspection import LOCAL_CHECKS, inspect_local

PIXEL_CHECKS = (
    "width_px", "height_px", "megapixels", "aspect_ratio", "region_coverage",
    "luminance_mean", "luminance_std", "luminance_p10", "luminance_p50", "luminance_p90",
    "contrast_range", "highlight_fraction", "shadow_fraction", "dark_fraction",
    "red_mean", "green_mean", "blue_mean", "red_std", "green_std", "blue_std",
    "chroma_mean", "chroma_std", "saturation_mean", "saturation_std",
    "laplacian_variance", "laplacian_abs_mean", "sobel_x_energy", "sobel_y_energy",
    "gradient_mean", "gradient_std", "gradient_p90", "edge_density",
    "horizontal_edge_fraction", "vertical_edge_fraction", "canny_edge_density",
    "local_residual_std", "local_residual_p90", "coarse_residual_std",
    "entropy", "jpeg_horizontal_block_ratio", "jpeg_vertical_block_ratio",
    "illumination_variation", "cardstock_density_candidates", "surface_texture_candidates",
    "surface_texture_gradient_mean", "surface_texture_gradient_std",
)
GEOMETRY_CHECKS = (
    "card_detected", "card_width_px", "card_height_px", "rectangularity", "perspective_skew",
    "centering_horizontal", "centering_vertical", "centering_uncertainty",
    "corner_whitening", "corner_rounding", "corner_chip", "corner_fray", "corner_missing_stock",
    "corner_softness", "edge_whitening", "edge_rough_cut", "edge_notch", "edge_layer_anomaly",
    "surface_linear_mark", "surface_spot", "surface_stain", "surface_relief_line",
    "surface_relief_dipole", "surface_gloss_variation", "surface_periodic_banding",
    "alteration_indicator", "registration", "registered_region_comparison",
)
CHECKS = PIXEL_CHECKS + GEOMETRY_CHECKS + OPTICAL_CHECKS + LOCAL_CHECKS


def new_view(data, side, role, slot=None, name=None):
    return {"side": side, "role": role, "slot": slot, "name": name or role,
            "sha256": sha256(data), "status": "unable_to_assess", "usable": False,
            "checks": {key: {"status": "unable_to_assess", "reason": "No suitable evidence"} for key in CHECKS},
            "requests": []}


def record(row, name, value, reason=None):
    if isinstance(value, (float, np.floating, int, np.integer, np.bool_)):
        value = float(value)
        if not math.isfinite(value):
            value = None
        elif value.is_integer():
            value = int(value)
        else:
            value = round(value, 5)
    row["checks"][name] = ({"status": "evaluated", "value": value} if value is not None
                           else {"status": "unable_to_assess", "reason": reason or "No reliable measurement"})


def _native_block_ratios(image, mask=None, quad=None):
    """Measure across native 8-pixel boundaries, never on a resized or warped view.

    Use at most a 512-pixel square centered on the card or close-up. Align
    its origin to the source grid and exclude pairs outside the verified area.
    """
    h, w = image.shape[:2]
    cx, cy = quad.mean(axis=0) if quad is not None else (w / 2, h / 2)
    x = max(0, min(w - 512, int(cx) - 256)) // 8 * 8
    y = max(0, min(h - 512, int(cy) - 256)) // 8 * 8
    gray = cv2.cvtColor(image[y:y+512, x:x+512], cv2.COLOR_BGR2GRAY).astype(np.float32)
    if quad is not None:
        area = np.zeros(gray.shape, np.uint8)
        cv2.fillConvexPoly(area, np.rint(quad - [x, y]).astype(np.int32), 1)
        valid = area.astype(bool)
    elif mask is not None:
        valid = mask[y:y+512, x:x+512] > 0
    else:
        valid = np.ones(gray.shape, bool)
    out = {}
    for axis, name in ((1, "jpeg_horizontal_block_ratio"), (0, "jpeg_vertical_block_ratio")):
        diff = np.abs(np.diff(gray, axis=axis))
        pairs = valid[:, 1:] & valid[:, :-1] if axis else valid[1:, :] & valid[:-1, :]
        boundary = np.arange(diff.shape[axis]) % 8 == 7
        boundary = boundary[None, :] if axis else boundary[:, None]
        on, off = diff[pairs & boundary], diff[pairs & ~boundary]
        if on.size and off.size and off.mean() > 0:
            out[name] = float(on.mean() / off.mean())
    return out


def _luminance_percentiles(hist):
    """Linear sample quantiles via the already required 8-bit entropy histogram."""
    cumulative = hist.cumsum()
    positions = (cumulative[-1] - 1) * np.array([.1, .5, .9])
    low = np.searchsorted(cumulative, np.floor(positions), side="right")
    high = np.searchsorted(cumulative, np.ceil(positions), side="right")
    return low + (high - low) * (positions % 1)


def inspect_pixels(row, img, *, mask=None, ppm=None, source=None, quad=None):
    if img is None or not img.size:
        row["requests"].append("Retake: file could not be decoded.")
        return row
    h, w = img.shape[:2]
    k = min(1., 768. / max(w, h))
    size = (max(1, round(w*k)), max(1, round(h*k)))
    sample = cv2.resize(img, size, interpolation=cv2.INTER_AREA) if k < 1 else img
    gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
    valid = cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST) > 0 if mask is not None else np.ones(gray.shape, bool)
    row["resolution"] = [w, h]
    for key, value in (("width_px", w), ("height_px", h), ("megapixels", w*h/1e6), ("aspect_ratio", w/h)):
        record(row, key, value)
    if mask is not None:
        record(row, "region_coverage", valid.mean())
    if min(size) < 3 or not valid.any():
        row["requests"].append("Retake: too few usable pixels.")
        return row
    row["status"] = "evaluated"
    row["region_verified"] = mask is not None
    pixels = gray[valid]
    hist = np.bincount(pixels, minlength=256).astype(float)
    lum = pixels.astype(np.float32)
    p10,p50,p90 = _luminance_percentiles(hist)
    clipped = cv2.countNonZero(cv2.inRange(sample, (250,250,250), (255,255,255))[valid]) / lum.size
    shadows = hist[:16].sum() / lum.size
    lap = cv2.Laplacian(gray, cv2.CV_32F)[valid]
    dx = cv2.Sobel(gray, cv2.CV_32F, 1, 0)[valid]
    dy = cv2.Sobel(gray, cv2.CV_32F, 0, 1)[valid]
    grad = np.hypot(dx,dy)
    prob = hist[hist>0]/hist.sum()
    lab = cv2.cvtColor(sample,cv2.COLOR_BGR2LAB)[valid].astype(np.float32)
    chroma = np.hypot(lab[:,1]-128,lab[:,2]-128)
    saturation = cv2.cvtColor(sample,cv2.COLOR_BGR2HSV)[...,1][valid]
    gf = gray.astype(np.float32)
    residual = np.abs(gf-cv2.GaussianBlur(gf,(0,0),1.5))[valid]
    coarse = np.abs(gf-cv2.GaussianBlur(gf,(0,0),6))[valid]
    illumination = cv2.GaussianBlur(gf,(0,0),12)[valid]
    metrics = {
        "luminance_mean": lum.mean(), "luminance_std": lum.std(),
        "luminance_p10": p10,"luminance_p50":p50,"luminance_p90":p90,"contrast_range":p90-p10,
        "highlight_fraction":clipped,"shadow_fraction":shadows,"dark_fraction":hist[:40].sum()/lum.size,
        "chroma_mean":chroma.mean(),"chroma_std":chroma.std(),"saturation_mean":saturation.mean(),
        "saturation_std":saturation.std(),"laplacian_variance":lap.var(),"laplacian_abs_mean":np.abs(lap).mean(),
        "sobel_x_energy":np.mean(dx**2),"sobel_y_energy":np.mean(dy**2),"gradient_mean":grad.mean(),
        "gradient_std":grad.std(),"gradient_p90":np.percentile(grad,90),"edge_density":(grad>80).mean(),
        "horizontal_edge_fraction":(np.abs(dy)>80).mean(),"vertical_edge_fraction":(np.abs(dx)>80).mean(),
        "canny_edge_density":(cv2.Canny(gray,50,150)[valid]>0).mean(),"local_residual_std":residual.std(),
        "local_residual_p90":np.percentile(residual,90),"coarse_residual_std":coarse.std(),
        "entropy":-(prob*np.log2(prob)).sum(),"illumination_variation":illumination.std(),
    }
    for i,color in enumerate(("blue","green","red")):
        channel=sample[...,i][valid]
        metrics[color+"_mean"]=channel.mean()
        metrics[color+"_std"]=channel.std()
    if source is None:
        metrics.update(_native_block_ratios(img, mask=mask))
    else:
        metrics.update(_native_block_ratios(source, quad=quad))
    for key,value in metrics.items():
        record(row,key,value)
    # Keep whole-frame diagnostics separate from verified card-region checks.
    # Unmatched views may contain a desk, sleeve, or another card.
    if mask is None:
        try:
            texture = optical_metrics(gray, valid)
            if texture:
                row["frame_texture"] = {
                    "measurements": texture,
                    "note": "Whole photo including any background. Card location unverified. Excluded from grading.",
                }
        except (cv2.error, ValueError, FloatingPointError) as exc:
            row["requests"].append("Whole-frame texture unavailable: " + type(exc).__name__)
    # Optical texture metrics require verified card pixels, not surrounding background.
    if mask is not None:
        try:
            for key, value in optical_metrics(gray, valid).items():
                record(row, key, value)
        except (cv2.error, ValueError, FloatingPointError) as exc:
            for key in OPTICAL_CHECKS[:-2]:
                if row["checks"][key]["status"] != "evaluated":
                    row["checks"][key] = {"status":"failed","reason":type(exc).__name__}
    if mask is not None:
        try:
            measure(row, TEXTURE, texture_metrics, sample, valid)
            local = inspect_local(img, mask)
            if local:
                for key,value in local["measurements"].items():
                    record(row,key,value)
                row["local_inspection"] = local
        except (cv2.error, ValueError, FloatingPointError) as exc:
            for key in LOCAL_CHECKS:
                row["checks"][key] = {"status":"failed","reason":type(exc).__name__}
    elif min(w, h) >= 64:
        # No trusted transform. Inspect the visible frame without crediting
        # the card-specific local checks or recording negative findings.
        try:
            frame = inspect_local(sample, np.ones(gray.shape, np.uint8))
            if frame:
                frame["note"] = "Unverified image region. Background and reflections may be included. Excluded from grading."
                row["frame_inspection"] = frame
        except (cv2.error, ValueError, FloatingPointError) as exc:
            row["frame_failure"] = type(exc).__name__
    if min(w,h)<600: row["requests"].append("Retake with higher resolution.")
    if lap.var()<20: row["requests"].append("Refocus; fine details look soft.")
    if clipped>.10: row["requests"].append("Reduce glare or exposure.")
    if shadows>.35: row["requests"].append("Use brighter, even lighting.")
    # Existing deep inspection methods, only with verified card pixels and measured scale.
    if mask is not None and ppm and ppm>0 and valid.sum()>=100:
        try:
            deep=deep_photo_analysis(sample,valid.astype(np.uint8)*255,ppm*k)
            density,texture=deep["cardstock"],deep["texture"]
            record(row,"cardstock_density_candidates",len(density.get("regions",[])) if lum.std()>30 else None)
            record(row,"surface_texture_candidates",len(texture.get("anomalies",[])) if np.isfinite(texture.get("gradient_std",np.nan)) else None)
            record(row,"surface_texture_gradient_mean",texture.get("mean_gradient"))
            record(row,"surface_texture_gradient_std",texture.get("gradient_std"))
            row["optical_candidates"]={"density":density.get("regions",[])[:12],"texture":texture.get("anomalies",[])[:12],
                "sample_size":list(size),"note":"Unvalidated optical signals, not confirmed damage."}
        except Exception as exc:
            for key in PIXEL_CHECKS[-4:]:
                row["checks"][key]={"status":"failed","reason":type(exc).__name__}
    return row


# Keep the 90 check keys for every upload. Only count a missing result as
# inconclusive if that kind of photo can actually supply it.
COMPARISONS = {"registration", "registered_region_comparison", "registered_ssim", "registered_gradient_agreement"}
JOINT = {"surface_relief_line", "surface_relief_dipole", "surface_gloss_variation", "surface_periodic_banding"}
FULL_VIEW = set(GEOMETRY_CHECKS) - COMPARISONS - JOINT


def _scope_reason(row, key):
    primary = row["role"] == "primary"
    if primary and key in COMPARISONS:
        return "This is the reference photo. Comparisons are reported on the other views."
    if not primary and key in JOINT:
        return "Joint lighting checks are reported once on the primary view."
    if key in FULL_VIEW and not primary and row["checks"]["card_detected"].get("value") is None:
        return "A partial view cannot measure the full card. See the primary view."
    if key.startswith("frequency_") and row["checks"]["region_coverage"].get("value", 1) < .95:
        return "Frequency analysis requires a nearly complete image without masked borders."
    return None


def summarize_views(rows):
    counts = {"evaluated": 0, "unable_to_assess": 0, "not_applicable": 0, "failed": 0}
    measured = set()
    for row in rows:
        for key, item in row["checks"].items():
            if row["status"] == "evaluated" and item["status"] == "unable_to_assess":
                reason = _scope_reason(row, key)
                if reason:
                    item.update(status="not_applicable", reason=reason)
                elif item["reason"] == "No suitable evidence":
                    if key in COMPARISONS:
                        item["reason"] = "The images could not be compared reliably."
                    elif not row.get("region_verified"):
                        item["reason"] = "Card location unverified. See independent photo measurements."
                    elif key.startswith("corner_"):
                        item["reason"] = "Not all corner profiles could be measured. See individual close-ups."
                    else:
                        item["reason"] = "Insufficient visible detail for this measurement."
            counts[item["status"]] += 1
            if item["status"] == "evaluated":
                measured.add(key)
        row["measurement_counts"] = {status: sum(i["status"] == status for i in row["checks"].values())
                                     for status in counts}
    return {
        "unique_checks_evaluated": len(measured), "registered_checks": len(CHECKS),
        "photo_count": len(rows), "photos_decoded": sum(bool(r.get("decoded")) for r in rows),
        "photos_with_measurements": sum(r["status"] == "evaluated" for r in rows),
        "photos_used": sum(bool(r["usable"]) for r in rows),
        "checks_total": len(rows)*len(CHECKS), "counts": counts, "photos": rows,
        "note": ("Each photo is checked for what it can show. Whole-card geometry and joint lighting "
                 "measurements do not apply to every close-up. Independent observations do not confirm damage."),
    }
