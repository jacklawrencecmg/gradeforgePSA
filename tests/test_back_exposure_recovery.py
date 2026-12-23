"""Controls for reuse of existing back close-up lighting evidence."""
import numpy as np
import pytest
from types import SimpleNamespace
from gradeforge.cv import pipeline as p

@pytest.mark.parametrize("case,accepted", [
    ("valid", True), ("duplicate", False), ("same_original", False),
    ("partial", False), ("unverified", False), ("wrong_slot", False),
    ("coverage", False), ("same_light", False), ("residual", False),
    ("hash_mismatch", False), ("wrong_artwork", False),
])
def test_recover_full_back_exposure(monkeypatch, case, accepted):
    rect = np.full((40, 30, 3), 100, np.uint8)
    mask = np.full((40, 30), 255, np.uint8)
    valid = mask.copy()
    if case == "coverage":
        valid[:, 0] = 0
    original = b"primary"
    data = original if case == "same_original" else b"closeup"
    row = dict(role="macro1", usable=True, sha256=p.sha256(data),
               landmark_validation=dict(verified=case not in ("unverified", "wrong_artwork")))
    if case == "duplicate":
        row["duplicate_of"] = "back primary"
    if case == "hash_mismatch":
        row["sha256"] = p.sha256(b"other")
    meta = dict(index=0, slot="edge_top" if case == "partial" else None,
                method="ecc", registered=True, slot_valid=case != "wrong_slot",
                to_canvas=np.eye(3), cc=.99, scale=1.,
                residual_shift_px=p.ECC_MAX_RESIDUAL_PX+1 if case=="residual" else 0.)
    monkeypatch.setattr(p, "_safe_decode", lambda _: rect)
    monkeypatch.setattr(p, "detect_card", lambda _: SimpleNamespace(ok=True, warnings=[], rectangularity=.99))
    monkeypatch.setattr(p, "rectify", lambda *a, **k: (rect, valid, np.eye(3)))
    monkeypatch.setattr(p, "build_stack", lambda *a: SimpleNamespace(diversity_ok=case!="same_light"))
    match, evidence = p.recover_full_back_exposure(rect, mask, [row], [meta],
                                                   {"primary": original, "macro1": data}, 1.)
    assert (match is not None) == accepted
    assert (evidence is not None) == accepted
    if accepted:
        assert match["role"] == evidence["role"] == "macro1"
        assert match["coverage"] == 1.
        assert np.array_equal(match["valid"], mask)
