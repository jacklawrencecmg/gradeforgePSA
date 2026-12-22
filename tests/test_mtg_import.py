import json
import pytest

from gradeforge.intelligence.mtg_import import import_folder, parse

REVIEW = "2026-12-19"


def fixture():
    card = dict(name="Left // Right", layout="split", setCode="ABC", language="English",
                availability=["paper"], number="4", rarity="rare", finishes=["foil","nonfoil"])
    return dict(meta=dict(date=REVIEW), data=dict(code="ABC", name="Test", releaseDate="2001-02-03",
                totalSetSize=1, cards=[dict(card, side=side) for side in ("a","b")]))


def test_atomic_incremental_import(tmp_path):
    base = dict(version="1", releases=[], sources={})
    path = tmp_path / "ABC.json"
    doc = fixture()
    path.write_text(json.dumps(doc))
    after = import_folder(base, tmp_path, REVIEW, "2")
    assert not base["releases"]
    entry, = after["releases"][0]["entries"]
    assert len(entry["variants"]) == 2
    assert import_folder(after, tmp_path, REVIEW, "3") == after
    doc["data"]["name"] = "Other"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        import_folder(after, tmp_path, REVIEW, "3")
    assert after["releases"][0]["set"] == "Test"


@pytest.mark.parametrize("change", ["side","rarity","size","code","finish","digital"])
def test_reject_incomplete_or_inconsistent_set(change):
    doc = fixture()
    data = doc["data"]
    if change == "size":
        data["totalSetSize"] = 2
    elif change == "code":
        data["code"] = "XYZ"
    elif change == "digital":
        for card in data["cards"]:
            card["availability"] = ["mtgo"]
    elif change == "finish":
        data["cards"][1]["finishes"] = []
    else:
        data["cards"][1][change] = "a"
    with pytest.raises(ValueError):
        parse(json.dumps(doc).encode(), "ABC", REVIEW)


@pytest.mark.parametrize("layout", ["transform", "modal_dfc", "flip", "adventure"])
def test_face_names_link_to_one_printing(layout):
    doc = fixture()
    for card, name in zip(doc["data"]["cards"], ["Left", "Right"]):
        card.update(layout=layout, faceName=name)
    _, release = parse(json.dumps(doc).encode(), "ABC", REVIEW)
    entry, = release["entries"]
    assert entry["aliases"] == ["Left", "Right"]
    assert len(entry["variants"]) == 2
    doc["data"]["cards"][1]["faceName"] = "Different card"
    with pytest.raises(ValueError):
        parse(json.dumps(doc).encode(), "ABC", REVIEW)
