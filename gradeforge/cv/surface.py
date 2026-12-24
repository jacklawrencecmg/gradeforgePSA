"""Surface inspection.

Two evidence paths, kept separate on purpose:
  * Border ring (no artwork): marks stand out against a uniform background. Works with one photo, but a single
    photo can never separate physical damage from artifacts, so those findings stay 'indeterminate'.
  * Lighting differential (needs >= 2 registered photos): subtracting registered lighting variants cancels
    artwork and keeps whatever changes with light angle (scratches, creases, dents, gloss). This is the only
    path that can say anything about the artwork area.
Print lines, staining and foil damage inside the artwork are NOT assessed: they are indistinguishable from
artwork content in a flat photograph.
"""
from __future__ import annotations

import cv2
import numpy as np

from ..findings import new_finding
from .artifacts import classify_candidate
from .context import Ctx
from .geom import inside_distance, resolvability
from .lighting import LightingStack
from .prep import robust_sigma, smooth_envelope
from .ridge import line_candidates, ridge_z

DIFFERENTIAL_CHECKS = ("surface_relief_line", "surface_relief_dipole",
                       "surface_gloss_variation", "surface_periodic_banding")


def build_ring(mask: np.ndarray, cen: dict, ppm: float) -> np.ndarray:
    h, w = mask.shape
    inside = (mask > 0).astype(np.uint8)
    dist_in = inside_distance(inside)
    m = int(round(0.19 * ppm))
    l, r, t, b = (int(round(cen[k])) for k in ("left_px", "right_px", "top_px", "bottom_px"))
    art = np.zeros((h, w), np.uint8)
    art[max(0, t - m):max(0, h - b + m), max(0, l - m):max(0, w - r + m)] = 1
    return ((dist_in >= 1.1 * ppm) & (art == 0)).astype(np.uint8)


def glare_report(rect: np.ndarray, mask: np.ndarray, ring: np.ndarray | None, px_per_mm: float) -> dict:
    card = mask > 0
    clipped_px = (rect.min(axis=2) >= 250) & card
    frac = float(clipped_px.sum() / max(1, card.sum()))
    overexposed = False
    if ring is not None and ring.sum() > 500:
        overexposed = bool(np.median(rect.min(axis=2)[ring > 0]) >= 248)
    regions = []
    if not overexposed:
        n, labels, stats, _ = cv2.connectedComponentsWithStats(clipped_px.astype(np.uint8), connectivity=8)
        min_area = 12.0 * px_per_mm ** 2
        for i in range(1, n):
            x, y, bw, bh, area = stats[i]
            if area >= min_area:
                regions.append({"box": [int(x), int(y), int(bw), int(bh)], "area_mm2": float(area / px_per_mm ** 2)})
    return {"clipped_fraction": frac, "border_overexposed": overexposed, "regions": regions}


# ----------------------------------------------------------------------------------------------
def _ring_resid(lab: np.ndarray, ring: np.ndarray, ppm: float):
    inring = ring > 0
    k = 2 * int(round(0.8 * ppm)) + 1

    def resid(ch):
        med = float(np.median(ch[inring]))
        filled = np.clip(np.where(inring, ch, med), 0, 255).astype(np.uint8)
        return ch - cv2.medianBlur(filled, k).astype(np.float32)

    rl_raw = resid(lab[..., 0])
    ra_raw, rb_raw = resid(lab[..., 1]), resid(lab[..., 2])
    ra_raw[~inring] = 0
    rb_raw[~inring] = 0
    ra = cv2.GaussianBlur(ra_raw, (0, 0), 0.8)
    rb = cv2.GaussianBlur(rb_raw, (0, 0), 0.8)
    rc_raw = np.hypot(ra_raw, rb_raw)
    rl_raw[~inring] = 0
    rc_raw[~inring] = 0
    rl = cv2.GaussianBlur(rl_raw, (0, 0), 0.8)
    rc = cv2.GaussianBlur(rc_raw, (0, 0), 0.8)
    sl, sc = robust_sigma(rl[inring]), robust_sigma(rc[inring])
    return {"rl_raw": rl_raw, "rl": rl, "rc": rc, "ra": ra, "rb": rb, "thr_l": max(8.0, 6.0 * sl), "thr_c": max(6.0, 6.0 * sc),
            "sigma_l": sl, "sigma_c": sc}


