"""Advisory exterior screen against a detected outline, never a grading input.

A surrounding frame could also be a mat. A gap could be camouflage or a
finger. We cannot identify the material, or detect invisible clear film.
All distances are sampling coordinates, not physical dimensions.
"""
import cv2
import numpy as np

VERSION = "exterior-1"
EDGES = ("top", "right", "bottom", "left")


def _unavailable(reason):
    return dict(version=VERSION, status="unavailable", reasons=[reason], guidance="")


def _samples(image, quad):
    # Sample short strips in decoded photo space. Missing pixels cannot vote,
    # especially at a tightly cropped boundary. Avoid the rounded corners.
    canonical = np.float32([[0,0], [320,0], [320,448], [0,448]])
    transform = cv2.getPerspectiveTransform(canonical, quad)
    along, out = np.meshgrid(np.linspace(.1,.9,128), np.arange(-36,49))
    xy = []
    for i, start in enumerate(canonical):
        tangent = canonical[(i+1)%4] - start
        normal = np.array([tangent[1], -tangent[0]]) / np.linalg.norm(tangent)
        xy.append(start + along[...,None]*tangent + out[...,None]*normal)
    points = cv2.perspectiveTransform(np.float32(np.vstack(xy)), transform)
    x, y = points[...,0], points[...,1]
    valid = (x>=1) & (x<image.shape[1]-1) & (y>=1) & (y<image.shape[0]-1)
    pixels = cv2.remap(image, points, None, cv2.INTER_LINEAR).astype(np.float32)
    yield from zip(np.split(pixels,4), np.split(valid,4))


def _inspect(image, quad):
    quad = np.asarray(quad, dtype=np.float32)
    if (quad.shape != (4,2) or not np.isfinite(quad).all() or not cv2.isContourConvex(quad)
            or min(np.linalg.norm(quad-np.roll(quad,1,axis=0),axis=1)) < 240):
        return _unavailable("unsupported_outline")

    rims, weak, gaps, sampled = {}, [], [], []
    rings = []
    for edge, (profile, mask) in zip(EDGES, _samples(image, quad)):
        strip, valid = profile[32:], mask[32:]
        if not valid[:9].all():
            continue
        sampled.append(edge)
        # A heavy frame can itself become the detected outline. Look for a
        # narrow rail, a continuous strip of the OUTSIDE background color
        # on the inside, and a separate sustained interior transition.
        bg = strip[6:9].mean(0)
        delta = np.max(abs(profile[:37] - bg), axis=2)
        outer = delta[-4:].min(0) > 50
        gap = delta[-12:-6].max(0) < 12
        interior = (delta[:20] > 30).sum(0) >= 5
        if (outer & gap & interior).mean() >= .8:
            rings.append(edge)
        # Compare at two samples on either side in all channels so equally
        # luminous colors with strong chromatic separation are not mistaken.
        contrast = np.max(abs(strip[6:8].mean(0)-strip[1:3].mean(0)),axis=1)
        missing = contrast < 12
        if missing.mean() >= .8:
            weak.append(edge)
        elif (contrast > 35).mean() > .5 and np.convolve(missing.astype(int), np.ones(22), "valid").max() >= 20:
            gaps.append(edge)

        # Test for a narrow highlight with two darker flanks, separated
        # from the card by an exterior gap. Broad shadows fail this test.
        gray = strip.mean(axis=2)
        bright = gray[13:-4] - np.maximum(gray[9:-8], gray[17:])
        support = ((bright >= 32) & valid[9:-8] & valid[17:]).mean(axis=1)
        if support.max() >= .65:
            rims[edge] = int(support.argmax())+9
    if len(sampled)<3:
        return _unavailable("insufficient_margin")
    reasons = []
    if len(rings)>=3:
        reasons.append("ambiguous_outer_frame")
    if len(weak)>=2:
        reasons.append("low_contrast")
    if gaps:
        reasons.append("interrupted_outline")
    if len(rims)>=3 and any(a in rims and b in rims and abs(rims[a]-rims[b])<=6
                            for a,b in (("top","bottom"),("left","right"))):
        reasons.append("outer_frame")
    guidance = ""
    if "ambiguous_outer_frame" in reasons:
        guidance = ("The outline may include a holder. Card boundaries and centering may be unreliable. "
                    "Keep the card protected and use a contrasting matte background.")
    elif "low_contrast" in reasons:
        guidance = "The outline blends into the background. Use a plain, contrasting matte surface."
    elif gaps:
        guidance = f"Check the {gaps[0]} edge for an obstruction. Keep all four edges visible."
    elif "outer_frame" in reasons:
        guidance = ("A second outline may be a holder or background frame. Reflections can obscure wear. "
                    "Keep the card protected and move the light to reduce reflections.")
    return dict(version=VERSION, status="possible_interference" if reasons else "no_indicator",
                reasons=reasons, guidance=guidance, sampled_edges=sampled,
                ambiguous_edges=rings, weak_contrast_edges=weak, interrupted_edges=gaps, exterior_rim_edges=list(rims))


def screen_exterior(image, quad):
    try:
        return _inspect(image, quad)
    except (ValueError, TypeError, cv2.error, ArithmeticError):
        return _unavailable("exterior_sampling_failed")
