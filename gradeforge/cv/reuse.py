"""Short-lived scoped registration and detector measurements. No photos or grades."""
from collections import OrderedDict
from copy import deepcopy
from threading import Lock
from time import monotonic

_entries = OrderedDict()
_lock = Lock()
_FIELDS = ("ok","method","inliers","inlier_ratio","residual_shift_px","to_template",
           "footprint","polygon","scale","overlap","scale_tried")


def alignment(key, compute):
    if not key:
        return compute(), False
    with _lock:
        now=monotonic()
        while _entries and next(iter(_entries.values()))[0] <= now:
            _entries.popitem(last=False)
        if key in _entries:
            return deepcopy(_entries[key][1]), True
    result=compute()
    if result.get("ok"):
        geometry=deepcopy({k:result[k] for k in _FIELDS if k in result})
        with _lock:
            _entries.pop(key,None)
            _entries[key]=(monotonic()+300,geometry)
            while len(_entries)>256:
                _entries.popitem(last=False)
    return result, False


# Numeric perimeter observations only, before IDs, crops, review and grading.
# Never reuse recovered attempts, exceptions, or image buffers.
_regions = OrderedDict()


def perimeter_key(scope, side, digest, rect, mask, lights, centering, src_ppm):
    if not scope:
        return None
    from hashlib import sha256
    from .. import __version__
    import numpy as np
    pixels = sha256()
    for frame in (rect, mask, *lights):
        pixels.update(str((frame.shape, str(frame.dtype))).encode())
        pixels.update(np.ascontiguousarray(frame))
    return (scope, __version__, "perimeter-v1", side, digest, pixels.digest(),
            repr(centering.get("border_lab")), bool(centering.get("measurable")), src_ppm)


def perimeter(key, compute):
    return measurement(key, compute, lambda v: len(v[0]) == 4 and len(v[1]) <= 64)


def centering(scope, side, rect, detector):
    """Border measurement depends only on rectified pixels, never on other views."""
    from hashlib import sha256
    import numpy as np
    from .. import __version__
    key = (scope, __version__, "centering-v1", detector, side, rect.shape,
           rect.dtype.str, sha256(np.ascontiguousarray(rect)).digest()) if scope else None
    return measurement(key, lambda: detector(rect),
                       lambda v: v.get("measurable") and not v.get("failure"))


def measurement(key, compute, valid):
    if key is None:
        return compute(), False
    with _lock:
        now = monotonic()
        while _regions and next(iter(_regions.values()))[0] <= now:
            _regions.popitem(last=False)
        if key in _regions:
            return deepcopy(_regions[key][1]), True
    values = compute()
    # Only store complete sets with a bounded number of findings.
    if valid(values):
        with _lock:
            _regions.pop(key, None)
            _regions[key] = (monotonic()+120, deepcopy(values))
            while len(_regions)>32:
                _regions.popitem(last=False)
    return values, False


def differential(region_key, aligned, ctx, stack, side, taken, detector):
    """Reuse joint observations only for the same ordered light stack and exclusion mask."""
    from hashlib import sha256
    import numpy as np

    key = None
    if region_key:
        digest = sha256()
        for frame in (*aligned, *stack.valid, taken):
            digest.update(str((frame.shape, frame.dtype.str)).encode())
            digest.update(np.ascontiguousarray(frame))
        key = (region_key, "differential-v1", detector, side, ctx.ppm,
               tuple(stack.roles), repr(stack.reg), digest.digest())

    def inspect():
        compared = set()
        findings = detector(ctx, stack, side, taken, evaluated=compared)
        return findings, compared

    return measurement(key, inspect, lambda v: bool(v[1]) and len(v[0]) <= 64)