def _per_image(pts_idx, stack: LightingStack, resid_list, ring_boxes_clip):
    out = []
    ys, xs = pts_idx
    for k, res in enumerate(resid_list):
        valid_frac = float(stack.valid[k][ys, xs].mean()) if len(ys) else 0.0
        usable = stack.valid[k][ys, xs] > 0
        vl, vc = np.abs(res["rl"][ys, xs]), res["rc"][ys, xs]
        pl, pc = float(np.percentile(vl, 90)), float(np.percentile(vc, 90))
        present = pl >= 0.8 * res["thr_l"] or pc >= 0.8 * res["thr_c"]
        signed = float(np.median(res["rl"][ys, xs]))
        if abs(signed) < 1.0:
            signed = float(np.median(vc)) * (1 if pc > pl else 0.0) or signed
        out.append({"role": stack.roles[k], "valid": valid_frac >= 0.7, "present": bool(present),
                    "signed": round(signed, 2), "p90_L": round(pl, 1), "p90_C": round(pc, 1),
                    "valid_fraction": valid_frac, "threshold_L": float(res["thr_l"]),
                    "threshold_C": float(res["thr_c"]),
                    "valid_signed_lab": [float(np.median(res[ch][ys, xs][usable])) for ch in ("rl","ra","rb")] if usable.any() else None,
                    "registration": next((dict(row) for row in stack.reg if row.get("role")==stack.roles[k]), None)})
    return out


def _near_clip(stack: LightingStack, k: int, box, ppm: float) -> bool:
    x, y, bw, bh = box
    m = int(2.0 * ppm)
    h, w = stack.clip[k].shape
    return bool(stack.clip[k][max(0, y - m):min(h, y + bh + m), max(0, x - m):min(w, x + bw + m)].any())


def _make(side, ctx, stack, category, target, box, meas, sev, cls, reasons, detector, summary, per_image, width_px):
    res = resolvability(width_px, ctx.src_ppm, ctx.ppm)
    if res["at_resolution_limit"] and cls.startswith("physical"):
        cls = "indeterminate_resolution"
        reasons = reasons + ["The feature is at or below what the photo can resolve; it cannot be characterized."]
    f = new_finding(side, category, target, box, meas, sev, cls, reasons, detector, summary,
                    support={"images_total": stack.count, "images_valid": sum(1 for e in per_image if e["valid"]),
                             "images_present": sum(1 for e in per_image if e["present"]), "per_image": per_image},
                    resolvability=res)
    return f


def _side_of(cx, cy, w, h):
    return "left" if cx < w * 0.25 else "right" if cx > w * 0.75 else "top" if cy < h / 2 else "bottom"


def detect_ring(ctx: Ctx, ring: np.ndarray, stack: LightingStack, side: str, resid_all: list) -> tuple[list, list]:
    """Returns (findings, masks_of_candidates)."""
    ppm = ctx.ppm
    prim = resid_all[0]
    inring = ring > 0
    findings, masks = [], []
    zb, zd, wid = ridge_z(prim["rl_raw"], cv2.erode(ring, np.ones((3, 3), np.uint8)))
    lines = line_candidates(np.maximum(zb, zd), wid, ppm, lo=4.0, hi=8.0)
    taken = np.zeros(ring.shape, np.uint8)

    def emit(kind_cat, pts, box, meas, sev, summary, thin, width_px):
        ys, xs = pts[:, 1].astype(int), pts[:, 0].astype(int)
        per = _per_image((ys, xs), stack, resid_all, None)
        near = any(e["present"] and _near_clip(stack, k, box, ppm) for k, e in enumerate(per))
        cls, reasons = classify_candidate(per, thin, near)
        f = _make(side, ctx, stack, kind_cat, f"ring_{_side_of(box[0] + box[2] / 2, box[1] + box[3] / 2, ctx.w, ctx.h)}",
                  box, meas, sev, cls, reasons, f"surface.{kind_cat}", summary, per, width_px)
        findings.append(f)
        taken[ys, xs] = 1

    for c in lines:
        ys, xs = c["pts"][:, 1].astype(int), c["pts"][:, 0].astype(int)
        pol = "bright" if prim["rl_raw"][ys, xs].mean() > 0 else "dark"
        emit("surface_linear_mark", c["pts"], c["box"],
             {"length_mm": round(c["length_mm"], 2), "width_px": round(c["width_px"], 2), "polarity": pol,
              "z": round(c["z"], 1), "strength": c["z"]},
             "moderate" if c["length_mm"] >= 5.0 else "minor",
             f"{pol.capitalize()} line, {c['length_mm']:.1f} mm long, about {c['width_px']:.1f} px wide (border).",
             True, c["width_px"])
    # blobs: spots and stains not already explained by a line
    mask = (((np.abs(prim["rl"]) > prim["thr_l"]) | (prim["rc"] > prim["thr_c"])) & inring).astype(np.uint8)
    mask[cv2.dilate(taken, np.ones((5, 5), np.uint8)) > 0] = 0
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    min_area = max(12, int(0.08 * ppm ** 2))
    blobs = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area < min_area:
            continue
        ys, xs = np.nonzero(labels[y:y + bh, x:x + bw] == i)
        pts = np.stack([xs + x, ys + y], axis=1).astype(np.float32)
        blobs.append((area, pts, [int(x), int(y), int(bw), int(bh)]))
    blobs.sort(key=lambda t: -t[0])
    for area, pts, box in blobs[:30]:
        area_mm2 = area / ppm ** 2
        ys, xs = pts[:, 1].astype(int), pts[:, 0].astype(int)
        dl = float(prim["rl"][ys, xs].mean())
        dc = float(prim["rc"][ys, xs].mean())
        stain = area_mm2 >= 1.0
        cat = "surface_stain" if stain else "surface_spot"
        emit(cat, pts, box, {"area_mm2": round(area_mm2, 2), "mean_dL": round(dl, 1), "mean_dChroma": round(dc, 1),
                             "strength": max(abs(dl) / prim["thr_l"], dc / prim["thr_c"])},
             "moderate" if (stain and area_mm2 >= 4.0) else "minor",
             f"{'Discoloration' if stain else 'Spot'} of {area_mm2:.1f} mm² on the border "
             f"(luminance {dl:+.0f}, chroma {dc:+.0f}).", not stain, float(np.sqrt(area)))
    return findings, [taken]


