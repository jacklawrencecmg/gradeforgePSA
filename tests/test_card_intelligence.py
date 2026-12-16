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

def test_surface_solver_flat_and_inconsistent():
    import numpy as np
    from gradeforge.surface_research import solve_surface, LIGHTS
    flat=np.broadcast_to((LIGHTS@np.array([0.,0.,.6]))[:,None,None],(4,64,48))
    r=solve_surface(flat,np.ones((64,48),bool))
    assert r["status"]=="evaluated"
    assert max(abs(z) for row in r["height"] for z in row if z is not None)<1e-6
    assert solve_surface(flat,np.zeros((64,48),bool))["status"]=="unavailable"

def test_market_unconfigured_never_reports_prices(monkeypatch):
    from gradeforge.market_browse import active_listings
    monkeypatch.delenv("GRADEFORGE_EBAY_BROWSE",raising=False)
    assert active_listings("card")["status"]=="unavailable"
