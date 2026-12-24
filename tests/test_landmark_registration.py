import cv2
import numpy as np
import pytest
from gradeforge.cv.register import independent_landmark_validation, local_landmark_error
from gradeforge.precision import project
from .synth import textured_side


@pytest.mark.parametrize("shift",[(12,8),(-15,10)])
def test_known_transform_landmarks(shift):
    card,_=textured_side(17)
    dx,dy=shift
    H=np.array([[1.,0.,dx],[0.,1.,dy],[0.,0.,1.]])
    moving=cv2.warpPerspective(card,H,card.shape[1::-1])
    correct=independent_landmark_validation(card,moving,np.linalg.inv(H))
    wrong=independent_landmark_validation(card,moving,np.eye(3))
    assert correct["verified"], correct
    assert correct["p95_error_px"]<=2
    assert not wrong["verified"], wrong
    assert wrong["p95_error_px"]>2
    h,w=card.shape[:2]
    box=[w/2-30,h/2-5,60,10]
    error=local_landmark_error(correct,box,radius_px=200)
    assert error is not None and error<=2
    assert local_landmark_error(wrong,box) is None


@pytest.mark.parametrize("scale",[.75,1.,1.5])
def test_known_transform_defect_length(scale):
    H=np.array([[scale,0.,20.],[0.,scale,30.],[0.,0.,1.]])
    # Known axis-aligned scratch of 100 canonical pixels, 10 pixels/mm.
    box=np.array([200.,300.,100.,6.])
    observed=project(box,(1.,1.),H)
    recovered=project(observed,(1.,1.),np.linalg.inv(H))
    assert np.max(np.abs(recovered-box))<1e-6
    assert abs(recovered[2]/10.-10.)<1e-6


def test_local_uncertainty_requires_surrounding_landmarks():
    v=dict(verified=True,landmarks=[dict(point=[x,y],error_px=.5)
                                   for x,y in [(0,0),(10,0),(10,10),(0,10)]])
    assert local_landmark_error(v,[2,2,4,4])==.5
    assert local_landmark_error(v,[20,20,4,4]) is None


@pytest.mark.parametrize("case,expected", [
    ("unique", True), ("duplicates", True), ("too_few", False),
    ("conflict", False), ("wrong_transform", False),
])
def test_physical_landmark_identity(case, expected):
    from gradeforge.cv.register import _validate_landmarks
    points = np.float32([(x,y) for x in (10,35,65,90) for y in (10,35,65,90)])
    if case == "too_few":
        points = points[:8]
    if case in ("duplicates", "too_few", "conflict"):
        points = np.repeat(points, 2, axis=0)
    source = points.copy()
    target = points.copy()
    if case == "conflict":
        target[1] = [15, 15]
    descriptors = np.eye(len(points), dtype=np.float32)
    template = np.zeros((100,100,3), dtype=np.uint8)
    moving = template.copy()
    def detector(image):
        return (target if image is template else source), descriptors
    H = np.eye(3)
    if case == "wrong_transform":
        H[0,2] = 15
    result = _validate_landmarks(template, moving, H, detector=detector)
    assert result["verified"] is expected, result
    assert result["raw_mutual_matches"] == len(points)
    assert len(result["raw_landmarks"]) == len(points)
    if case == "duplicates":
        assert result["mutual_matches"] == 16
        assert result["duplicate_coordinate_matches"] == 16
    if case == "too_few":
        assert result["mutual_matches"] == 8
        assert result["reason"] == "insufficient_mutual_matches"
    if case == "conflict":
        assert result["reason"] == "ambiguous_coordinate_correspondence"
    if case == "wrong_transform":
        assert result["raw_p95_error_px"] > 2


@pytest.mark.parametrize("patch_verified", [True, False])
def test_coordinate_ambiguity_preserves_independent_recovery(monkeypatch, patch_verified):
    from gradeforge.cv import register
    calls = []
    def validate(*args, **kwargs):
        if kwargs.get("detector") is not None:
            calls.append("akaze")
            return dict(verified=False, reason="insufficient_landmarks")
        return dict(verified=False, reason="excessive_landmark_error" if kwargs.get("enhance") is False else "ambiguous_coordinate_correspondence")
    def patch(*args):
        calls.append("patch")
        return dict(verified=patch_verified, reason=None if patch_verified else "insufficient_mutual_matches")
    monkeypatch.setattr(register, "_validate_landmarks", validate)
    monkeypatch.setattr(register, "bidirectional_patch_validation", patch)
    image = np.zeros((100,100,3), dtype=np.uint8)
    result = register.independent_landmark_validation(image, image, np.eye(3))
    assert calls == ["akaze", "patch"]
    assert result["verified"] is patch_verified
    if patch_verified:
        assert result["witness"] == "bidirectional_patch"
        assert result["primary_validation"]["reason"] == "ambiguous_coordinate_correspondence"
    else:
        assert result["reason"] == "ambiguous_coordinate_correspondence"
        assert not result["patch_validation"]["verified"]