def _reg_sensitive(stack: LightingStack, ppm: float) -> np.ndarray:
    """Pixels on strong structure that is the SAME in every image (artwork edges): gradient vectors agree across
    images. Relief changes sign/strength with light, so it does not agree and is not masked."""
    gv = []
    for lum in stack.lum:
        gv.append(np.stack([cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3)]))
    mags = [np.hypot(g[0], g[1]) for g in gv]
    gmin = np.minimum.reduce(mags)
    diff = np.zeros_like(gmin)
    for i in range(len(gv)):
        for j in range(i + 1, len(gv)):
            diff = np.maximum(diff, np.hypot(gv[i][0] - gv[j][0], gv[i][1] - gv[j][1]))
    ok = stack.cover >= 2
    thr = np.percentile(gmin[ok], 85) if ok.any() else 1e9
    edge = (gmin > thr) & (diff < 0.5 * gmin)
    r = int(np.ceil(stack.max_residual_px)) + 3
    return cv2.dilate(edge.astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8))


def _fit_poly2(img: np.ndarray, region: np.ndarray, step: int = 8):
    h, w = img.shape
    yy, xx = np.mgrid[0:h:step, 0:w:step]
    sel = region[yy, xx] > 0
    xn, yn = xx[sel] / w - 0.5, yy[sel] / h - 0.5
    a = np.c_[np.ones_like(xn), xn, yn, xn * yn, xn ** 2, yn ** 2]
    v = img[yy, xx][sel]
    coef, *_ = np.linalg.lstsq(a, v, rcond=None)
    for _ in range(2):
        r = v - a @ coef
        mad = robust_sigma(r)
        keep = np.abs(r) < 3 * mad
        if keep.sum() > 20:
            coef, *_ = np.linalg.lstsq(a[keep], v[keep], rcond=None)
    # Broadcast the grid instead of allocating two full coordinate images per light.
    ys, xs = np.ogrid[:h, :w]
    xn, yn = xs / w - 0.5, ys / h - 0.5
    return (coef[0] + coef[1] * xn + coef[2] * yn + coef[3] * xn * yn + coef[4] * xn ** 2 + coef[5] * yn ** 2).astype(np.float32)


