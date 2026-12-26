"""Evidence comparison across registered lighting variants.

Idea: albedo features (ink, print lines, stains, artwork) look the same under every light after normalization.
Relief and gloss features (scratches, dents, creases, roller marks, gloss patches) change with light angle.
So the per-pixel *difference* between lights suppresses artwork and keeps relief/gloss, and glare is excluded
by per-image validity masks instead of being mistaken for damage.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .prep import clipped, flatfield, luminance, robust_sigma


@dataclass
class LightingStack:
    count: int = 1                                   # images used (primary + registered lights)
    roles: list = field(default_factory=list)
    lum: list = field(default_factory=list)          # flat-fielded luminance per image (float32)
    valid: list = field(default_factory=list)        # uint8 validity per image (card interior, not glare, registered)
    clip: list = field(default_factory=list)         # dilated clipped (glare) masks per image
    reg: list = field(default_factory=list)          # registration info per image
    dev: list = field(default_factory=list)          # signed deviation from per-pixel median of valid images
    spec: np.ndarray | None = None                   # max - min across valid images (>=2 valid), else 0
    cover: np.ndarray | None = None                  # number of valid images per pixel
    noise_sigma: float = 1.0
    diversity_ok: bool = False
    illumination: dict = field(default_factory=dict)
    diversity_ratio: float = 0.0
    max_residual_px: float = 0.0


def illumination_change(primary, moving, valid):
    """Robust relative light gradient in card coordinates, not a 3D source angle.

    Compare registered, unclipped tile means. Remove a global gain and offset
    before fitting the plane so changing camera exposure alone is not a witness.
    """
    h, w = valid.shape
    stride = max(1, min(w, h) // 160)
    a = primary[::stride, ::stride]
    b = moving[::stride, ::stride]
    mask = valid[::stride, ::stride].astype(bool)
    usable = mask & (a > 15) & (b > 15) & (a < 246) & (b < 246)
    result = dict(overlap=round(float(mask.mean()), 4), directional=False,
                  gradient=None, uncertainty=None, direction=None)
    if result["overlap"] < .65:
        return result
    # Global exposure transforms can leave residual texture after flatfield
    # normalization. Veto only a near-exact affine copy, never require a
    # broad ramp for localized physical relief on a static background.
    if usable.sum() > 100:
        source, target = a[usable].astype(float), b[usable].astype(float)
        if source.std() > 4:
            gain = np.mean((source-source.mean())*(target-target.mean())) / source.var()
            error = target-target.mean()-gain*(source-source.mean())
            if gain > 0 and np.max(np.abs(error)) <= 1.5:
                result.update(exposure_only=True)
                return result

    def cells(values):
        return cv2.resize(values.astype(np.float32), (8, 8), interpolation=cv2.INTER_AREA)
    coverage = cells(usable)
    ok = coverage >= .55
    if ok.sum() < 32:
        return result
    first, second = (cells(x*usable)[ok] / coverage[ok] for x in (a, b))
    y, x = np.indices((8, 8), dtype=float)
    # Nuisance term absorbs brightness changes correlated with the artwork.
    columns = [np.ones_like(first), (x[ok]-3.5)/8, (y[ok]-3.5)/8]
    if first.std() > 4:
        columns.append((first-first.mean()) / first.std())
    design = np.column_stack(columns)
    delta = second-first
    keep = np.ones(len(delta), dtype=bool)
    for _ in range(2):
        if keep.sum() < 28:
            return result
        fit, _, rank, singular = np.linalg.lstsq(design[keep], delta[keep], rcond=None)
        if rank < len(columns) or singular[-1] < .05*singular[0]:
            return result
        residual = delta-design@fit
        spread = float(1.4826*np.median(np.abs(residual-np.median(residual))))
        keep = np.abs(residual) < max(2., 3.*spread)
    dx, dy = map(float, fit[1:3])
    strength = float(np.hypot(dx, dy))
    distinct = strength > max(3., 3.*spread) and keep.sum() >= 28
    result.update(gradient=[round(dx, 3), round(dy, 3)], uncertainty=round(spread, 3),
                  directional=bool(distinct))
    if distinct:
        result["direction"] = ("right" if dx > 0 else "left") if abs(dx) >= abs(dy) else ("bottom" if dy > 0 else "top")
    return result


def build_stack(primary: np.ndarray, mask: np.ndarray, lights: list[dict], ppm: float) -> LightingStack:
    """lights: dicts from register_ecc with keys ok, aligned, valid, residual_shift_px, plus 'role'."""
    h, w = mask.shape
    stack = LightingStack()
    inner = cv2.erode((mask > 0).astype(np.uint8), np.ones((5, 5), np.uint8))
    sigma = 0.12 * w
    dil = max(3, int(round(0.7 * ppm)))
    imgs = [("primary", primary, np.full((h, w), 255, np.uint8), {"ok": True, "residual_shift_px": 0.0, "cc": 1.0})]
    for l in lights:
        if l.get("ok"):
            imgs.append((l["role"], l["aligned"], l["valid"], l))
        else:
            stack.reg.append({"role": l.get("role"), "ok": False, "reason": l.get("reason", "")})
    for role, img, valid_reg, info in imgs:
        lum = luminance(img)
        ff, _ = flatfield(lum, mask, sigma)
        clip = clipped(img, 250, dil)
        valid = (inner > 0) & (clip == 0) & (valid_reg > 0)
        if role == "primary":
            base_lum = lum
        else:
            try:
                stack.illumination[role] = illumination_change(base_lum, lum, valid & (stack.valid[0] > 0))
            except (cv2.error, np.linalg.LinAlgError, ValueError):
                stack.illumination[role] = dict(directional=False, reason="comparison_unavailable")
        stack.roles.append(role)
        stack.lum.append(ff)
        stack.clip.append(clip)
        stack.valid.append(valid.astype(np.uint8))
        stack.reg.append({"role": role, "ok": True, "cc": round(float(info.get("cc", 1.0)), 3),
                          "residual_shift_px": round(float(info.get("residual_shift_px", 0.0)), 2)})
    stack.count = len(stack.lum)
    stack.max_residual_px = max([r.get("residual_shift_px", 0.0) for r in stack.reg if r.get("ok")] or [0.0])
    stack.cover = np.add.reduce(stack.valid, dtype=np.uint8)
    if stack.count >= 2:
        # At most five exposures. Sort valid samples first, then index the
        # two middle order statistics. Avoid a full masked nanmedian stack.
        ordered = np.stack(stack.lum)
        for k, valid in enumerate(stack.valid):
            ordered[k][valid == 0] = np.inf
        ordered.sort(axis=0)
        enough = stack.cover >= 2
        last = np.maximum(stack.cover, 1) - 1
        def pick(index):
            return np.take_along_axis(ordered, index[None], axis=0)[0]
        ordered[:, ~enough] = 0
        med = (pick(last // 2) + pick(stack.cover // 2)) * .5
        stack.spec = pick(last) - ordered[0]
        for lum, valid in zip(stack.lum, stack.valid):
            stack.dev.append(np.where((valid > 0) & enough, lum - med, 0))
        hf = stack.spec - cv2.GaussianBlur(stack.spec, (0, 0), 1.5)
        region = enough & (inner > 0)
        stack.noise_sigma = robust_sigma(hf[region]) if region.any() else 1.0
        p90 = float(np.percentile(stack.spec[region], 90)) if region.any() else 0.0
        stack.diversity_ratio = p90 / max(stack.noise_sigma, 1e-3)
        stack.diversity_ok = bool(stack.diversity_ratio >= 3.5 and
                                  any(not m.get("exposure_only") for m in stack.illumination.values()))
    return stack
