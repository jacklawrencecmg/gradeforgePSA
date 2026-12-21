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


def test_hosted_pilot_switch(monkeypatch):
    from gradeforge.config import Settings
    monkeypatch.setenv("FLY_APP_NAME","gradeforgepsa")
    monkeypatch.delenv("GRADEFORGE_SMART_CAPTURE",raising=False)
    assert not Settings.from_env().smart_capture
    monkeypatch.setenv("GRADEFORGE_SMART_CAPTURE","1")
    assert Settings.from_env().smart_capture


def test_smart_retry_replays_owned_report(tmp_path):
    import json
    from tests.test_paywall import make_app, client
    app, _ = make_app(tmp_path)
    c = client(app)
    photos = comprehensive_photos()
    files = {side:(side+".jpg", photos[side+"_full"], "image/jpeg") for side in ("front","back")}
    headers = {"Idempotency-Key":"smart-session-retry-12345678"}
    data = {"analysis_mode":"smart", "capture_inventory":json.dumps(
        {"front_full":"automatic","back_full":"manual"})}
    def submit(session):
        return session.post("/api/analyze",files=files,headers=headers,data=data)
    first = submit(c)
    assert first.status_code == 200
    assert not c.get("/api/me").json()["free_available"]
    assert submit(c).json()["id"] == first.json()["id"]
    assert submit(client(app)).status_code == 409
    files["back"] = files["front"]
    assert submit(c).status_code == 409


def test_reverse_exposure_must_register_and_reveal_relief():
    from gradeforge.analyze import analyze_card
    from tests.synth import reverse_exposure
    photos = comprehensive_photos()
    front, back = photos["front_full"], photos["back_full"]
    def inspect(exposure):
        return analyze_card(front, back, [photos["angled_1"]], [exposure],
                            submission={"mode":"smart"})[0]
    duplicate = inspect(back)
    assert not duplicate["analysis_confidence"]["projection_supported"]
    assert "back artwork relief" in duplicate["analysis_confidence"]["projection_limitations"]
    clean = inspect(reverse_exposure())
    assert clean["integrity"]["verified_photos"] == 4
    assert not clean["integrity"]["missing_core"]
    assert clean["analysis_confidence"]["projection_supported"]
    assert clean["analysis_confidence"]["grading_status"] == "partial"
    assert clean["gem"]["most_likely"]["grade"] is None


def test_adaptive_gate_rejects_unmeasured_regions_and_outline_only():
    from gradeforge.confidence import adaptive_gaps, ADAPTIVE_REGIONS
    rois = [{"id":key,"inspectable":"yes"} for key in ADAPTIVE_REGIONS]
    sides = {"back":{"quality":{"sharpness_var":40,"perspective_skew":0},
                     "completeness":{"rois":rois}}}
    evidence = {("back",role):{"usable":True} for role in ("primary","light1")}
    assert not adaptive_gaps(sides,evidence)
    rois[0]["outline_only"] = True
    rois.pop()
    assert adaptive_gaps(sides,evidence)==["back corner tl","back artwork relief"]


def test_snapshot_requires_same_browser_and_account(tmp_path):
    from tests.test_paywall import make_app, client, signup, jpg
    app, _ = make_app(tmp_path)
    c, other = client(app), client(app)
    path = "/api/smart/draft"
    image = jpg()
    def save():
        response = c.post(path,files={"front_full":("manual",image,"image/jpeg")})
        assert response.status_code == 200
        return {"X-Capture-Key":response.json()["key"]}
    first=save()
    second=save()
    assert c.get(path,headers=first).status_code==404
    assert other.get(path,headers=second).status_code==404
    assert other.delete(path,headers=second).status_code==404
    assert image in c.get(path,headers=second).content
    assert c.get("/api/me").json()["free_available"]
    signup(c)
    assert c.get(path,headers=second).status_code==404
    third=save()
    assert c.delete(path,headers=third).status_code==200
    assert c.get(path,headers=third).status_code==404
    assert c.post(path,files={"front_full":("fake.jpg",b"bad","image/jpeg")}).status_code==400


def test_snapshot_expiration(monkeypatch):
    from gradeforge import capture_drafts as d
    state=d.Snapshots()
    monkeypatch.setattr(d,"monotonic",lambda:1)
    key=state.save("owner",[("front_full","manual",b"test")])
    monkeypatch.setattr(d,"monotonic",lambda:1+d.TTL)
    import pytest
    with pytest.raises(d.HTTPException):
        state.read("owner",key)
    state.expire(key)
    assert not state.entries