def directional_relief_tracks(z, width, valid, ppm):
    """Recover collinear ridge fragments without counting unsupported gap pixels."""
    hits = (z > 5.).astype(np.uint8)
    segments = cv2.HoughLinesP(hits, 1, np.pi/180, threshold=max(12,int(ppm)),
                              minLineLength=max(12,int(2*ppm)),
                              maxLineGap=max(2,int(.6*ppm)))
    if segments is None:
        return []
    candidates = []
    for x0,y0,x1,y1 in segments.reshape(-1, 4):
        length = float(np.hypot(x1-x0,y1-y0))
        if length < 2*ppm:
            continue
        n = int(np.ceil(length))+1
        xs = np.rint(np.linspace(x0,x1,n)).astype(int)
        ys = np.rint(np.linspace(y0,y1,n)).astype(int)
        if not np.all(valid[ys,xs]):
            continue
        supported = z[ys,xs]>5.
        if supported.mean()<.75 or np.max(z[ys,xs])<=12.:
            continue
        # Measure only the supported span; do not extend beyond evidence.
        indices=np.flatnonzero(supported)
        start,end=indices[0],indices[-1]
        pts=np.stack([xs[supported],ys[supported]],axis=1).astype(np.float32)
        w=max(1.,float(np.median(width[ys[supported],xs[supported]])))
        x,y,bw,bh=cv2.boundingRect(pts)
        pad=int(np.ceil(w/2))
        X,Y=max(0,x-pad),max(0,y-pad)
        box=[X,Y,min(z.shape[1],x+bw+pad)-X,min(z.shape[0],y+bh+pad)-Y]
        candidates.append(dict(pts=pts,box=box,length_mm=length*(end-start)/(n-1)/ppm,
                               width_px=w,z=float(np.max(z[ys,xs]))))
    return sorted(candidates,key=lambda c:-c["length_mm"])[:60]

def _split_crossing(candidate, ppm, z):
    """Separate two intersecting, near-perpendicular ridges only with four supported arms."""
    pts = candidate["pts"]
    x, y, w, h = candidate["box"]
    if min(w, h) < 2 * ppm or len(pts) > .4 * w * h:
        return [candidate]
    _, axes = np.linalg.eigh(np.cov(pts.T))
    coords = (pts - pts.mean(axis=0)) @ axes
    center = np.median(coords, axis=0)
    radius = max(2., .3 * ppm)
    offsets = coords - center
    parts = []
    covered = np.zeros(len(pts), dtype=bool)
    for axis in (0, 1):
        selected = np.abs(offsets[:, 1-axis]) <= radius
        along = offsets[selected, axis]
        if not along.size or along.min() > -ppm or along.max() < ppm:
            return [candidate]
        span = float(np.ptp(along)) + 1
        width = len(along) / span
        if span < max(2 * ppm, 4 * width) or len(np.unique(np.rint(along))) < .8 * span:
            return [candidate]
        covered |= selected
        arm = pts[selected]
        values = z[arm[:, 1].astype(int), arm[:, 0].astype(int)]
        parts.append(dict(candidate, pts=arm, box=list(cv2.boundingRect(arm)),
                          area=len(arm), length_mm=span / ppm, width_px=max(1., width),
                          z=float(values.max()), z_mean=float(values.mean())))
    return parts if covered.mean() >= .85 else [candidate]


def relief_ambiguity(ys, xs, shape, ppm, residual, spec, envelope, noise):
    """Distinguish unsupported boundary and broad optical response from localized relief."""
    h,w=shape
    margin=max(3,int(np.ceil(residual))+3)
    boundary=(xs<margin)|(xs>=w-margin)|(ys<margin)|(ys>=h-margin)
    if boundary.mean()>=.5:
        return "artifact_registration"
    signal=spec[ys,xs]
    broad=envelope[ys,xs]
    if np.median(broad)>max(12.,8*noise) and np.median(signal)<1.5*np.median(broad):
        return "indeterminate_angle_dependent"
    return None


def reversing_dipole_witness(stack, ys, xs, noise, registration_sensitive):
    """Conservative spatial optical witness, not proof of physical damage."""
    report = dict(verified=False, pairs=[])
    if (stack.count < 3 or len(set(stack.roles)) != stack.count
            or not np.isfinite(stack.max_residual_px)
            or not 0 <= stack.max_residual_px < .5
            or not 0 <= registration_sensitive < .1
            or not np.isfinite(noise) or noise < 0 or not np.size(ys)):
        return report
    threshold = max(3 * noise, 0.9)
    # Require a third valid reference view. Two-view median subtraction
    # produces opposite signs by construction and is not independent evidence.
    for i in range(1, stack.count):
        for j in range(i + 1, stack.count):
            valid = ((stack.valid[0][ys, xs] > 0) &
                     (stack.valid[i][ys, xs] > 0) &
                     (stack.valid[j][ys, xs] > 0))
            for view in (0, i, j):
                valid &= np.isfinite(stack.valid[view][ys, xs])
            coverage = float(valid.mean())
            if coverage < .7:
                continue
            a = stack.dev[i][ys, xs][valid]
            b = stack.dev[j][ys, xs][valid]
            ref = stack.dev[0][ys, xs][valid]
            if not np.isfinite([a, b, ref]).all():
                continue
            ap, an = a >= threshold, a <= -threshold
            bp, bn = b >= threshold, b <= -threshold
            # Each sign must occupy a substantial part of both views,
            # and both opposite-sign intersections must be substantial.
            fractions = [float(m.mean()) for m in (ap, an, bp, bn)]
            pn, np_ = float((ap & bn).mean()), float((an & bp).mean())
            union = (ap | an | bp | bn)
            reversal = float(((ap & bn) | (an & bp)).sum() / max(1, union.sum()))
            quiet = float((np.abs(ref) < threshold).mean())
            verified = (min(fractions) >= .2 and min(pn, np_) >= .15
                        and reversal >= .7 and quiet >= .7)
            report["pairs"].append(dict(roles=[stack.roles[i], stack.roles[j]],
                coverage=coverage, lobe_fractions=fractions,
                positive_to_negative=pn, negative_to_positive=np_,
                reversal_fraction=reversal, reference_quiet_fraction=quiet,
                verified=bool(verified)))
            report["verified"] |= bool(verified)
    return report


