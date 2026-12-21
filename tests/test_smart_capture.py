from tests.synth import comprehensive_photos
from gradeforge.smart_capture import advise, preview, SLOTS
from gradeforge.integrity import REQUIRED


def test_pilot_preflight_keeps_history_empty(client):
    photos = comprehensive_photos()
    assert set(photos) == SLOTS and len(REQUIRED) == 13
    files = {key: (key+".jpg", photos[key], "image/jpeg") for key in ("front_full","back_full")}
    response = client.post("/api/smart/check", files=files, data={"identify":"1"})
    assert response.status_code == 200
    result = response.json()
    assert "grade" not in result and "gem" not in result
    assert result["sides"]["front"]["ready"]["centering"]
    assert any(s["slot"] == "angled_1" for s in result["sides"]["front"]["suggestions"])
    assert not client.get("/api/history").json()["items"]
    files["back_full"] = files["front_full"]
    advice = client.post("/api/smart/check", files=files).json()
    assert advice["sides"]["back"]["suggestions"][0]["slot"] == "back_full"


def test_recommendation_order_and_reassessment():
    data = dict(ok=True, quality=dict(sharpness_var=80, card_width_px=1300,
                perspective_skew=.01, sufficient_for=dict(centering=True)),
                surface={"glare":{"clipped_fraction":.1}}, findings=[{"target":"corner_tr"}],
                completeness={"rois":[]})
    def requests(views):
        return advise("front", data, views, ["Prizm"])["suggestions"]
    assert requests([])[0]["slot"] == "angled_1"
    assert requests(["angled_1"])[0]["slot"] == "angled_2"
    assert requests(["angled_1","angled_2"])[0]["slot"] == "front_corner_tr"
    assert any(v["slot"] == "front_edge_left" for v in requests([]))
    assert not requests(SLOTS)
    data["quality"]["sharpness_var"] = 2
    assert requests([])[0]["slot"] == "front_full"


def test_preflight_does_not_reserve_guest_grade(tmp_path):
    from tests.test_paywall import make_app, client
    app, _ = make_app(tmp_path)
    c = client(app)
    r = c.post("/api/smart/check", files={"front_full": ("bad.jpg", b"bad", "image/jpeg")})
    assert r.json()["sides"]["front"]["suggestions"][0]["slot"] == "front_full"
    assert c.get("/api/me").json()["free_available"] is True
