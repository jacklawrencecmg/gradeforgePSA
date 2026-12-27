"""Identity safety controls, using public checklist facts and local synthetic pixels."""
from concurrent.futures import Future

import cv2
import pytest

from gradeforge.intelligence.identify import identify, rank
from gradeforge.intelligence.references import fingerprint
from gradeforge.intelligence.service import Intelligence, attach_confidence
from gradeforge.smart_capture import scan_choices

BASE = "2024 Topps Chrome #1 Shohei Ohtani Base"


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    return Intelligence(tmp_path_factory.mktemp("scan-integrity") / "catalog.sqlite")


def assert_manual(result, reason):
    assert result["requires_confirmation"] and result["status"] != "high"
    assert reason in result["unresolved"]
    attach_confidence({"identification":result, "analysis_confidence":{}})
    assert result["market_query"] is None


@pytest.mark.parametrize("flag", ["SSP", "Short Print", "Color Swap", "Flip Stock", "Missing Signature"])
def test_unlisted_printing_cannot_be_sold_as_base(service, flag):
    result = rank(service.catalog, {"front": BASE, "back": flag})
    assert_manual(result, "variation")
    assert scan_choices(result, service)["scan_status"] == "printing"


def test_label_cannot_supply_missing_release(service):
    result = rank(service.catalog, {"front":"#1 Base Shohei Ohtani", "label":"2024 Topps Chrome"})
    assert_manual(result, "label-only evidence")
    assert result["identity"]["subject"] == "Shohei Ohtani"
    photographed = rank(service.catalog, {"front":"Shohei Ohtani Base", "back":"2024 Topps Chrome #1",
                                          "label":"Shohei Ohtani"})
    assert not photographed["requires_confirmation"]


def test_back_in_front_slot_has_same_abstention_in_scan_and_report(service):
    result = rank(service.catalog, {"front":BASE}, {"front":{"usable":True,"side_hint":"back"}})
    assert_manual(result, "card side")
    assert scan_choices(result, service)["scan_status"] == "reverse"


def test_conflicting_reference_on_other_side_blocks_automatic_identity(service, monkeypatch):
    catalog = service.catalog
    key = rank(catalog, {"front":BASE})["identity"]["variant_id"]
    other = rank(catalog, {"front":"2024 Topps Chrome #300 Julio Rodriguez Base"})["identity"]["variant_id"]
    hits = {"front":{key}, "back":{other}}
    monkeypatch.setattr(catalog, "reference_matches", lambda fps: set().union(*(hits[s] for s in fps)))
    visual = {s: {"usable":True,"fingerprint":fp} for s, fp in (("front","a"*16), ("back","b"*16))}
    result = rank(catalog, {"front":BASE}, visual)
    assert_manual(result, "reference conflict")
    # A common reverse design supporting both is not a contradictory side.
    hits["back"].add(key)
    assert not rank(catalog, {"front":BASE}, visual)["requires_confirmation"]


def test_licensed_artwork_direction_recovery_cannot_verify_printing_alone(service, monkeypatch):
    from tests.synth import textured_side
    image, _ = textured_side(122)
    key = rank(service.catalog, {"front":BASE})["identity"]["variant_id"]
    fp = fingerprint(image)
    monkeypatch.setattr(service.catalog, "references", [(key,"front",fp)])
    monkeypatch.setattr(service.catalog, "reference_matches",
                        lambda fps: {key} if fps.get("front") == fp else set())
    monkeypatch.setattr("gradeforge.intelligence.identify.read_rect",
                        lambda rect: {"status":"unavailable"})
    job = Future()
    job.set_result(service.inspect_primary(cv2.rotate(image, cv2.ROTATE_180),{"sharpness_var":60},{}))
    result = identify(service.catalog, {"front":job})
    assert result["requires_confirmation"]
    assert "Shohei Ohtani" in scan_choices(result,service)["choices"][0]
    assert result["evidence"]["visual"]["front"]["reading_rotation"] == 180


def test_release_specific_variation_cannot_be_outscored_by_base(service):
    variant = "Award Winners Variation"
    result = rank(service.catalog, {"front": BASE, "back": variant})
    assert_manual(result, "variation")
    separate = rank(service.catalog, {"front": BASE.replace("Base", variant)})
    assert separate["identity"]["subset"] == variant
    assert "variation" not in separate["unresolved"]