def detect_differential(ctx: Ctx, stack: LightingStack, side: str, ring_taken: np.ndarray,
                        *, evaluated: set[str] | None = None) -> list:
    """Report completed comparisons separately from the candidates they produced."""
    if stack.count < 2 or stack.spec is None:
        return []
    ppm = ctx.ppm
    region = ((stack.cover >= 2) & (ctx.inside > 0)).astype(np.uint8)
    region = cv2.erode(region, np.ones((int(0.6 * ppm) * 2 + 1,) * 2, np.uint8))
    if region.sum() < 1000:
        return []
    findings = []
    reg_sens = _reg_sensitive(stack, ppm)
    noise = max(stack.noise_sigma, 0.3)
    claimed = cv2.dilate(ring_taken, np.ones((7, 7), np.uint8))
    envelope=cv2.GaussianBlur(stack.spec,(0,0),max(2.,1.5*ppm))

    def per_image_dev(ys, xs):
        out = []
        for k in range(stack.count):
            usable = stack.valid[k][ys, xs] > 0
            valid = float(usable.mean()) >= 0.7
            v = float(np.median(stack.dev[k][ys, xs][usable])) if valid else 0.0
            out.append({"role": stack.roles[k], "valid": valid,
                        "present": valid and abs(v) >= 3 * noise, "signed": round(v, 2)})
        return out

    def add(cat, pts, box, meas, sev, summary, width_px, reasons_extra=None):
        ys, xs = pts[:, 1].astype(int), pts[:, 0].astype(int)
        if claimed[ys, xs].mean() > 0.5:
            return False
        sens = float(reg_sens[ys, xs].mean())
        per = per_image_dev(ys, xs)
        if cat == "surface_gloss_variation" and not any(v["present"] for v in per):
            return False
        cls, reasons = classify_candidate(per, True, False, sens, stack.max_residual_px, differential=True)
        # A one-light gloss change or a ridge without local contrast inside
        # a broad highlight requires another angle, not a damage deduction.
        if stack.count >= 3 and cls == "indeterminate_angle_dependent":
            values = [v["signed"] for v in per if v["valid"]]
            if len(values) >= 3 and sum(abs(v) >= 3 * noise for v in values) <= 1:
                x, y, w, h = box
                pad = max(3, int(ppm))
                neighborhood = stack.spec[max(0,y-pad):y+h+pad, max(0,x-pad):x+w+pad]
                background = np.median(neighborhood)
                if (cat == "surface_gloss_variation" or
                        (cat == "surface_relief_line" and background > 8 * noise and
                         np.median(stack.spec[ys, xs]) < 1.5 * background)):
                    # Check the entire footprint, including the negative
                    # halo around a bright patch after illumination correction.
                    k = max(range(len(per)), key=lambda i: abs(per[i]["signed"]))
                    patch = stack.dev[k][y:y+h, x:x+w]
                    bright = patch > max(24., 8 * noise)
                    if bright.mean() > .05 and np.count_nonzero(bright) >= ppm**2:
                        cls = "artifact_glare"
                        reasons = ["A broad highlight appears under one light. Inspect another angle."]
                    else:
                        cls = "indeterminate_angle_dependent"
                        reasons = ["Lighting change. Check this area under another light."]
        initial_classification = cls
        ambiguity = None
        dipole_witness = None
        if cls.startswith("physical"):
            ambiguity=relief_ambiguity(ys,xs,region.shape,ppm,stack.max_residual_px,stack.spec,envelope,noise)
            if ambiguity == "indeterminate_angle_dependent" and cat == "surface_relief_dipole":
                dipole_witness = reversing_dipole_witness(stack, ys, xs, noise, sens)
                if dipole_witness["verified"]:
                    ambiguity = None
                    reasons = reasons + ["Spatially corresponding opposing optical lobes across registered lighting views; physical relief candidate."]
            if ambiguity:
                cls=ambiguity
                reasons=["Boundary registration or broad optical response cannot independently establish localized physical relief."]
        reasons = reasons + (reasons_extra or [])
        cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
        tgt = "artwork"
        for name, (px, py) in {"tl": (0, 0), "tr": (ctx.w, 0), "br": (ctx.w, ctx.h), "bl": (0, ctx.h)}.items():
            if abs(cx - px) < ctx.win and abs(cy - py) < ctx.win:
                tgt, cat = f"corner_{name}", "corner_relief"
        f = _make(side, ctx, stack, cat, tgt, box, meas, sev, cls, reasons, f"surface.{cat}", summary, per, width_px)
        f["support"]["registration_residual_px"] = round(stack.max_residual_px, 2)
        diagnostics = dict(initial_classification=initial_classification, ambiguity=ambiguity,
                           registration_sensitive_fraction=sens, noise_sigma=float(noise),
                           signal_median=float(np.median(stack.spec[ys,xs])),
                           envelope_median=float(np.median(envelope[ys,xs])),
                           footprint_pixels=int(len(xs)), dipole_witness=dipole_witness, per_view=[])
        for k in range(stack.count):
            valid = stack.valid[k][ys,xs] > 0
            values = stack.dev[k][ys,xs][valid]
            diagnostics["per_view"].append(dict(role=stack.roles[k], valid_fraction=float(valid.mean()),
                positive_fraction=float((values >= 3*noise).mean()) if values.size else 0.,
                negative_fraction=float((values <= -3*noise).mean()) if values.size else 0.,
                median=float(np.median(values)) if values.size else None))
        f["support"]["relief_diagnostics"] = diagnostics
        findings.append(f)
        claimed[ys, xs] = 1
        return True

    # ---- relief lines (scratch / crease candidates) from the lighting-difference magnitude ----
    # Strong artwork edges are excluded: a gain difference between photos scales edge contrast and mimics relief
    # there, so relief cannot be assessed on those pixels from lighting differences alone.
    # Bloom around a glare spot also differs between photos, so a 3 mm margin around any clipped area is not judged.
    any_clip = np.maximum.reduce([c for c in stack.clip]).astype(np.uint8)
    halo = cv2.dilate(any_clip, np.ones((int(3.0 * ppm) | 1,) * 2, np.uint8))
    region = (region & (halo == 0)).astype(np.uint8)
    if cv2.countNonZero(region) < 1000:
        return []
    region_ne = (region & (reg_sens == 0)).astype(np.uint8)
    # ---- dipoles (dent / indentation candidates), checked in every image's deviation map ----
    sg = max(1.0, 0.3 * ppm)
    for kk in range(stack.count):
        ds = cv2.GaussianBlur(stack.dev[kk], (0, 0), sg)
        sd = robust_sigma(ds[region > 0])
        pos, neg = (ds > 5 * sd) & (region_ne > 0), (ds < -5 * sd) & (region_ne > 0)
        both = cv2.morphologyEx((pos | neg).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((int(0.6 * ppm) | 1,) * 2, np.uint8))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(both, connectivity=8)
        for i in range(1, n):
            x, y, bw, bh, area = stats[i]
            if area < 0.5 * ppm ** 2:
                continue
            sub = labels[y:y + bh, x:x + bw] == i
            pa, na = int((pos[y:y + bh, x:x + bw] & sub).sum()), int((neg[y:y + bh, x:x + bw] & sub).sum())
            if min(pa, na) < 0.25 * (pa + na):
                continue
            ys, xs = np.nonzero(sub)
            pts = np.stack([xs + x, ys + y], axis=1).astype(np.float32)
            add("surface_relief_dipole", pts, [int(x), int(y), int(bw), int(bh)],
                {"area_mm2": round(area / ppm ** 2, 2), "positive_area_px": pa, "negative_area_px": na,
                 "peak_deviation": round(float(np.abs(ds[y:y + bh, x:x + bw][sub]).max()), 1),
                 "strength": float(np.abs(ds[y:y + bh, x:x + bw][sub]).max() / max(sd, 1e-3))},
                "moderate" if area / ppm ** 2 >= 2.0 else "minor",
                f"Paired bright/dark lobes ({area / ppm ** 2:.1f} mm²) that swap with light direction (dent or indentation candidate).",
                float(np.sqrt(area)))
    # A static artwork edge's dilated safety margin can split a real line
    # into fragments. Restore only pixels with strong opposite light responses
    # across three valid registered views, never clipped or outside the card.
    line_region = region_ne
    if stack.count >= 3 and stack.max_residual_px < 0.5:
        threshold = max(12.0, 8 * noise)
        opposite = ((stack.cover >= 3) & (np.minimum.reduce(stack.dev) < -threshold)
                    & (np.maximum.reduce(stack.dev) > threshold))
        line_region = region_ne | (region & opposite)
    zb, _, wid = ridge_z(stack.spec, line_region)
    ridges = line_candidates(zb, wid, ppm, lo=5.0, hi=12.0, min_len_mm=2.0)
    candidates = [part for ridge in ridges for part in _split_crossing(ridge, ppm, zb)]
    # Recover fragmented tracks only outside already localized ridges.
    # Reserve the measured width so adjacent votes do not become new sites.
    occupied = np.zeros_like(region)
    for part in candidates:
        xs, ys = part["pts"].astype(int).T
        occupied[ys, xs] = 1
    occupied = cv2.dilate(occupied, np.ones((5, 5), np.uint8))
    for track in directional_relief_tracks(zb, wid, region, ppm):
        xs, ys = track["pts"].astype(int).T
        if occupied[ys, xs].mean() > .5:
            continue
        candidates.append(track)
        cv2.line(occupied, (int(xs[0]), int(ys[0])), (int(xs[-1]), int(ys[-1])),
                 1, max(3, int(np.ceil(2 * track["width_px"]))))
    for c in candidates:
        add("surface_relief_line", c["pts"], c["box"],
            {"length_mm": round(c["length_mm"], 2), "width_px": round(c["width_px"], 2), "z": round(c["z"], 1), "strength": c["z"]},
            "moderate" if c["length_mm"] >= 5.0 else "minor",
            f"Line {c['length_mm']:.1f} mm long that changes with lighting angle (scratch or crease candidate).", c["width_px"])
    if evaluated is not None and cv2.countNonZero(region_ne) >= 1000:
        evaluated.update(("surface_relief_line", "surface_relief_dipole"))
    # With three or more lights, the primary can be the median at every pixel.
    # Inspect each deviation and use the shared claimed mask to merge repeated patches.
    # With two images the deviations have identical magnitude and opposite signs.
    near = cv2.dilate(claimed, np.ones((int(3 * ppm) | 1,) * 2, np.uint8))
    for k in range(stack.count if stack.count > 2 else 1):
        valid = region & stack.valid[k]
        if cv2.countNonZero(valid) >= 1000:
            _gloss(stack.dev[k], valid, near, ppm, add, evaluated)
    findings += _banding(ctx, stack, side, region, noise, evaluated=evaluated)
    return findings


