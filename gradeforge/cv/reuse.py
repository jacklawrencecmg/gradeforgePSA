"""Short-lived registration geometry only. No photographs, names or grading results."""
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
