"""Align card views with ECC, multi-scale ORB or verified artwork correspondences."""
from __future__ import annotations

import cv2
import numpy as np

ECC_MIN_CC = 0.55
ECC_MAX_RESIDUAL_PX = 2.0
ORB_MIN_INLIERS = 30


def _grad(gray: np.ndarray) -> np.ndarray:
    g = cv2.GaussianBlur(gray, (0, 0), 1.2)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    mag = cv2.magnitude(gx, gy)
    return cv2.normalize(mag, None, 0, 1, cv2.NORM_MINMAX)


def register_ecc(template: np.ndarray, moving: np.ndarray, mask: np.ndarray, moving_mask=None) -> dict:
    """Align already rectified photos, retaining the transform from ORIGINAL moving canvas coordinates."""
    h, w = template.shape[:2]
    if moving.shape != template.shape or min(h, w) < 32:
        return {"ok": False, "reason": "Incompatible rectified canvases."}
    s = min(1., 900. / w)
    size = (round(w * s), round(h * s))

    def gradient(image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return _grad(cv2.resize(gray, size, interpolation=cv2.INTER_AREA).astype(np.float32))

    gt, gm = gradient(template), gradient(moving)
    # The outline fixes the long axis but leaves a 180 degree ambiguity.
    # Compare interior artwork, so matching borders alone cannot verify a card.
    x, y = size[0] // 8, size[1] // 8
    def agreement(g):
        return float(cv2.matchTemplate(gt[y:-y, x:-x], g[y:-y, x:-x], cv2.TM_CCORR_NORMED)[0, 0])

    flip = agreement(cv2.flip(gm, -1)) > agreement(gm) + .05
    if flip:
        gm = cv2.flip(gm, -1)
    msk = cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST)
    msk = cv2.erode((msk > 0).astype(np.uint8), np.ones((9, 9), np.uint8))
    warp = np.eye(2, 3, dtype=np.float32)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-6)
    try:
        cc, warp = cv2.findTransformECC(gt, gm, warp, cv2.MOTION_AFFINE, crit, msk, 5)
    except cv2.error:
        return {"ok": False, "reason": "Angled photo did not converge to a consistent alignment."}
    if not np.isfinite(cc) or not np.isfinite(warp).all() or cc < ECC_MIN_CC:
        return {"ok": False, "reason": "Insufficient alignment correlation."}
    # Outline rectification should have removed essentially all scale and rotation.
    if np.linalg.norm(warp[:, :2] - np.eye(2)) > .15 or np.linalg.norm(warp[:, 2]) > .1 * min(size):
        return {"ok": False, "reason": "Excessive distortion after card rectification."}
    scale = np.diag([size[0] / w, size[1] / h, 1.])
    warp3 = np.linalg.inv(scale) @ np.vstack([warp, [0, 0, 1]]) @ scale
    if flip:
        warp3 = np.array([[-1, 0, w-1], [0, -1, h-1], [0, 0, 1]]) @ warp3
    aligned = cv2.warpAffine(moving, warp3[:2], (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                             borderMode=cv2.BORDER_REPLICATE)
    valid = cv2.warpAffine(moving_mask if moving_mask is not None else np.full((h, w), 255, np.uint8),
                           warp3[:2], (w, h), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
    ga = gradient(aligned)
    (dx, dy), _ = cv2.phaseCorrelate(gt.astype(np.float64), ga.astype(np.float64))
    residual = float(np.hypot(dx, dy) / s)
    # Mean-subtracted gradient correlation distinguishes different artwork with
    # the same border. A featureless interior cannot establish a positive match.
    interior = float(cv2.matchTemplate(gt[y:-y, x:-x], ga[y:-y, x:-x], cv2.TM_CCOEFF_NORMED)[0, 0])
    if not np.isfinite(residual) or residual > ECC_MAX_RESIDUAL_PX:
        return {"ok": False, "reason": "Residual alignment error exceeds two pixels.",
                "residual_shift_px": residual if np.isfinite(residual) else None}
    if not np.isfinite(interior) or interior < .20 or gt[y:-y, x:-x].std() < 1e-5:
        return {"ok": False, "reason": "Interior artwork could not be matched to the primary."}
    return {"ok": True, "cc": float(cc), "residual_shift_px": residual, "rotation_deg": 180 if flip else 0,
            "interior_correlation": interior, "warp3": warp3, "aligned": aligned, "valid": valid,
            "to_template": np.linalg.inv(warp3)}


def orb_features(image):
    """Reusable only within a side of this request. Never cache user images globally."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    enhanced = cv2.createCLAHE(2.0, (8, 8)).apply(gray)
    return cv2.ORB_create(nfeatures=5000, fastThreshold=10).detectAndCompute(enhanced, None)


def macro_geometry(transform, source_shape, canvas_shape):
    """Validate the entire projection, including portions outside the matched features."""
    mh, mw = source_shape[:2]
    h, w = canvas_shape[:2]
    corners = np.float32([[0, 0], [mw, 0], [mw, mh], [0, mh]])
    H = np.asarray(transform, dtype=np.float64)
    if H.shape != (3, 3) or not np.isfinite(H).all():
        return None
    depth = corners @ H[2, :2] + H[2, 2]
    if depth.min() <= 1e-8 or depth.max() > 2 * depth.min():
        return None
    pts = cv2.perspectiveTransform(corners[None], H)[0]
    if not np.isfinite(pts).all() or not cv2.isContourConvex(pts):
        return None
    area = cv2.contourArea(pts, oriented=True)
    if not 64 <= area <= 1.5 * w * h:
        return None
    # Reject reflections, near-collinear projections and extreme anisotropy.
    lengths = np.linalg.norm(pts - np.roll(pts, 1, axis=0), axis=1) / [mh, mw, mh, mw]
    if lengths.min() * 2 < lengths.max() or area < .5 * lengths[0] * lengths[1] * mh * mw:
        return None
    canvas = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    overlap, _ = cv2.intersectConvexConvex(pts, canvas)
    if overlap < .15 * area:
        return None
    footprint = [*pts.min(axis=0).tolist(), *pts.max(axis=0).tolist()]
    return {"footprint": footprint, "polygon": pts.tolist(), "scale": float(np.sqrt(mw * mh / area)),
            "overlap": round(overlap / area, 4)}


def register_orb(template: np.ndarray, moving: np.ndarray, scales=(1., .5, .33, .25), *, features=None, diagnostics=None) -> dict:
    """Homography from native close-up pixels to the primary canvas."""
    kt, dt = features if features is not None else orb_features(template)
    best = {"ok": False, "inliers": 0, "reason": "No consistent feature matches. Include textured artwork."}
    def report(**details):
        if diagnostics is not None:
            diagnostics.append(dict(stage='orb_pyramid', **details))
    if dt is None or len(kt) < ORB_MIN_INLIERS:
        report(reason='insufficient_reference_features', reference_features=len(kt))
        return best
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    for s in scales:
        info=dict(scale=s, reference_features=len(kt))
        if min(moving.shape[:2]) * s < 32:
            report(**info, reason='image_too_small')
            continue
        m = cv2.resize(moving, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s != 1. else moving
        km, dm = orb_features(m)
        info['moving_features']=len(km)
        if dm is None or len(km) < ORB_MIN_INLIERS:
            report(**info, reason='insufficient_moving_features')
            continue
        matches = sorted(bf.match(dm, dt), key=lambda x: x.distance)[:400]
        info['matches']=len(matches)
        if len(matches) < ORB_MIN_INLIERS:
            report(**info, reason='insufficient_matches')
            continue
        src = np.float32([km[x.queryIdx].pt for x in matches]).reshape(-1, 1, 2)
        dst = np.float32([kt[x.trainIdx].pt for x in matches]).reshape(-1, 1, 2)
        hom, inl = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
        if hom is None or inl is None or not np.isfinite(hom).all():
            report(**info, reason='invalid_homography')
            continue
        n = int(inl.sum())
        ratio = n / len(matches)
        info.update(inliers=n,inlier_ratio=ratio)
        if n < ORB_MIN_INLIERS or ratio < .12 or n <= best["inliers"]:
            report(**info, reason='insufficient_or_noncompetitive_consensus')
            continue
        selected = inl.ravel().astype(bool)
        info.update(source_hull_area=float(cv2.contourArea(cv2.convexHull(src[selected]))), target_hull_area=float(cv2.contourArea(cv2.convexHull(dst[selected]))))
        if (cv2.contourArea(cv2.convexHull(src[selected])) < max(64, m.shape[0] * m.shape[1] * .01)
                or cv2.contourArea(cv2.convexHull(dst[selected])) < 64):
            report(**info, reason='insufficient_spatial_coverage')
            continue
        sx, sy = m.shape[1] / moving.shape[1], m.shape[0] / moving.shape[0]
        H = hom @ np.diag([sx, sy, 1.])
        geometry = macro_geometry(H, moving.shape, template.shape)
        if geometry is None:
            report(**info, reason='invalid_geometry')
            continue
        errors = cv2.perspectiveTransform(src[selected], hom) - dst[selected]
        residual = float(np.median(np.linalg.norm(errors, axis=2)))
        info.update(geometry=geometry, reprojection_errors_px=np.linalg.norm(errors,axis=2).ravel().tolist(), residual_px=residual)
        if not np.isfinite(residual) or residual > 3.:
            report(**info, reason='excessive_reprojection_error')
            continue
        report(**info, reason='accepted_proposal')
        best = {"ok": True, "inliers": n, "inlier_ratio": round(ratio, 4), "scale_tried": s,
                "residual_shift_px": round(residual, 3), "to_template": H, **geometry}
        # A broad, strong consensus needs no additional pyramid searches.
        if n >= 100 and ratio >= .5 and residual <= 1.5:
            break
    return best


def artwork_features(image, limit=1900, *, enhance=True):
    """Scale-invariant detail on a bounded image, with points in original pixels."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    scale = min(1., limit / max(gray.shape))
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    enhanced = cv2.createCLAHE(2., (8, 8)).apply(gray) if enhance else gray
    keys, desc = cv2.SIFT_create(nfeatures=5500, contrastThreshold=.02).detectAndCompute(enhanced, None)
    return np.float32([key.pt for key in keys]).reshape(-1, 2) / scale, desc


def register_artwork(template, moving, features, *, angled=False, diagnostics=None):
    """Retry ambiguous ORB/ECC captures using distinctive artwork.

    A feature consensus is only a proposal. Check spatial spread, handedness,
    projected shape and independent pixel agreement on the common support.
    """
    from .optical import compare_registered

    info = dict(stage='sift_proposal', angled=angled)
    def report(reason):
        if diagnostics is not None:
            diagnostics.append(dict(info, reason=reason))
        return None
    ref, descriptors = features
    info['reference_features']=len(ref)
    if descriptors is None or len(ref) < 12 or min(moving.shape[:2]) < 80:
        return report('insufficient_reference_features')
    points, query = artwork_features(moving, 1500 if angled else 900)
    info['moving_features']=len(points)
    if query is None or len(points) < 12:
        return report('insufficient_moving_features')
    pairs = cv2.BFMatcher().knnMatch(query, descriptors, k=2)
    good = [first for first, second in pairs if first.distance < .75 * second.distance]
    # Each feature on the reference can vote only once.
    best = {}
    for match in good:
        if match.trainIdx not in best or match.distance < best[match.trainIdx].distance:
            best[match.trainIdx] = match
    matches = sorted(best.values(), key=lambda match: match.distance)
    info['matches']=len(matches)
    minimum = 60 if angled else 12
    if len(matches) < minimum:
        return report('insufficient_matches')
    src = np.float32([points[x.queryIdx] for x in matches])
    dst = np.float32([ref[x.trainIdx] for x in matches])
    # Reserve deterministic spatially distributed matches before fitting.
    order=np.lexsort((dst[:,0],dst[:,1]))
    held=order[::4]
    train=np.setdiff1d(np.arange(len(src)),held)
    info.update(training_matches=len(train),heldout_matches=len(held))
    if len(train)<minimum or len(held)<6:
        return report('insufficient_holdout')
    hold_src,hold_dst=src[held],dst[held]
    src,dst=src[train],dst[train]
    H, selected = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 3. if angled else 4.)
    if H is None or selected is None or not np.isfinite(H).all():
        return report('invalid_homography')
    keep = selected.ravel().astype(bool)
    n = int(keep.sum())
    info['inliers']=n
    if n < minimum or n < .20 * len(matches):
        return report('insufficient_consensus')
    h, w = template.shape[:2]
    mh, mw = moving.shape[:2]
    info.update(source_hull_area=float(cv2.contourArea(cv2.convexHull(src[keep]))),target_hull_area=float(cv2.contourArea(cv2.convexHull(dst[keep]))))
    if cv2.contourArea(cv2.convexHull(src[keep])) < (.20 if angled else .04) * mh * mw:
        return report('insufficient_source_coverage')
    if cv2.contourArea(cv2.convexHull(dst[keep])) < (.25 * w * h if angled else 256):
        return report('insufficient_target_coverage')
    errors = cv2.perspectiveTransform(src[keep][None], H)[0] - dst[keep]
    residual = float(np.median(np.linalg.norm(errors, axis=1)))
    info.update(residual_px=residual,reprojection_errors_px=np.linalg.norm(errors,axis=1).tolist())
    if not np.isfinite(residual) or residual > ECC_MAX_RESIDUAL_PX:
        return report('excessive_reprojection_error')
    if angled:
        # Only the inverse projection of the card must be physically valid.
        # The camera frame may include extra background or clip a corner.
        geometry = macro_geometry(np.linalg.inv(H), template.shape, moving.shape)
        if geometry is None or geometry['overlap'] < .92:
            return report('invalid_full_geometry')
    else:
        geometry = macro_geometry(H, moving.shape, template.shape)
        if geometry is None:
            return report('invalid_macro_geometry')
    aligned = cv2.warpPerspective(moving, H, (w, h), borderMode=cv2.BORDER_REPLICATE)
    valid = cv2.warpPerspective(np.full((mh, mw), 255, np.uint8), H, (w, h), flags=cv2.INTER_NEAREST)
    scores = compare_registered(template, aligned, valid > 0)
    info.update(geometry=geometry,pixel_scores=scores)
    correlation = scores.get('registered_gradient_agreement', 0.)
    if not (correlation >= .55 and scores.get('registered_ssim', 0.) >= .55):
        return report('pixel_agreement_failed')
    validation=heldout_registration_validation(H,hold_src,hold_dst,template.shape)
    info["heldout_validation"]=validation
    if not validation["verified"]:
        return report('heldout_validation_failed')
    result = dict(ok=True, method='sift', landmark_validation=validation, inliers=n, inlier_ratio=round(n / len(matches), 4),
                  residual_shift_px=round(residual, 3), to_template=H)
    if not angled:
        report('accepted_proposal')
        return {**result, **geometry}

    # Independent confirmation in the interior prevents matching a shared frame.
    def gradient(image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return _grad(cv2.resize(gray, (900, 1260), interpolation=cv2.INTER_AREA).astype(np.float32))

    a, b = gradient(template), gradient(aligned)
    interior = float(cv2.matchTemplate(a[140:-140, 110:-110], b[140:-140, 110:-110],
                                       cv2.TM_CCOEFF_NORMED)[0, 0])
    shift = float(np.hypot(*cv2.phaseCorrelate(a, b)[0]) * w / 900)
    if not np.isfinite([shift, interior]).all() or shift > ECC_MAX_RESIDUAL_PX or interior < ECC_MIN_CC:
        return report('interior_alignment_failed')
    report('accepted_proposal')
    return {**result, 'cc': correlation, 'interior_correlation': interior, 'valid': valid,
            'aligned': aligned, 'residual_shift_px': max(residual, shift),
            'coverage': float((valid > 0).mean())}


def independent_landmark_validation(template, moving, transform, *, partial=False, macro_recovery=False, reference_features=None, sift_matches=None):
    """Validate the fixed proposal; use unenhanced SIFT as a second witness with unchanged coverage rules."""
    result = _validate_landmarks(template, moving, transform, partial=partial, reference_features=reference_features, sift_matches=sift_matches)
    if result["verified"] or result.get("reason") == "invalid_transform" or (partial and not macro_recovery):
        return result
    alternative = _validate_landmarks(template, moving, transform, partial=partial, enhance=False, reference_features=reference_features, sift_matches=sift_matches)
    if alternative["verified"]:
        return dict(alternative, witness="unenhanced_sift", primary_validation=result)
    if not partial and all(v.get("reason") != "invalid_transform" for v in (result, alternative)):
        independent = _validate_landmarks(template, moving, transform, detector=_akaze_landmarks)
        if independent["verified"]:
            return dict(independent, witness="akaze", primary_validation=result, alternative_validation=alternative)
        patch = bidirectional_patch_validation(template, moving, transform)
        if patch["verified"]:
            return dict(patch, witness="bidirectional_patch", primary_validation=result, alternative_validation=alternative, akaze_validation=independent)
        return dict(result, alternative_validation=alternative, akaze_validation=independent, patch_validation=patch)
    return dict(result, alternative_validation=alternative)


def bidirectional_patch_validation(template, moving, transform):
    """Fixed-transform witness using independently localized textured patches.
    Search radius exceeds the acceptance error; never trim measured residuals.
    """
    H = np.asarray(transform, float)
    h, w = template.shape[:2]
    a = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    b = cv2.warpPerspective(cv2.cvtColor(moving, cv2.COLOR_BGR2GRAY), H, (w,h))
    valid = cv2.warpPerspective(np.ones(moving.shape[:2], np.uint8), H, (w,h), flags=cv2.INTER_NEAREST)
    radius, search = 12, 10
    margin = radius + 2*search + 2
    points = []
    candidates = []
    diagnostic = None
    def locate(source, target, x, y):
        patch = source[y-radius:y+radius+1,x-radius:x+radius+1]
        region = target[y-radius-search:y+radius+search+1,x-radius-search:x+radius+search+1]
        diagnostic.update(texture_std=float(patch.std()), region_shape=list(region.shape))
        if patch.std() < 8 or region.shape != (2*(radius+search)+1,)*2:
            diagnostic['reason'] = 'low_texture' if patch.std() < 8 else 'invalid_region'
            return None
        scores = cv2.matchTemplate(region, patch, cv2.TM_CCOEFF_NORMED)
        _, peak, _, (u,v) = cv2.minMaxLoc(scores)
        diagnostic.update(peak=float(peak) if np.isfinite(peak) else None, peak_position=[u,v])
        if not np.isfinite(peak) or peak < .90 or not (0<u<2*search and 0<v<2*search):
            diagnostic['reason'] = 'low_correlation' if not np.isfinite(peak) or peak < .90 else 'boundary_peak'
            return None
        other = scores.copy()
        other[max(0,v-2):v+3,max(0,u-2):u+3] = -1
        diagnostic['peak_separation'] = float(peak-float(other.max()))
        if peak-float(other.max()) < .035:
            diagnostic['reason'] = 'ambiguous_peak'
            return None
        def offset(l,c,r):
            d=l-2*c+r
            return float(np.clip(.5*(l-r)/d,-.5,.5)) if d < -1e-6 else 0.
        return np.array([x+u-search+offset(scores[v,u-1],scores[v,u],scores[v,u+1]),
                         y+v-search+offset(scores[v-1,u],scores[v,u],scores[v+1,u])])
    # Choose one reference-textured anchor per disjoint spatial cell.
    # Selection never uses moving-image correlation or transform residuals.
    # Rank by the weaker eigenvalue of the local gradient structure tensor:
    # strong one-dimensional edges alone cannot dominate anchor selection.
    gray = a.astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    xx = cv2.boxFilter(gx*gx, -1, (25,25))
    yy = cv2.boxFilter(gy*gy, -1, (25,25))
    xy = cv2.boxFilter(gx*gy, -1, (25,25))
    texture = np.maximum(0., .5*(xx+yy-np.sqrt((xx-yy)**2+4*xy**2)))
    ys = np.linspace(margin,h-margin,10).astype(int)
    xs = np.linspace(margin,w-margin,10).astype(int)
    for y0,y1 in zip(ys[:-1],ys[1:]):
        for x0,x1 in zip(xs[:-1],xs[1:]):
            if y1<=y0 or x1<=x0:
                continue
            cell = texture[y0:y1,x0:x1]
            _, _, _, (dx,dy) = cv2.minMaxLoc(cell)
            x,y = int(x0+dx),int(y0+dy)
            candidate = dict(point=[int(x),int(y)], forward={}, reverse={})
            candidates.append(candidate)
            if x<margin or y<margin or not valid[y-margin:y+margin+1,x-margin:x+margin+1].all():
                candidate['reason'] = 'invalid_support'
                continue
            diagnostic = candidate['forward']
            q=locate(a,b,x,y)
            if q is None:
                candidate['reason'] = 'forward_rejected'
                continue
            qx,qy=np.rint(q).astype(int)
            diagnostic = candidate['reverse']
            p=locate(b,a,qx,qy)
            if p is None:
                candidate['reason'] = 'reverse_rejected'
                continue
            cycle=np.linalg.norm(p-np.array([x,y])+(q-[qx,qy]))
            candidate['cycle_error_px'] = float(cycle)
            if cycle>1.:
                candidate['reason'] = 'cycle_error'
                continue
            candidate['reason'] = 'accepted'
            points.append(dict(point=[int(x),int(y)],error_px=float(np.linalg.norm(q-[x,y])),cycle_error_px=float(cycle)))
    n=len(points)
    coverage=float(cv2.contourArea(cv2.convexHull(np.float32([p["point"] for p in points])))/(w*h)) if n>=3 else 0.
    p95=float(np.percentile([p["error_px"] for p in points],95)) if n else None
    ok=n>=12 and coverage>=.2 and p95<=2.
    return dict(verified=bool(ok),method="bidirectional_patch",mutual_matches=n,coverage=coverage,
                spatial_coverage_passed=coverage>=.2,p95_error_px=p95,landmarks=points,candidate_diagnostics=candidates,
                reason=None if ok else "insufficient_mutual_matches" if n<12 else "insufficient_spatial_coverage" if coverage<.2 else "excessive_landmark_error")


def _akaze_landmarks(image):
    """Independent nonlinear scale-space landmarks, float descriptors for L2 matching."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    factory = getattr(cv2, "AKAZE_create", None)
    descriptor = getattr(cv2, "AKAZE_DESCRIPTOR_KAZE", None)
    if factory is None or descriptor is None:
        return np.empty((0, 2), dtype=np.float32), None
    keys, desc = factory(descriptor_type=descriptor).detectAndCompute(gray, None)
    return np.float32([key.pt for key in keys]).reshape(-1, 2), desc


def _validate_landmarks(template, moving, transform, *, partial=False, enhance=True, detector=None, reference_features=None, sift_matches=None):
    """Check a fixed proposed transform against separately matched SIFT landmarks.
    Diagnostic empirical errors, not calibrated confidence intervals.
    """
    H=np.asarray(transform,dtype=float)
    if H.shape!=(3,3) or not np.isfinite(H).all() or np.linalg.matrix_rank(H)!=3:
        return dict(verified=False,reason="invalid_transform",landmarks=[])
    features = detector if detector is not None else (artwork_features if enhance else lambda image: artwork_features(image, enhance=False))
    if sift_matches is not None and detector is None:
        ref, src, pairs = sift_matches(enhance)
    else:
        cached = reference_features("witness_sift" if enhance else "witness_raw") if reference_features and detector is None else None
        ref, rd = features(template) if cached is None else cached
        src, sd = features(moving)
        pairs = _mutual_descriptor_pairs(sd, rd)
    if pairs is None:
        return dict(verified=False, reason="insufficient_landmarks", landmarks=[])
    # Physical identity is independent of the proposed transform. SIFT may
    # emit multiple orientations at exactly the same location.
    groups = {}
    source_targets, target_sources = {}, {}
    for i,j in pairs:
        u,v = tuple(map(float,src[i])),tuple(map(float,ref[j]))
        groups.setdefault((u,v),[]).append((i,j))
        source_targets.setdefault(u,set()).add(v)
        target_sources.setdefault(v,set()).add(u)
    raw_a=np.float32([src[i] for i,j in pairs]).reshape(-1,2)
    raw_b=np.float32([ref[j] for i,j in pairs]).reshape(-1,2)
    raw_errors=np.linalg.norm(cv2.perspectiveTransform(raw_a[None],H)[0]-raw_b,axis=1) if pairs else np.empty(0)
    raw_p95=float(np.percentile(raw_errors,95)) if pairs and np.isfinite(raw_errors).all() else None
    raw_landmarks=[dict(source_point=u.tolist(),point=v.tolist(),error_px=float(e) if np.isfinite(e) else None)
                   for u,v,e in zip(raw_a,raw_b,raw_errors)]
    ambiguous=sum(len(source_targets[u])!=1 or len(target_sources[v])!=1 for u,v in groups)
    evidence=dict(raw_mutual_matches=len(pairs),raw_landmarks=raw_landmarks,
                  raw_p95_error_px=raw_p95,ambiguous_coordinate_pairs=ambiguous,
                  duplicate_coordinate_matches=len(pairs)-len(groups))
    pairs=[indices[0] for (u,v),indices in groups.items()
           if len(source_targets[u])==1 and len(target_sources[v])==1]
    if ambiguous or len(pairs)<12:
        return dict(verified=False,reason="ambiguous_coordinate_correspondence" if ambiguous else "insufficient_mutual_matches",
                    landmarks=[],mutual_matches=len(pairs),reference_features=len(ref),moving_features=len(src),**evidence)
    a=np.float32([src[i] for i,j in pairs])
    b=np.float32([ref[j] for i,j in pairs])
    projected=cv2.perspectiveTransform(a[None],H)[0]
    errors=np.linalg.norm(projected-b,axis=1)
    h,w=template.shape[:2]
    coverage=float(cv2.contourArea(cv2.convexHull(b))/(w*h))
    p95=float(np.percentile(errors,95))
    area=float(cv2.contourArea(cv2.convexHull(b)))
    if partial:
        mh,mw=moving.shape[:2]
        footprint=cv2.perspectiveTransform(np.float32([[[0,0],[mw-1,0],[mw-1,mh-1],[0,mh-1]]]),H)[0]
        footprint_area=abs(cv2.contourArea(footprint)) if np.isfinite(footprint).all() else 0.
        spread_ok=footprint_area>0 and area>=max(256.,.20*footprint_area)
    else:
        spread_ok=coverage>=.2
    verified=bool(np.isfinite(errors).all() and spread_ok and p95<=2. and raw_p95 is not None and raw_p95<=2.)
    return dict(verified=verified,coverage=coverage,p95_error_px=p95,
                mutual_matches=len(pairs), spatial_coverage_passed=bool(spread_ok),
                reason=None if verified else ("nonfinite_error" if not np.isfinite(errors).all() else "insufficient_spatial_coverage" if not spread_ok else "excessive_landmark_error"),
                landmarks=[dict(point=p.tolist(),error_px=float(e)) for p,e in zip(b,errors)], **evidence)


def local_landmark_error(validation, box, radius_px=100.):
    """Return empirical local maximum only where nearby landmarks surround the site."""
    if not validation.get("verified"):
        return None
    x,y,w,h=box
    center=np.array([x+w/2,y+h/2])
    nearby=[p for p in validation["landmarks"]
            if np.linalg.norm(np.asarray(p["point"])-center)<=radius_px]
    if len(nearby)<4:
        return None
    hull=cv2.convexHull(np.float32([p["point"] for p in nearby]))
    if cv2.pointPolygonTest(hull,tuple(map(float,center)),False)<0:
        return None
    return max(p["error_px"] for p in nearby)


def heldout_registration_validation(H, source, target, canvas_shape):
    """Evaluate correspondences excluded from fitting; errors in canonical pixels."""
    source,target=np.asarray(source,np.float32),np.asarray(target,np.float32)
    if len(source)<6 or source.shape!=target.shape:
        return dict(verified=False,reason="insufficient_holdout",landmarks=[])
    projected=cv2.perspectiveTransform(source[None],np.asarray(H,float))[0]
    errors=np.linalg.norm(projected-target,axis=1)
    if not np.isfinite(errors).all():
        return dict(verified=False,reason="nonfinite_error",landmarks=[])
    area=float(cv2.contourArea(cv2.convexHull(target)))
    p95=float(np.percentile(errors,95))
    return dict(verified=bool(area>=256 and p95<=2.),method="heldout_correspondences",
                coverage=area/(canvas_shape[0]*canvas_shape[1]),p95_error_px=p95,
                landmarks=[dict(point=p.tolist(),error_px=float(e)) for p,e in zip(target,errors)])


def _mutual_descriptor_pairs(source, reference):
    if source is None or reference is None or min(len(source), len(reference)) < 2:
        return None
    matcher = cv2.BFMatcher()

    def unique(a, b):
        return {p[0].queryIdx: p[0].trainIdx for p in matcher.knnMatch(a, b, k=2)
                if len(p) == 2 and p[0].distance < .7 * p[1].distance}

    forward, reverse = unique(source, reference), unique(reference, source)
    return [(i, j) for i, j in forward.items() if reverse.get(j) == i]


def sift_landmark_matches(template, moving, reference_features=None):
    """Lazily match one original pair, independently of any proposed transform."""
    from functools import cache

    @cache
    def matches(enhance):
        reference = reference_features("witness_sift" if enhance else "witness_raw") if reference_features else None
        ref, rd = reference if reference is not None else artwork_features(template, enhance=enhance)
        src, sd = artwork_features(moving, enhance=enhance)
        return ref, src, _mutual_descriptor_pairs(sd, rd)

    return matches


def refine_macro_artwork(template, moving, transform, *, diagnostics=None, sift_matches=None):
    sift_matches = sift_matches or sift_landmark_matches(template, moving)
    for enhance in (True, False):
        candidate = _refine_macro_artwork(
            template, moving, transform, enhance=enhance,
            diagnostics=diagnostics, sift_matches=sift_matches,
        )
        if candidate is not None:
            return candidate
    return None


def _refine_macro_artwork(template, moving, transform, *, enhance, sift_matches, diagnostics=None):
    """Refine a proposal using SIFT matches with disjoint spatial holdout.
    Only bounded corrections are allowed; downstream slot and outline checks remain mandatory.
    """
    def reject(reason, **details):
        if diagnostics is not None:
            diagnostics.append(dict(stage='refinement',enhance=enhance,reason=reason,**details))
        return None
    H=np.asarray(transform,float)
    ref, src, pairs = sift_matches(enhance)
    if pairs is None:
        return reject("insufficient_descriptors")
    if len(pairs)<24:
        return reject("insufficient_mutual_matches", matches=len(pairs))
    a=np.float32([src[i] for i,j in pairs])
    b=np.float32([ref[j] for i,j in pairs])
    order=np.lexsort((b[:,0],b[:,1]))
    held=order[::3]
    train=np.setdiff1d(order,held)
    fitted,inliers=cv2.findHomography(a[train],b[train],cv2.USAC_MAGSAC,2.)
    if fitted is None or inliers is None or int(inliers.sum())<12:
        return reject("insufficient_fit_inliers")
    geometry=macro_geometry(fitted,moving.shape,template.shape)
    if geometry is None:
        return reject("invalid_geometry")
    mh,mw=moving.shape[:2]
    grid=np.float32([[[x,y] for x in (0,mw/2,mw-1) for y in (0,mh/2,mh-1)]])
    shift=np.linalg.norm(cv2.perspectiveTransform(grid,fitted)-cv2.perspectiveTransform(grid,H),axis=2)
    if not np.isfinite(shift).all() or shift.max()>8.:
        return reject("excessive_displacement", displacement_px=shift.tolist())
    validation=heldout_registration_validation(fitted,a[held],b[held],template.shape)
    if not validation["verified"]:
        return reject("heldout_validation_failed", validation=validation)
    hull=cv2.contourArea(cv2.convexHull(b[held]))
    footprint=cv2.perspectiveTransform(np.float32([[[0,0],[mw-1,0],[mw-1,mh-1],[0,mh-1]]]),fitted)[0]
    if hull<max(256.,.20*abs(cv2.contourArea(footprint))):
        return reject("insufficient_spatial_coverage", hull_area=hull, footprint_area=abs(cv2.contourArea(footprint)))
    return dict(ok=True,method="sift_refined",to_template=fitted,landmark_validation=validation,
                inliers=int(inliers.sum()),inlier_ratio=float(inliers.mean()),
                residual_shift_px=validation["p95_error_px"],**geometry)