@pytest.mark.parametrize("case", ["correct", "wrong_transform", "wrong_artwork", "blank"])
def test_texture_aware_patch_witness(case):
    from gradeforge.cv.register import bidirectional_patch_validation
    rng = np.random.default_rng(2026)
    card = np.full((900,900,3), 150, dtype=np.uint8)
    # Sparse, nonrepeating texture away from the old fixed-grid centers.
    for y in range(75, 850, 100):
        for x in range(75, 850, 100):
            card[y-18:y+19,x-18:x+19] = rng.integers(0,256,(37,37,3),dtype=np.uint8)
    moving = card.copy()
    H = np.eye(3)
    if case == "wrong_transform":
        H[0,2] = 5
    elif case == "wrong_artwork":
        moving = rng.integers(0,256,card.shape,dtype=np.uint8)
    elif case == "blank":
        card[:] = 150
        moving[:] = 150
    result = bidirectional_patch_validation(card, moving, H)
    assert result["verified"] is (case == "correct"), result
    candidates = result["candidate_diagnostics"]
    assert len(candidates) == 81
    assert len({tuple(c["point"]) for c in candidates}) == 81
    assert all("reason" in c for c in candidates)
    assert sum(c["reason"] == "accepted" for c in candidates) == result["mutual_matches"]
    if case == "correct":
        assert result["mutual_matches"] >= 12
        assert result["coverage"] >= .2
        assert result["p95_error_px"] <= 2
    if case == "wrong_transform" and result["mutual_matches"] >= 12 and result["coverage"] >= .2:
        assert result["p95_error_px"] > 2


@pytest.mark.parametrize("reason", ["insufficient_landmarks", "insufficient_mutual_matches", "insufficient_spatial_coverage"])
@pytest.mark.parametrize("partial", [False, True])
def test_independent_recovery_after_sparse_sift(monkeypatch, reason, partial):
    from gradeforge.cv import register
    calls = []
    def validate(*args, **kwargs):
        calls.append("akaze" if kwargs.get("detector") else "sift")
        return dict(verified=False, reason=reason)
    def patch(*args):
        calls.append("patch")
        return dict(verified=False, reason="insufficient_mutual_matches")
    monkeypatch.setattr(register, "_validate_landmarks", validate)
    monkeypatch.setattr(register, "bidirectional_patch_validation", patch)
    image = np.zeros((100,100,3), dtype=np.uint8)
    result = register.independent_landmark_validation(image, image, np.eye(3), partial=partial)
    assert not result["verified"]
    assert calls == (["sift"] if partial else ["sift", "sift", "akaze", "patch"])
    if not partial:
        assert not result["patch_validation"]["verified"]


@pytest.mark.parametrize("case", ["repetitive_pattern", "wrong_artwork", "distinct_artwork"])
def test_two_dimensional_anchor_distinctiveness(case):
    from gradeforge.cv.register import bidirectional_patch_validation
    rng = np.random.default_rng(20261223)
    if case == "repetitive_pattern":
        tile = np.uint8([[30, 220], [220, 30]])
        gray = np.tile(tile, (450, 450))
        reference = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    else:
        reference = rng.integers(0, 256, (900, 900, 3), dtype=np.uint8)
    moving = (rng.integers(0, 256, reference.shape, dtype=np.uint8)
              if case == "wrong_artwork" else reference.copy())
    result = bidirectional_patch_validation(reference, moving, np.eye(3))
    assert result["verified"] is (case == "distinct_artwork"), result
    if case == "distinct_artwork":
        assert result["mutual_matches"] >= 12
        assert result["coverage"] >= .2
        assert result["p95_error_px"] <= 2.
    else:
        assert result["mutual_matches"] < 12
    if case == "repetitive_pattern":
        assert any(c["forward"].get("reason") in ("ambiguous_peak", "boundary_peak")
                   for c in result["candidate_diagnostics"])


def test_anchor_selection_does_not_depend_on_moving_artwork():
    from gradeforge.cv.register import bidirectional_patch_validation
    rng = np.random.default_rng(23)
    reference = rng.integers(0, 256, (900, 900, 3), dtype=np.uint8)
    unrelated = rng.integers(0, 256, reference.shape, dtype=np.uint8)
    good = bidirectional_patch_validation(reference, reference.copy(), np.eye(3))
    bad = bidirectional_patch_validation(reference, unrelated, np.eye(3))
    assert good["verified"] and not bad["verified"]
    assert [c["point"] for c in good["candidate_diagnostics"]] == [
        c["point"] for c in bad["candidate_diagnostics"]]
