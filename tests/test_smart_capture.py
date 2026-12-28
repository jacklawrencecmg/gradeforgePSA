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


def test_perimeter_reuse_rechecks_lighting_and_isolates_sessions(client):
    from fastapi.testclient import TestClient
    photos = comprehensive_photos()
    def inspect(session, *keys):
        response = session.post("/api/smart/check", files={
            k:(k+".jpg",photos[k],"image/jpeg") for k in ("front_full",*keys)})
        assert response.status_code == 200
        return response.json()
    assert not inspect(client)["reused"]
    assert inspect(client,"front_corner_tl")["reused"] == 2
    assert not inspect(TestClient(client.app))["reused"]
    assert not inspect(client,"angled_1")["reused"]
    assert inspect(client,"angled_1","front_edge_top")["reused"] == 2


def test_construction_aware_advice_and_unusable_region_replacement():
    data = dict(ok=True, quality=dict(sharpness_var=80, card_width_px=1300,
                perspective_skew=.01, sufficient_for=dict(centering=False)),
                surface={"glare":{"clipped_fraction":.1}}, findings=[{"target":"edge_top"}],
                completeness={"rois":[]})
    def guide(profile):
        return advise("front",data,[],[profile])
    assert "raised texture" in guide("Textured foil")["suggestions"][0]["message"]
    assert "transparent" in guide("Acetate")["suggestions"][0]["message"]
    assert "reference" in guide("Borderless")["limitations"][0]
    assert "layers" in guide("Thick cardstock")["suggestions"][0]["message"]
    data["registration"]={"macros":[{"slot":"edge_top","registered":True,"slot_valid":False}]}
    result=advise("front", data, ["front_edge_top"], ["Thick cardstock"])
    assert "Retake" in result["suggestions"][0]["message"]
    assert not result["ready"]["edges"]


def test_centering_reuse_requires_identical_pixels_and_scope():
    import numpy as np
    from gradeforge.cv.reuse import centering
    calls = []

    def detector(frame):
        calls.append(1)
        return {"measurable": bool(frame.any()), "lr_split": [48, 52]}

    frame = np.ones((32, 25, 3), np.uint8)
    result, hit = centering("a", "front", frame, detector)
    assert not hit
    result["lr_split"].clear()
    result, hit = centering("a", "front", frame.copy(), detector)
    assert hit and result["lr_split"] == [48, 52]
    assert not centering("b", "front", frame, detector)[1]
    assert not centering("a", "back", frame, detector)[1]
    frame[0, 0] = 2
    assert not centering("a", "front", frame, detector)[1]
    frame.fill(0)
    for _ in range(2):
        assert not centering("a", "front", frame, detector)[1]
    assert len(calls) == 6


def test_surface_reuse_isolated_by_registration_pixels_and_validity():
    from types import SimpleNamespace
    import numpy as np
    from gradeforge.cv.reuse import differential

    pixels = np.zeros((5, 5, 3), np.uint8)
    excluded = np.zeros((5, 5), np.uint8)
    stack = SimpleNamespace(valid=[excluded.copy()], roles=["primary", "light1"], reg=[{}])

    def inspect(ctx, stack, side, taken, evaluated):
        evaluated.add("surface_relief_line")
        return []

    def run(key="session"):
        return differential(key, [pixels], SimpleNamespace(ppm=12), stack,
                            "front", excluded, inspect)

    assert not run()[1]
    assert run() == (([], {"surface_relief_line"}), True)
    assert not run("other")[1]
    for array in (pixels, excluded, stack.valid[0]):
        array[0, 0] = 1
        assert not run()[1]
        assert run()[1]
    stack.reg[0]["residual_shift_px"] = 1
    assert not run()[1]
    assert not run(None)[1]


