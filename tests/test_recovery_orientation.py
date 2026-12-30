"""Registration controls for measurements made in each view's own orientation."""
from copy import deepcopy

import numpy as np
import pytest

from gradeforge.cv import pipeline


def _upside_down():
    return dict(role="light2", usable=True, sha256="second", resolution=[1000, 1400],
                landmark_validation={"verified": True},
                view_to_card=[[-1, 0, 999], [0, -1, 1399], [0, 0, 1]],
                alternative_centering=dict(measurable=True, worst_pct=60, uncertainty_pct=1,
                                           lr_split=[40, 60], tb_split=[55, 45],
                                           left_px=40, right_px=60, top_px=55, bottom_px=45))


def test_opposite_exposures_recover_centering_when_primary_is_unmeasurable(monkeypatch):
    from tests.synth import comprehensive_photos

    photos = comprehensive_photos(offset_front=True)
    measure = pipeline.measure_centering
    # Reproduce an unavailable primary detector without changing either
    # alternative photograph, the registration or the independent witnesses.
    primary = []
    def unavailable_once(rect):
        if not primary:
            primary.append(measure(rect))
            return {"measurable": False, "reason": "No primary split."}
        return measure(rect)
    monkeypatch.setattr(pipeline, "measure_centering", unavailable_once)
    result, _ = pipeline.analyze_side(photos["front_full"], "front",
                                     [photos["angled_1"], photos["angled_2"]], preview_only=True)
    upright, inverted = result["view_analysis"][1:]
    assert all(row["usable"] and row["landmark_validation"]["verified"]
               for row in (upright, inverted))
    assert inverted["alternative_centering"]["lr_split"][0] < 25
    recovered = result["centering"]
    assert recovered["measurable"]
    assert recovered["lr_split"] == pytest.approx(primary[0]["lr_split"], abs=1)
    assert recovered["left_px"] > recovered["right_px"]
    assert result["quality"]["sufficient_for"]["centering"]
    assert recovered["source_role"] in ("light1", "light2")


def test_signed_offsets_and_independent_geometry_follow_verified_half_turn():
    row = _upside_down()
    row["independent_wear"] = dict(
        corners=[dict(id="br", radius_mm=.52), dict(id="tl", radius_mm=.11)],
        edges=[dict(id="bottom", roughness_rms_mm=.07), dict(id="top", roughness_rms_mm=.12)])
    original = deepcopy(row)
    measured, role = pipeline.recover_centering({}, {}, [row])
    assert role == "light2"
    assert measured["lr_split"] == [60, 40] and measured["tb_split"] == [45, 55]
    assert measured["left_px"] == 60 and measured["bottom_px"] == 55
    wear = dict(corners=[dict(id="tl")], edges=[dict(id="top")])
    rois = [dict(id=key, inspectable="no", reasons=[]) for key in ("corner_tl", "edge_top")]
    pipeline.recover_perimeter_measurements(wear, rois, [row])
    assert wear["corners"][0]["radius_mm"] == .52
    assert wear["edges"][0]["roughness_rms_mm"] == .07
    assert row == original


def test_rotated_partial_axis_display_does_not_create_complete_split():
    partial = _upside_down()
    del partial["alternative_centering"]
    partial["partial_centering"] = {"lr": dict(split=[40, 60], uncertainty_pct=1)}
    assert pipeline.recover_partial_axes({}, [partial])["lr"]["split"] == [60, 40]
    assert pipeline.recover_centering({}, {}, [partial]) is None
    assert not pipeline.recover_partial_axes(dict(partial_axes=partial["partial_centering"]), [partial])


@pytest.mark.parametrize("change", [
    dict(view_to_card=np.diag([-1,-1,1]).tolist()),
    dict(view_to_card=[[-1, 0, 999], [0, 1, 0], [0, 0, 1]]),
    dict(view_to_card=[[0, -1, 999], [1, 0, 0], [0, 0, 1]]),
    dict(view_to_card=[[1, 0, float("nan")], [0, 1, 0], [0, 0, 1]]),
    dict(landmark_validation={"verified":False}), dict(duplicate_of="primary"),
])
def test_invalid_transform_or_unverified_view_cannot_supply_split(change):
    assert pipeline.recover_centering({}, {}, [dict(_upside_down(), **change)]) is None


def test_rotation_cannot_hide_actual_contradiction():
    upright = dict(_upside_down(), role="light1", sha256="first", view_to_card=np.eye(3).tolist())
    assert pipeline.recover_centering({}, {}, [_upside_down(), upright]) is None


def test_conflicting_partial_witness_blocks_full_recovery_but_preserves_other_axis():
    full = _upside_down()
    partial = dict(full, role="macro1", sha256="third",
                   partial_centering={"lr": dict(split=[60, 40], uncertainty_pct=1)})
    del partial["alternative_centering"]
    rows = [partial, full]
    assert pipeline.recover_centering({}, {}, rows) is None
    axes = pipeline.recover_partial_axes({}, rows)
    assert set(axes) == {"tb"}
    assert axes["tb"]["split"] == [45, 55]
    assert axes["tb"]["source_role"] == "light2"
    assert pipeline.recover_centering({}, {}, [dict(partial, duplicate_of="primary"), full])


def test_full_views_with_one_disputed_axis_keep_only_consistent_measurement():
    first = _upside_down()
    other = dict(first, role="light1", sha256="third",
                 alternative_centering=dict(first["alternative_centering"], lr_split=[60, 40]))
    assert pipeline.recover_centering({}, {}, [first, other]) is None
    assert set(pipeline.recover_partial_axes({}, [first, other])) == {"tb"}


def test_primary_conflict_survives_partial_merge_in_side_pipeline(monkeypatch):
    from tests.synth import comprehensive_photos

    photos = comprehensive_photos(offset_front=True)
    measure = pipeline.measure_centering
    # Inject an ambiguous primary border and an incompatible partial reading.
    # The last, inverted view still goes through normal border measurement.
    splits = iter(([40, 60], [60, 40]))

    def ambiguous(rect):
        split = next(splits, None)
        if split is None:
            return measure(rect)
        return dict(measurable=False, reason="Incomplete border",
                    partial_axes={"lr": dict(split=split, uncertainty_pct=1)})

    monkeypatch.setattr(pipeline, "measure_centering", ambiguous)
    result, _ = pipeline.analyze_side(photos["front_full"], "front",
                                      [photos["angled_1"], photos["angled_2"]], preview_only=True)
    assert all(row["landmark_validation"]["verified"] for row in result["view_analysis"][1:])
    c = result["centering"]
    assert not c["measurable"]
    assert c["conflicting_axes"] == ["lr"]
    assert set(c["partial_axes"]) == {"tb"}
    assert c["partial_axes"]["tb"]["source_role"] == "light2"
    assert not result["quality"]["sufficient_for"]["centering"]
