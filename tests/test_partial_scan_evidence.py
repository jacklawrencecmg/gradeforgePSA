"""Controlled OCR transcripts. No exact reference or real customer photos."""
from concurrent.futures import Future
import json

from gradeforge.intelligence.identify import identify, rank


class EmptyChecklist:
    version = "empty"

    def find(self, text, fingerprints):
        return []


def job(result):
    future = Future()
    future.set_result(result)
    return future


def test_no_checklist_match_retains_only_photographic_hints():
    result = identify(EmptyChecklist(), {
        "front": job(("Davante Adams\nMOSAIC\nPrivate note", {"usable": True})),
        "back": job(("PANINI", {"usable": True})),
    }, "2025 Chrome #89")
    assert result["partial_identity"] == {"manufacturer": ["Panini"], "product": ["Mosaic"]}
    assert result["identity"] is None and result["requires_confirmation"]
    assert "Private note" not in json.dumps(result)
    assert "Davante Adams" not in json.dumps(result)


def test_supplemental_text_preserved_without_a_catalog_record():
    result = identify(EmptyChecklist(), {
        "front": job(("MOSAIC", {"usable": True})),
        "front_closeup": job(("Panini #89\nAnother private note")),
    })
    assert result["partial_identity"] == {"manufacturer": ["Panini"], "product": ["Mosaic"], "number": ["89"]}
    assert result["evidence"]["inputs"]["front_closeup"]["number"] == ["89"]
    assert result["identity"] is None and result["requires_confirmation"]
    assert "Another private note" not in json.dumps(result)


def test_no_hints_from_unusable_photos_or_manual_label():
    result = rank(EmptyChecklist(), {"front":"Prizm #54","label":"Bowman 2025"},
                  {"front":{"usable":False}})
    assert not result["partial_identity"]
    assert not rank(EmptyChecklist(), {"label":"Panini Mosaic"})["partial_identity"]


def test_ambiguous_photo_identifiers_are_not_collapsed():
    result = rank(EmptyChecklist(), {"front":"Topps 2020 #44", "back":"PANINI #47"})
    assert result["partial_identity"] == {"manufacturer":["Topps","Panini"],"number":["44","47"],"year":["2020"]}
    assert result["identity"] is None and result["requires_confirmation"]