def test_pixel_reuse_rebuilds_view_metadata_and_invalidates_dependencies(monkeypatch):
    import numpy as np
    from gradeforge.cv import pipeline

    pixels = np.zeros((64, 64, 3), np.uint8)
    mask = np.full((64, 64), 255, np.uint8)
    quad = np.zeros((4, 2), np.float32)
    calls = []
    def detector(row, image, **kwargs):
        calls.append(1)
        row["status"] = "evaluated"
        row["local_inspection"] = {"measurements": {"test": 1}}
    monkeypatch.setattr(pipeline, "inspect_pixels", detector)
    monkeypatch.setattr(pipeline, "inspect_models", lambda *a: None)

    def run(scope="first", name="one.jpg", scale=10):
        return pipeline._view(b"pixels", "front", "primary", pixels, name=name,
                              mask=mask, quad=quad, ppm=scale, reuse_scope=scope)

    first = run()
    first["local_inspection"]["measurements"].clear()
    second = run(name="two.jpg")
    assert second["pixel_inspection_reused"] and second["name"] == "two.jpg"
    assert second["local_inspection"]["measurements"] == {"test": 1}
    assert len(calls) == 1
    for array in (mask, pixels, quad):
        array[0, 0] = 1
        assert not run().get("pixel_inspection_reused")
    assert not run(scale=11).get("pixel_inspection_reused")
    assert not run(scope="other").get("pixel_inspection_reused")

    def failed(row, image, **kwargs):
        row["status"] = "evaluated"
        row["checks"]["width_px"] = {"status": "failed"}
    monkeypatch.setattr(pipeline, "inspect_pixels", failed)
    for _ in range(2):
        assert not run().get("pixel_inspection_reused")


def test_front_preflight_reuses_rectification_without_a_grade(client, monkeypatch):
    from gradeforge.intelligence import identify
    photo = comprehensive_photos()["front_full"]
    files = {"photo": ("card.jpg", photo, "image/jpeg")}
    reads = []

    def read(rect):
        reads.append(rect.shape)
        return {"status":"evaluated","recognized_lines":["2024 Topps Chrome #1 Shohei Ohtani Base"]}

    monkeypatch.setattr(identify, "read_rect", read)
    regular = client.post("/api/photo/capture-check", data={"slot":"front_full"}, files=files).json()
    assert "scan" not in regular and not reads
    smart = client.post("/api/photo/capture-check", data={"slot":"front_full","scan":"1"}, files=files).json()
    assert smart["accepted"] == regular["accepted"]
    assert len(reads)==1 and "Shohei Ohtani" in smart["scan"]["choices"][0]
    assert "grade" not in smart and "recognized_lines" not in smart["scan"]
    assert not client.get("/api/history").json()["items"]


def _director_result():
    return dict(
        ok=True,
        detection={"rectangularity": .98},
        quality=dict(sharpness_var=70, card_width_px=1200, perspective_skew=.01,
                     sufficient_for={"centering":True}),
        centering={"measurable":True},
        surface={"glare":{"clipped_fraction":0}, "ring":{"assessed":True},
                 "artwork_relief_assessed":True},
        registration={"lighting_stack":{"diversity_ok":True,
                                        "illumination":{"light1":{"directional":True}}}},
        completeness={"rois":[{"id":key, "inspectable":"yes"} for key in (
            "corner_tl","corner_tr","corner_bl","corner_br","edge_left","edge_right",
            "edge_top","edge_bottom","artwork_relief","border_surface")]},
        findings=[],
        view_analysis=[{"role":"primary","decoded":True,"usable":True,
                        "region_verified":True,"status":"evaluated"}])


