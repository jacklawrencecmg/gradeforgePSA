import pytest
from gradeforge.card_catalog import CardRecord, rank_candidates

def record(id, parallel, print_run=None):
    return CardRecord(id, "Topps", 2024, "Chrome", "Base", "23",
                      "Example Player", parallel, "https://example.com/checklist",
                      print_run=print_run)

def test_parallel_conflict_excludes_base():
    result = rank_candidates([record("base", "Base"), record("gold", "Gold", 50)],
                             {"card_number": "23", "parallel": "gold"})
    assert [c["record_id"] for c in result["candidates"]] == ["gold"]
    assert not result["identity_verified"]

def test_missing_parallel_preserves_ambiguity():
    result = rank_candidates([record("base", "Base"), record("gold", "Gold", 50)],
                             {"card_number": "23"})
    assert result["total_candidates"] == 2

def test_serial_conflict():
    assert rank_candidates([record("gold", "Gold", 50)], {"print_run": 99})["status"] == "no_match"

def test_no_evidence():
    assert rank_candidates([], {})["status"] == "insufficient_evidence"

def test_invalid_print_run():
    with pytest.raises(ValueError):
        record("bad", "Gold", 0)
