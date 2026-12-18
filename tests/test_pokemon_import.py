import hashlib
import pytest
from gradeforge.intelligence.pokemon_import import add_release

def import_rows(tmp_path, rows, **overrides):
    source = tmp_path / "source.pdf"
    source.write_bytes(b"synthetic test fixture, not a publisher document")
    csv = tmp_path / "rows.csv"
    csv.write_text("number,subject,rarity,finish\n" + rows, encoding="utf-8")
    args = dict(csv_path=csv, source_path=source,
        source_url="https://www.pokemon.com/example.pdf", release_id="fixture",
        set_name="Test fixture", year=2023, version="test-2", verified_on="2026-12-17")
    args.update(overrides)
    manifest = {"version":"test-1","sources":{},"releases":[]}
    result = add_release(manifest, **args)
    assert manifest["releases"] == []
    return result

def test_explicit_printings(tmp_path):
    result = import_rows(tmp_path, "001,Fixture,Common,Non-Holo\n001,Fixture,Common,Reverse Holofoil\n002,Other,Double Rare,\n")
    entries = result["releases"][0]["entries"]
    assert len(entries) == 2
    assert entries[0]["variants"] == [{"finish":["Non-Holo"]},{"finish":["Reverse Holofoil"]}]
    assert entries[1]["variants"] == [{}]
    assert result["sources"]["pokemon-fixture"]["sha256"] == hashlib.sha256((tmp_path/"source.pdf").read_bytes()).hexdigest()

@pytest.mark.parametrize("rows", [
    "001,Fixture,Common,Non-Holo\n001,Fixture,Common,Non-Holo\n",
    "001,Fixture,Common,Non-Holo\n001,Other,Common,Reverse Holofoil\n",
    "001,Fixture,Invented rarity,Non-Holo\n",
    "",
])
def test_reject_invalid_rows(tmp_path, rows):
    with pytest.raises(ValueError):
        import_rows(tmp_path, rows)

def test_reject_same_version(tmp_path):
    with pytest.raises(ValueError):
        import_rows(tmp_path, "001,Fixture,Common,Non-Holo\n", version="test-1")


def test_english_151_is_complete_without_implied_printings():
    from gradeforge.intelligence.catalog import manifest
    from gradeforge.intelligence.pokemon_import import english_151
    actual = next(r for r in manifest()["releases"] if r["id"] == "sv151")
    entries = {entry["number"]: entry for entry in actual["entries"]}
    assert len(entries) == 207
    assert entries["003/165"]["subject"] == "Venusaur ex"
    assert entries["003/165"]["variants"] == [{}]
    assert entries["207/165"]["rarity"] == "Hyper Rare"
    assert len(entries["001/165"]["variants"]) == 2
    with pytest.raises(ValueError, match="Incomplete"):
        english_151("", actual["entries"])