def test_skip_wrong_slot_retake_when_requested_region_already_measured():
    result = _director_result()
    result["registration"]["macros"] = [{"slot":"corner_tl","registered":False}]
    result["view_analysis"].append({"slot":"corner_tl","role":"macro1","suggested_slot":"corner_br",
                                    "decoded":True,"usable":False})
    advice = advise("front",result,{"front_full","front_corner_tl","angled_1"},[])
    assert not advice["suggestions"]
    assert "front_corner_tl" in advice["photo_warnings"]
    assert advice["ready"]["corners"]
    result["completeness"]["rois"][0]["inspectable"] = "no"
    advice = advise("front",result,{"front_full","front_corner_tl","angled_1"},[])
    assert [s["slot"] for s in advice["suggestions"]] == ["front_corner_tl"]
    assert not advice["ready"]["corners"]


def test_differential_replacement_preserves_valid_direction_and_maps_actual_slot():
    result = _director_result()
    result["surface"]["artwork_relief_assessed"] = False
    result["completeness"]["rois"][-2]["inspectable"] = "no"
    result["registration"]["lighting"] = [{"ok":True}, {"ok":True}]
    result["registration"]["lighting_stack"]["illumination"] = {
        "light1":{"directional":False,"exposure_only":True},
        "light2":{"directional":True,"direction":"right"}}
    result["view_analysis"].append({"role":"light1","usable":False,"duplicate_of":"primary"})
    advice = advise("front",result,{"front_full","angled_1","angled_2"},[])
    assert [s["slot"] for s in advice["suggestions"]] == ["angled_1"]
    assert "Duplicate" in advice["photo_warnings"]["angled_1"]
    assert not advice["ready"]["surface"]


def test_director_suggests_one_primary_correction_for_obscured_regions():
    result = _director_result()
    result["surface"]["glare"] = {"clipped_fraction":.12,"border_overexposed":True}
    for region in result["completeness"]["rois"][:3]:
        region["inspectable"] = "partial"
    advice = advise("back",result,{"back_full","back_light_1"},[])
    assert [s["slot"] for s in advice["suggestions"]] == ["back_full"]
    assert "glare" in advice["suggestions"][0]["message"]
    assert not advice["ready"]["surface"]
    assert not advice["ready"]["corners"]


def test_director_reports_outline_scope_and_never_counts_unverified_primary():
    result = _director_result()
    advice = advise("front",result,{"front_full","angled_1"},[])
    assert advice["structure"] == "visible_outline_only"
    for mutation in ({"duplicate_of":"back_full"}, {"region_verified":False}, {"usable":False}):
        item = _director_result()
        item["view_analysis"][0].update(mutation)
        advice = advise("front",item,{"front_full","angled_1"},[])
        assert advice["structure"] == "unavailable"
        assert not any(advice["ready"].values())
        assert advice["suggestions"][0]["slot"] == "front_full"


def test_director_recovered_macro_exhausts_light_request_without_relabeling():
    result = _director_result()
    result["registration"]["lighting_stack"]["illumination"] = {"macro1":{"directional":True}}
    result["registration"]["lighting"] = [{"role":"macro1","ok":True,"source":"registered_interior"}]
    advice = advise("back",result,{"back_full","back_closeup"},[])
    assert not advice["suggestions"]
    assert advice["ready"]["surface"]
    result["registration"]["lighting_stack"]["diversity_ok"] = False
    advice = advise("back",result,{"back_full","back_closeup"},[])
    assert not advice["ready"]["surface"]
    assert advice["suggestions"][0]["slot"] == "back_light_1"


def test_director_does_not_prescribe_retake_for_interrupted_detectors():
    result = _director_result()
    result["view_analysis"][0]["detector_failures"] = [
        {"component":"corners"}, {"component":"multi_light"}]
    result["surface"]["artwork_relief_assessed"] = False
    for region in result["completeness"]["rois"][:4]:
        region["inspectable"] = "no"
    advice = advise("front",result,{"front_full","angled_1"},[])
    assert not advice["suggestions"]
    assert not advice["ready"]["corners"] and not advice["ready"]["surface"]
    assert advice["ready"]["edges"] and advice["ready"]["centering"]
    assert any("interrupted" in message for message in advice["limitations"])
