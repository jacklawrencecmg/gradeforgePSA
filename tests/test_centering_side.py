"""Conservative front-only centering gate."""
import pytest
from fastapi.testclient import TestClient
from gradeforge.app import app
from gradeforge.centering_side import classify_card_side

@pytest.mark.parametrize("text,portrait", [
    ("career statistics\n2021 14 18 21 5", True),
    ("HEIGHT 6-2\nWEIGHT 190\nBORN 2000", True),
    ("Pokémon\nPokémon", False),
    ("Magic the Gathering\nDECKMASTER", False),
    ("YEAR AVG RBI HR\n2024 32 18 53 90\n2025 31 19 55 94", False),
])
def test_back_evidence_blocks(text, portrait):
    assert classify_card_side(text, portrait)["side"] == "back"

@pytest.mark.parametrize("text,portrait", [
    ("BASIC Pikachu HP 70\nPika Strike", False),
    ("RATED ROOKIE", False),
    ("SHOHEI OHTANI", True),
])
def test_front_cues(text, portrait):
    assert classify_card_side(text, portrait)["side"] == "front"

def test_unknown_is_not_a_front():
    assert classify_card_side("Topps", False)["side"] == "unknown"
    assert classify_card_side("", False)["side"] == "unknown"

@pytest.mark.parametrize("side", ["front", "back", "unknown"])
def test_endpoint_reports_side(monkeypatch, side):
    import importlib
    module = importlib.import_module("gradeforge.app")
    monkeypatch.setattr(module, "inspect_centering_front", lambda data: {"side": side, "reason": "test"})
    response = TestClient(app).post("/api/centering/check-front", files={"photo": ("test.png", b"test-image", "image/png")})
    assert response.status_code == 200
    assert response.json()["side"] == side