def _gloss(dev, region, near, ppm, add, evaluated):
    gl = smooth_envelope(dev, max(2.0, 2.0 * ppm))
    try:
        surf = _fit_poly2(gl, region)
        if evaluated is not None:
            evaluated.add("surface_gloss_variation")
    except np.linalg.LinAlgError:
        return
    gr = gl - surf
    sgl = robust_sigma(gr[region > 0])
    gm = ((np.abs(gr) > 6 * sgl) & (region > 0) & (near == 0)).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(gm, connectivity=8)
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area < 6.0 * ppm ** 2:
            continue
        # Reflected boundaries can turn regular bands into bright strips along
        # a full canvas edge. They are not localized evidence of a gloss patch.
        h, w = region.shape
        if ((bw > .8 * w and (y == 0 or y + bh == h)) or
                (bh > .8 * h and (x == 0 or x + bw == w))):
            continue
        ys, xs = np.nonzero(labels[y:y + bh, x:x + bw] == i)
        pts = np.stack([xs + x, ys + y], axis=1).astype(np.float32)
        if abs(float(gr[y:y + bh, x:x + bw][labels[y:y + bh, x:x + bw] == i].mean())) < 2.0:
            continue
        add("surface_gloss_variation", pts, [int(x), int(y), int(bw), int(bh)],
            {"area_mm2": round(area / ppm ** 2, 1), "mean_deviation": round(float(gr[y:y + bh, x:x + bw][labels[y:y + bh, x:x + bw] == i].mean()), 1),
             "strength": float(np.abs(gr[y:y + bh, x:x + bw]).max() / max(sgl, 1e-3))},
            "minor", f"Broad patch ({area / ppm ** 2:.0f} mm²) whose lighting response differs from the rest of the card.",
            float(np.sqrt(area)), ["Illumination falloff was removed with a quadratic fit; strong local lighting differences can still leak through."])


