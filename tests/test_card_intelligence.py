from gradeforge.card_intelligence import text_candidates, compare_cards
from . import synth

def test_identity_candidates_not_verified_identity():
    r=text_candidates("PLAYER NAME\n2024\n#23\n12/99\n")
    assert r["possible_years"]==["2024"]
    assert "23" in r["possible_card_numbers"]
    assert "12/99" in r["possible_card_numbers"]
    assert "Confirm" in r["note"]

def test_reference_comparison_identical_synthetic_card():
    card,mask=synth.make_card()
    data=synth.encode(synth.photograph(card,mask))
    r=compare_cards(data,data)
    assert r["status"]=="evaluated"
    assert r["metrics"]["registered_ssim"]>.99
