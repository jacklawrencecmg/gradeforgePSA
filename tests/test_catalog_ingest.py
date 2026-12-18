from gradeforge.catalog_ingest import Catalog
from gradeforge.parallel_taxonomy import discover_terms, inspection_guidance

def test_ingest_idempotent(tmp_path):
    catalog = Catalog(tmp_path / "catalog.sqlite")
    row = dict(record_id="fixture", manufacturer="Topps", year=2024,
               product="Chrome", set_name="Base", card_number="23",
               subject="Fixture Player", parallel="Gold",
               source_url="https://example.com/fixture", print_run=50)
    assert catalog.ingest([row])["changed"] == 1
    assert catalog.ingest([row])["changed"] == 0
    assert catalog.count() == 1
    assert catalog.rank({"parallel": "Gold"})["total_candidates"] == 1
    assert catalog.rank({"parallel": "Base"})["status"] == "no_match"

def test_literal_terms_and_advisory():
    assert "zebra" in discover_terms("Zebra Prizm")["pattern"]
    assert "red" not in discover_terms("registered")["color"]
    assert inspection_guidance("cracked ice")["grade_adjustment"] is None
    assert inspection_guidance("cracked ice")["notes"]