def _banding(ctx, stack, side, region, noise, *, evaluated=None):
    """Keep one dominant frequency per orientation with measured support from each exposure."""
    out = []
    ppm = ctx.ppm
    for axis, name in ((0, "vertical bands"), (1, "horizontal bands")):
        # Project every view onto the same span so frequency and phase are comparable.
        wts = region.sum(axis=axis)
        good = wts > 0.5 * wts.max()
        if good.sum() < 200:
            continue
        idx = np.flatnonzero(good)
        span = slice(idx[0], idx[-1] + 1)
        win = max(5, int(5.0 * ppm)) | 1
        trim = slice(win, -win) if idx[-1] - idx[0] + 1 > 3 * win else slice(None)
        n = len(wts[span][trim])
        if n < 200:
            continue
        freqs = np.fft.rfftfreq(n)
        period_mm = 1.0 / np.maximum(freqs, 1e-9) / ppm
        band = (period_mm >= 1.5) & (period_mm <= 25.0)
        if not band.any():
            continue
        spectra = {}
        for role, dev, valid in zip(stack.roles, stack.dev, stack.valid):
            use = region & valid
            weights = use.sum(axis=axis)
            if (weights[good] >= .7 * wts[good]).sum() < max(200, .7 * good.sum()):
                continue
            profile = (dev * use).sum(axis=axis) / np.maximum(weights, 1)
            p = profile[span]
            p = (p - np.convolve(p, np.ones(win) / win, mode="same"))[trim]
            spectrum = np.fft.rfft(p * np.hanning(n))
            amplitude = np.abs(spectrum) * (4.0 / n)
            ratio = amplitude / (np.median(amplitude[band]) + 1e-9)
            detected = band & (ratio >= 15) & (amplitude >= max(.8, 8 * noise / np.sqrt(weights.max())))
            spectra[role] = (spectrum, amplitude, ratio, detected)
        if len(spectra) < 2:
            continue
        if evaluated is not None:
            evaluated.add("surface_periodic_banding")
        peaks = [(amp[k], role, k) for role, (_, amp, _, hit) in spectra.items() for k in np.flatnonzero(hit)]
        if not peaks:
            continue
        amp, strongest, k = max(peaks)
        spectrum, _, ratios, _ = spectra[strongest]
        ratio = float(ratios[k])
        phase = np.conj(spectrum[k]) / abs(spectrum[k])
        per = []
        for role in stack.roles:
            valid = role in spectra
            signed = float((spectra[role][0][k] * phase).real * (4.0 / n)) if valid else 0.0
            per.append({"role": role, "valid": valid, "present": valid and bool(spectra[role][3][k]),
                        "signed": round(signed, 2)})
        out.append(_make(side, ctx, stack, "surface_periodic_banding", "artwork", [0, 0, ctx.w, ctx.h],
                         {"period_mm": round(float(period_mm[k]), 2), "amplitude_L": round(float(amp), 2),
                          "orientation": name, "spectral_peak_ratio": round(ratio, 1), "strength": ratio},
                         "minor", "physical_probable_relief",
                         [f"Regular {name} with {period_mm[k]:.1f} mm spacing appear in the lighting difference."],
                         "surface.periodic_banding",
                         f"Regular {name} every {period_mm[k]:.1f} mm in the lighting response (possible roller marks).", per, 4.0))
    return out


def glare_findings(ctx: Ctx, stack: LightingStack, rects: list, side: str) -> list:
    out = []
    for k, img in enumerate(rects):
        g = glare_report(img, ctx.mask, None, ctx.ppm)
        for reg in g["regions"][:6]:
            per = [{"role": r, "valid": True, "present": i == k, "signed": 0.0} for i, r in enumerate(stack.roles)]
            f = new_finding(side, "glare_region", f"glare:{stack.roles[k]}", reg["box"],
                            {"area_mm2": round(reg["area_mm2"], 1), "image": stack.roles[k], "strength": reg["area_mm2"]},
                            "info", "artifact_glare", ["Saturated highlight; the area underneath cannot be inspected in this image."],
                            "surface.glare", f"Glare/clipped region of {reg['area_mm2']:.0f} mm² in {stack.roles[k]}.",
                            support={"images_total": stack.count, "per_image": per})
            out.append(f)
    return out
