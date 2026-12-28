import pytest

from gradeforge.capture_validation import full_view, explain


@pytest.mark.parametrize("field,value,code", [
    ("card_width_px", 899, "resolution"),
    ("perspective_skew", .081, "perspective"),
    ("sharpness_var", 19, "focus"),
    ("sharpness_var", float("nan"), "unavailable"),
    ("perspective_skew", None, "unavailable"),
    ("sharpness_var", True, "unavailable"),
    ("clipped_fraction", .041, "glare"),
    ("border_overexposed", True, "glare"),
])
def test_capture_checks(field, value, code):
    metrics = dict(card_width_px=900, sharpness_var=20, perspective_skew=.08)
    glare = dict(clipped_fraction=.04, border_overexposed=False)
    assert full_view(metrics, glare) == ("ready", "")
    (metrics if field in metrics else glare)[field] = value
    result, reason = full_view(metrics, glare)
    assert result == code and reason
    expected = "ready" if code == "resolution" else code
    assert full_view(metrics, glare, centering=True)[0] == expected


def test_capture_is_not_final_evidence():
    row = explain("back_light_1", dict(accepted=False, reason_code="lighting_diversity"))
    assert row["stage"] == "capture_check" and row["characteristic"] == "surface"
    assert row["reason_code"] == "lighting_diversity"
    assert row["recovery"] == "pending_evidence_review"


def test_release_revision(client, monkeypatch):
    monkeypatch.setenv("GRADEFORGE_BUILD_REVISION", "not-a-commit")
    assert "revision" not in client.get("/api/health").json()
    monkeypatch.setenv("GRADEFORGE_BUILD_REVISION", "0123abcdef" * 4)
    assert client.get("/api/health").json()["revision"] == "0123abcdef" * 4
