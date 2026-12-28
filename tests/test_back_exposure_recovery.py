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


@pytest.mark.parametrize("directional", [True, False])
def test_back_interior_recovery_with_registered_same_light(directional):
    from tests.synth import comprehensive_photos, reverse_exposure
    photos = comprehensive_photos()
    close = reverse_exposure() if directional else photos["back_closeup"]
    result, _ = p.analyze_side(photos["back_full"], "back", [photos["back_closeup"]],
                               [("back_closeup", close, None)])
    primary, light, macro = result["view_analysis"]
    assert light["usable"] and light["landmark_validation"]["verified"]
    assert bool(result["surface"]["artwork_relief_assessed"]) is directional
    assert result["registration"]["lighting_stack"]["images"] == 2
    events = primary["autonomous_recovery"]
    if directional:
        assert macro["landmark_validation"]["verified"]
        assert any(e.get("source_role") == "macro1" for e in events)
        assert primary["checks"]["surface_relief_line"]["compared_views"] == ["primary", "macro1"]
    else:
        assert macro["duplicate_of"] and not macro["usable"]
        assert not any(e.get("source_role") == "macro1" for e in events)
    assert "_exposure" not in result["registration"]["macros"][0]


@pytest.mark.parametrize("missing", ["interior", "outline"])
def test_masked_recovery_requires_entire_inspection_area(monkeypatch, missing):
    mask = np.full((48, 36), 255, np.uint8)
    valid = mask.copy()
    valid[24 if missing == "interior" else 0, 16] = 0
    rect = np.zeros((*mask.shape, 3), np.uint8)
    row = dict(role="macro1", usable=True, sha256=p.sha256(b"other"),
               landmark_validation={"verified": True})
    meta = dict(index=0, method="ecc", registered=True, slot_valid=True,
                to_canvas=np.eye(3), cc=.99, scale=1., residual_shift_px=.01,
                _exposure=(rect, valid, rect))
    monkeypatch.setattr(p, "build_stack", lambda *args: SimpleNamespace(diversity_ok=True))
    args = (rect, mask, [row], [meta], {"primary": b"original", "macro1": b"other"}, 5.)
    assert p.recover_full_back_exposure(*args) == (None, None)
    match, _ = p.recover_full_back_exposure(*args, interior_only=True)
    if missing == "interior":
        assert match is None
    else:
        assert match["coverage"] < 1 and match["valid"][0, 16] == 0
