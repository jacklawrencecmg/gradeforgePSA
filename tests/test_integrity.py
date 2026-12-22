"""Synthetic fault injection. No customer photographs or professional labels."""
import pytest
from gradeforge.analyze import analyze_card
from gradeforge.cv import pipeline
from gradeforge.integrity import reconcile
from tests import synth


def test_inventory_rejects_missing_and_changed_bytes():
    with pytest.raises(ValueError):
        reconcile({"front": (b"original", [], [])}, [])
    with pytest.raises(ValueError):
        reconcile({"front": (b"original", [], [])}, [
            dict(side="front", role="primary", sha256="wrong")])


def test_interrupted_border_keeps_independent_evidence(monkeypatch):
    def fail(*args):
        raise RuntimeError("private diagnostic")
    monkeypatch.setattr(pipeline, "measure_centering", fail)
    data = synth.encode(synth.photograph(*synth.make_card()))
    result, _ = analyze_card(data, None)
    view = result["photo_analysis"]["photos"][0]
    assert view["checks"]["centering_horizontal"]["status"] == "failed"
    assert result["front"]["wear"]["edges"]
    assert not result["analysis_confidence"]["projection_supported"]
    assert result["integrity"]["outcome"] not in ("complete", "complete_with_limitations")
    assert "private diagnostic" not in str(result)


def test_surface_failure_preserves_centering(monkeypatch):
    def fail(*args):
        raise RuntimeError()
    monkeypatch.setattr(pipeline.surf, "detect_ring", fail)
    result, _ = analyze_card(synth.encode(synth.photograph(*synth.make_card())), None)
    view = result["photo_analysis"]["photos"][0]
    assert view["checks"]["surface_stain"]["status"] == "failed"
    assert view["checks"]["centering_horizontal"]["status"] == "evaluated"
    assert not result["front"]["surface"]["ring"]["assessed"]


def test_second_angle_cannot_replace_required_first():
    photos = synth.comprehensive_photos()
    result, _ = analyze_card(photos["front_full"], None, [photos["angled_2"]],
                             submission={"second_only": True})
    row = result["photo_analysis"]["photos"][1]
    assert row["container"] == "angled_2" and not row["required"]
    assert not result["analysis_confidence"]["required_photos"][-1]["usable"]


@pytest.mark.parametrize("group", ["corners", "edges"])
def test_perimeter_failure_is_not_a_negative_result(monkeypatch, group):
    def fail(*args):
        raise RuntimeError("sensitive")
    monkeypatch.setattr(pipeline, "analyze_"+group, fail)
    result, _ = analyze_card(synth.encode(synth.photograph(*synth.make_card())), None)
    view = result["photo_analysis"]["photos"][0]
    assert view["region_execution"][group]["status"] == "failed"
    assert result["front"]["wear"]["edges" if group == "corners" else "corners"]
    assert all(f["execution_status"] != "evaluated" for f in result["analysis_confidence"]["features"]
               if f["category"] == group)
    assert not result["analysis_confidence"]["projection_supported"]


def test_retry_without_failed_lighting(monkeypatch):
    original = pipeline.analyze_edges
    def primary_only(ctx, side, lights, *args):
        if lights:
            raise RuntimeError()
        return original(ctx, side, lights, *args)
    monkeypatch.setattr(pipeline, "analyze_edges", primary_only)
    photos = synth.comprehensive_photos()
    result, _ = analyze_card(photos["front_full"], None, [photos["angled_1"]])
    assert result["integrity"]["recovered"] == 1
    assert result["front"]["wear"]["edges"]
    assert all(r["inspectable"] != "yes" for r in result["front"]["completeness"]["rois"]
               if r["id"].startswith("edge_"))


def test_recover_camera_frame_bleed_without_inventing_an_outline(monkeypatch):
    import cv2
    import numpy as np
    from gradeforge.cv import detect

    image = np.full((820, 600, 3), (58, 74, 96), np.uint8)
    cv2.rectangle(image, (22, 18), (578, 800), (195, 182, 168), -1)
    # Force the initial segmentation to include the whole camera frame.
    monkeypatch.setattr(detect, "_foreground", lambda img: np.full(img.shape[:2], 255, np.uint8))
    card = detect.detect_card(image)
    assert card.ok and card.recovered
    assert abs(card.card_width_px - 556) < 4
    assert not detect.detect_card(np.full_like(image, 90)).ok


def test_invalid_inventory_rejected_before_analysis(client):
    files = {"front": ("test.jpg", b"test", "image/jpeg")}
    assert client.post("/api/analyze", files=files,
                       data={"capture_inventory": '{"back_full":"library"}'}).status_code == 400
    files["shot__front__unknown"] = ("extra.jpg", b"test", "image/jpeg")
    assert client.post("/api/analyze", files=files).status_code == 400


def test_pending_attempt_excludes_another_worker(tmp_path):
    from gradeforge.storage import Store
    first, second = Store(tmp_path), Store(tmp_path)
    assert first.claim_attempt("key", "same") is None
    assert second.claim_attempt("key", "same") is False
    first.release_attempt("key")
    assert second.claim_attempt("key", "same") is None


def test_repeated_inventory_row_rejected():
    from gradeforge.cv.prep import sha256
    row = dict(side="front", role="primary", sha256=sha256(b"original"))
    with pytest.raises(ValueError, match="Unexpected or repeated"):
        reconcile({"front": (b"original", [], [])}, [dict(row), dict(row)])


@pytest.mark.parametrize("fault", ["ambiguous", "duplicate", "undecodable"])
def test_invalid_required_evidence_blocks_projection(fault):
    from gradeforge.integrity import verify, CORE
    row = dict(side="front", role="primary", decoded=True, required=True,
               container="front_full", status="evaluated")
    source = dict(side="front", role="primary", usable=True)
    evidence = [source]
    if fault == "ambiguous":
        evidence.append(dict(source))
    elif fault == "duplicate":
        row["duplicate_of"] = "back_full"
    else:
        row["decoded"] = False
    result = dict(analysis_confidence=dict(
        photo_evidence=evidence, projection_supported=True,
        grading_status="projected", assessed_sides=["front", "back"],
        features=[dict(side=side, category=group, execution_status="evaluated",
                       assessment_scope="evaluated")
                  for side in ("front", "back") for group in CORE]),
        photo_analysis=dict(photos=[row], photo_count=1,
                            counts=dict(failed=0, unable_to_assess=0)))
    verify(result)
    assert not row["verified_evidence"]
    assert not result["analysis_confidence"]["projection_supported"]
    assert result["integrity"]["outcome"] == "partial"
    assert result["integrity"]["retake"] == "front_full"


@pytest.mark.parametrize("grade,status,available", [(None,"partial",False), (None,"projected",False), (8,"projected",True)])
def test_evidence_readiness_is_not_grade_availability(grade, status, available):
    from gradeforge.integrity import verify, CORE
    result = dict(gem=dict(most_likely=dict(grade=grade, note="Review unresolved candidate")),
        analysis_confidence=dict(photo_evidence=[], projection_supported=True,
            grading_status=status, assessed_sides=["front","back"],
            features=[dict(side=side, category=group, execution_status="evaluated",
                           assessment_scope="evaluated")
                      for side in ("front","back") for group in CORE]),
        photo_analysis=dict(photos=[], photo_count=0, counts=dict(failed=0, unable_to_assess=0)))
    verify(result)
    confidence = result["analysis_confidence"]
    assert confidence["projection_supported"]
    assert confidence["grade_available"] is available
    assert confidence["grade_unavailable_reason"] == (None if available else "Review unresolved candidate")
    assert confidence["grading_status"] == ("projected" if available else "partial")
    assert result["integrity"]["outcome"] == ("complete" if available else "partial")


def test_abstention_requests_targeted_evidence(monkeypatch):
    from gradeforge.integrity import verify, CORE
    from gradeforge.plain import plain_summary
    from gradeforge import smart_capture
    monkeypatch.setattr(smart_capture, "advise", lambda side, *args: {
        "suggestions": [dict(slot="back_light_1", priority=90, message="Move the light sideways")] if side == "back" else []})
    features = [dict(side=s, category=g, execution_status="evaluated", assessment_scope="evaluated")
                for s in ("front","back") for g in CORE]
    features.append(dict(side="back", category="surface", id="scratch", execution_status="insufficient_evidence",
                         assessment_scope="partial"))
    result = dict(requested_mode="smart", gem=dict(most_likely=dict(grade=None, note="Review surface evidence")),
        analysis_confidence=dict(photo_evidence=[], projection_supported=True, grading_status="partial",
                                 assessed_sides=["front","back"], features=features),
        photo_analysis=dict(photos=[], photo_count=0, counts=dict(failed=0, unable_to_assess=0)))
    verify(result)
    assert result["integrity"]["missing_core"] == []
    assert result["integrity"]["unresolved_count"] == 1
    assert result["integrity"]["unresolved_features"][0]["feature"] == "scratch"
    assert result["integrity"]["next_photo"]["slot"] == "back_light_1"
    report = plain_summary(result)
    assert report["most_likely_grade"] is None
    assert "Review surface evidence" in report["grade_line"]
    assert report["next_steps"][0]["where_to_upload"] == ["back_light_1"]


@pytest.mark.parametrize("failed", ["corners", "edges", "border_surface"])
def test_independent_full_view_isolates_detector_failure(monkeypatch, failed):
    import numpy as np
    from types import SimpleNamespace
    calls = []
    def detector(name, value):
        def run(*args):
            calls.append(name)
            if name == failed:
                raise RuntimeError("private diagnostic")
            return value
        return run
    monkeypatch.setattr(pipeline, "make_ctx", lambda *args: None)
    monkeypatch.setattr(pipeline, "analyze_corners", detector("corners", ([], [], {})))
    monkeypatch.setattr(pipeline, "analyze_edges", detector("edges", ([], [])))
    monkeypatch.setattr(pipeline.surf, "build_ring", lambda *args: np.ones((8,8), np.uint8))
    monkeypatch.setattr(pipeline, "build_stack", lambda *args: None)
    monkeypatch.setattr(pipeline.surf, "_ring_resid", lambda *args: None)
    monkeypatch.setattr(pipeline.surf, "detect_ring", detector("border_surface", ([], [])))
    row = dict(requests=[], checks={})
    monkeypatch.setattr(pipeline, "record", lambda row, key, value: row["checks"].update({key: value}))
    pipeline._independent_full_view(row, np.zeros((8,8,3), np.uint8),
        np.ones((8,8), np.uint8), dict(measurable=True),
        dict(sharpness_var=30, sufficient_for=dict(corners=True, edges=True, ring_surface=True)),
        SimpleNamespace(card_width_px=1200), "front", 10)
    assert calls == ["corners", "edges", "border_surface"]
    assert row["independent_execution"][failed] == "failed"
    assert all(row["independent_execution"][k] == "evaluated" for k in calls if k != failed)
    assert "private diagnostic" not in str(row)
    if failed == "border_surface":
        assert "surface_linear_mark" not in row["checks"]


def test_ceiling_is_not_prediction():
    from gradeforge.plain import plain_summary
    report = plain_summary(dict(gem=dict(grade_ceiling=dict(optimistic=10, conservative=9),
        most_likely=dict(grade=None)), analysis_confidence=dict(projection_supported=True,
        grade_available=False, grade_unavailable_reason="Unvalidated prediction")))
    assert report["grade_result_kind"] == "ceiling_only"
    assert report["most_likely_grade"] is None
    assert "upper bound" in report["grade_line"]
    assert "PSA 9" in report["grade_line"]


def test_comprehensive_reverse_surface_followup():
    from gradeforge.integrity import verify, CORE
    features = [dict(side=s, category=g, execution_status="evaluated", assessment_scope="evaluated")
                for s in ("front","back") for g in CORE if (s,g) != ("back","surface")]
    features.append(dict(side="back", category="surface", id="back_dents",
                         execution_status="unable_to_assess", assessment_scope="unable_to_assess"))
    result = dict(requested_mode="comprehensive", gem=dict(most_likely=dict(grade=None)),
        analysis_confidence=dict(photo_evidence=[], projection_supported=True, grading_status="partial",
                                 assessed_sides=["front","back"], features=features),
        photo_analysis=dict(photos=[], photo_count=0, counts=dict(failed=0, unable_to_assess=0)))
    verify(result)
    assert result["integrity"]["next_photo"]["slot"] == "back_light_1"
    assert not result["analysis_confidence"]["grade_available"]


@pytest.mark.parametrize("supported,available,expected", [
    (True, True, "prediction"), (True, False, "ceiling_only"),
    (False, False, "insufficient_evidence")])
def test_report_never_exposes_unavailable_prediction(supported, available, expected):
    from gradeforge.plain import plain_summary
    report = plain_summary(dict(gem=dict(grade_ceiling=dict(optimistic=9, conservative=8),
        most_likely=dict(grade=9)), analysis_confidence=dict(projection_supported=supported,
        grade_available=available, score=87, features_evaluated=20, features_total=22)))
    assert report["grade_result_kind"] == expected
    assert report["most_likely_grade"] == (9 if available else None)
    assert report["best_possible"] == (9 if supported else None)
    assert report["evidence_score"] == 87
    assert report["evaluated_characteristics"] == 20


def test_autonomous_surface_recovery_preserves_inventory(monkeypatch):
    from time import perf_counter
    photos = synth.comprehensive_photos()
    original = pipeline.surf.detect_ring
    attempts = []
    def fail_combined(ctx, ring, stack, side, resid):
        attempts.append(len(resid))
        if len(resid) > 1:
            raise RuntimeError("synthetic combined failure")
        return original(ctx, ring, stack, side, resid)
    monkeypatch.setattr(pipeline.surf, "detect_ring", fail_combined)
    start = perf_counter()
    result, _ = analyze_card(photos["front_full"], None, [photos["angled_1"]])
    elapsed = perf_counter() - start
    primary = result["front"]["view_analysis"][0]
    assert any(n > 1 for n in attempts)
    assert result["front"]["surface"]["ring"]["assessed"]
    assert any(x.get("status") == "recovered" for x in primary["autonomous_recovery"])
    assert result["processing"]["photos_received"] == 2
    assert not result["analysis_confidence"]["grade_available"]
    print(f"AUTONOMOUS_RECOVERY seconds={elapsed:.3f} attempts={attempts}")


def test_alternative_centering_recovery_and_conflict():
    from gradeforge.cv.pipeline import recover_centering
    def row(role, pct, uncertainty, **kw):
        return dict(dict(role=role, usable=True, view_to_card=[[1,0,0],[0,1,0],[0,0,1]],
                         landmark_validation=dict(verified=True),
                         alternative_centering=dict(measurable=True,worst_pct=pct,
                                                    uncertainty_pct=uncertainty)), **kw)
    quality = {"sufficient_for":{"centering":False}}
    primary = {"measurable":False}
    a = row("light1",55,2)
    b = row("macro1",56,1)
    assert recover_centering(primary,quality,[a,b])[1] == "macro1"
    assert recover_centering(primary,quality,[row("light1",55,1,landmark_validation={"verified":False})]) is None
    assert recover_centering(primary,quality,[dict(a,landmark_validation={})]) is None
    assert recover_centering(primary,quality,[a,row("macro2",65,1)]) is None
    assert recover_centering(primary,quality,[row("light1",55,1,duplicate_of="primary")]) is None
    assert recover_centering(primary,quality,[row("light1",55,1,usable=False)]) is None
    assert recover_centering(primary,quality,[row("light1",float("nan"),1)]) is None
    assert recover_centering({"measurable":True},{"sufficient_for":{"centering":True}},[a]) is None


@pytest.mark.parametrize("override,recovered", [
    ({}, True), ({"usable":False}, False), ({"duplicate_of":"primary"},False),
    ({"landmark_validation":{}},False), ({"landmark_validation":{"verified":False}},False),
    ({"slot":"corner_tr"},False), ({"corner_detail":{"location_verified":False,"image_angle_deg":90}},False)])
def test_corner_geometry_recovery_is_partial_only(override, recovered):
    from gradeforge.cv.pipeline import reconcile_perimeter_observations
    roi = dict(id="corner_tl",inspectable="no",reasons=[],requests=[])
    row = dict(dict(role="macro1",sha256="original",slot="corner_tl",usable=True,
                    view_to_card=[[1,0,0],[0,1,0],[0,0,1]],
                    landmark_validation=dict(verified=True),
                    corner_detail=dict(location_verified=True,image_angle_deg=89)), **override)
    result = reconcile_perimeter_observations([roi],[row])
    assert bool(result) == recovered
    assert roi["inspectable"] == ("partial" if recovered else "no")
    assert ("alternative_geometry" in roi) == recovered


@pytest.mark.parametrize("group,prefix,metric,region", [
    ("corners","corner_","radius_mm","tl"),
    ("edges","edge_","roughness_rms_mm","top")])
def test_perimeter_measurement_recovery(group,prefix,metric,region):
    from gradeforge.cv.pipeline import recover_perimeter_measurements
    def run(values):
        wear = {"corners":[], "edges":[]}
        wear[group] = [{"id":region,metric:None}]
        roi = dict(id=prefix+region,inspectable="no",reasons=[],requests=[])
        rows = [dict(role=f"macro{i}",sha256=str(i),usable=True,
                     view_to_card=[[1,0,0],[0,1,0],[0,0,1]],
                     landmark_validation=dict(verified=True),
                     independent_wear={group:[dict(id=region,status="measured",**{metric:v})]})
                for i,v in enumerate(values)]
        recovered = recover_perimeter_measurements(wear,[roi],rows)
        return wear[group][0],roi,recovered
    item,roi,recovered = run([.12,.12])
    assert item[metric] == .12 and roi["inspectable"] == "partial"
    assert len(item["measurement_sources"][metric]) == 2 and recovered
    item,roi,recovered = run([.12,.4])
    assert item[metric] is None and roi["inspectable"] == "no" and not recovered


def test_native_perimeter_samples_observed_pixels_only():
    import numpy as np
    from gradeforge.cv.local_inspection import native_perimeter_signals
    image = np.full((400,600,3),30,np.uint8)
    image[50:350,50:550] = 170
    transform = np.array([[1.,0.,-50.],[0.,1.,-50.],[0.,0.,1.]])
    signals = native_perimeter_signals(image,transform,"edge_top",(300,500))
    assert signals and signals[0]["samples"] >= 12
    assert signals[0]["grade_effect"] is None
    assert not native_perimeter_signals(np.full_like(image,100),transform,"edge_top",(300,500))
    assert not native_perimeter_signals(image,transform,"detail",(300,500))


def test_duplicate_defect_reconciliation_preserves_conflicts():
    from gradeforge.gem import reconcile_duplicate_findings, _finding_status
    from gradeforge.findings import new_finding
    def finding(fid, **overrides):
        f = new_finding("front","edge_notch","edge_top",[10,20,30,4],
                        {"length_mm":3},"moderate","physical_probable_albedo",
                        [],"test","candidate")
        f.update(id=fid, **overrides)
        return f
    a,b = finding("f001"),finding("f002")
    c = finding("f003",box=[11,20,30,4])
    d = finding("f004",classification="indeterminate_single_image")
    rows = [a,b,c,d]
    representatives, aliases = reconcile_duplicate_findings(rows)
    assert [f["id"] for f in representatives] == ["f001","f003","f004"]
    assert aliases == {"f001":["f002"]}
    assert len(rows) == 4 and all(f["status"] == "candidate" for f in rows)
    assert _finding_status([a,b])[:3] == _finding_status([a])[:3]


@pytest.mark.parametrize("cons,opt,gaps,chars,findings,expected", [
    (9,9,[],[],[],9), (8,8,[],[],[],8),
    (9,10,[],[],[],None), (10,10,[],[],[],None),
    (9,9,["back centering could not be measured"],[],[],None),
    (9,9,[],["front_corner_tl"],[],None),
    (9,9,[],[],["f001"],None)])
def test_numerical_grade_decision_evidence_gate(cons,opt,gaps,chars,findings,expected):
    from gradeforge.gem import numerical_grade_decision
    result,sufficient = numerical_grade_decision(cons,opt,gaps,chars,findings,None)
    assert result["grade"] == expected
    assert sufficient == (not (gaps or chars or findings))
    assert result["decision_blockers"]["missing_evidence"] == gaps
    assert result["decision_blockers"]["unresolved_characteristics"] == chars
    assert result["decision_blockers"]["unreviewed_findings"] == findings


@pytest.mark.parametrize("case,expected", [
    ("independent","corroborated_candidate"), ("duplicate","unresolved"),
    ("unregistered","unresolved"), ("no_diversity","unresolved"),
    ("invalid_region","unresolved"), ("resolution_limit","unresolved"),
    ("albedo","unresolved")])
def test_automatic_evidence_resolution(case,expected):
    from gradeforge.findings import resolve_automatic_evidence
    f = dict(category="surface_relief_line",classification="physical_probable_relief",
             status="candidate",review=None,resolvability={"at_resolution_limit":False},
             support={"per_image":[dict(role=r,valid=True,present=True,signed=v)
                       for r,v in [("primary",5),("light1",-5)]]})
    views = [dict(role="primary",usable=True,sha256="a"),
             dict(role="light1",usable=True,sha256="b",view_to_card=[[1,0,0],[0,1,0],[0,0,1]])]
    if case=="duplicate": views[1]["sha256"]="a"
    if case=="unregistered": views[1].pop("view_to_card")
    if case=="invalid_region": f["support"]["per_image"][1]["valid"]=False
    if case=="resolution_limit": f["resolvability"]["at_resolution_limit"]=True
    if case=="albedo": f["classification"]="physical_probable_albedo"
    result=resolve_automatic_evidence(f,views,{"diversity_ok":case!="no_diversity"})
    assert result["state"]==expected
    assert result["validated"] is False and result["grade_confirmation"] is False
    assert f["status"]=="candidate" and f["review"] is None
    if expected=="corroborated_candidate":
        assert {s["sha256"] for s in result["sources"]}=={"a","b"}


@pytest.mark.parametrize("case,expected", [
    ("same_characteristic",2),("overlap",1),("different_categories",1),
    ("different_sides",2),("candidate_excluded",1),("missing_geometry",1)])
def test_physical_flaw_site_count(case,expected):
    from gradeforge.gem import physical_flaw_sites
    a=dict(id="f001",side="front",box=[100,100,40,8],status="confirmed",
           classification="physical_probable_relief")
    b=dict(a,id="f002",box=[100,200,40,8])
    if case in ("overlap","different_categories","different_sides"):
        b["box"]=[102,100,40,8]
    if case=="different_sides": b.update(side="back",id="b001")
    if case=="candidate_excluded": b["status"]="candidate"
    if case=="missing_geometry": b["box"]=None
    chars=[dict(group="surface",side="front",findings=[a["id"],b["id"]],
                finding_states={a["id"]:a["status"],b["id"]:b["status"]})]
    if case=="different_categories":
        chars=[dict(group=g,side="front",findings=[f["id"]],
                    finding_states={f["id"]:f["status"]}) for g,f in zip(("surface","edges"),(a,b))]
    out=physical_flaw_sites(chars,False,[a,b])
    assert out["count"]==expected
    assert a["status"]=="confirmed"
    if case=="missing_geometry": assert out["unlocalized_findings"]==["f002"]


@pytest.mark.parametrize("scenario,expected", [
    ("duplicate",(1,1)),("distinct",(2,2)),("ambiguous",(2,1)),
    ("unverified",(2,1)),("candidate",(2,1))])
def test_reconciled_grade_site_bounds(scenario,expected):
    from gradeforge.gem import reconciled_flaw_bounds, numerical_grade_decision
    a=dict(id="f001",side="front",category="surface_linear_mark",
           box=[100,100,100,20],status="confirmed",classification="physical_probable_relief")
    b=dict(a,id="f002",box=[101,100,100,20])
    if scenario in ("distinct","candidate"):
        b["box"]=[100,300,100,20]
    if scenario=="candidate": b["status"]="candidate"
    def group(i,box):
        anchor=dict(side="front",shape="linear",box_px=box)
        return dict(id=i,anchor=anchor,observations=[dict(sha256="a"),dict(sha256="b")])
    groups=[group(1,a["box"])]
    if scenario in ("distinct","candidate"): groups.append(group(2,b["box"]))
    if scenario=="unverified": groups[0]["observations"].pop()
    reconciliation={"front":dict(groups=groups,ambiguous=[{}] if scenario=="ambiguous" else [])}
    chars=[dict(group="surface",findings=[a["id"],b["id"]],
                finding_states={a["id"]:a["status"],b["id"]:b["status"]})]
    conservative,optimistic=reconciled_flaw_bounds(chars,[a,b],reconciliation)
    assert (conservative["count"],optimistic["count"])==expected
    cons=8 if conservative["count"]>=2 else 9
    opt=8 if optimistic["count"]>=2 else 9
    outcome,_=numerical_grade_decision(cons,opt,[],[],[],None)
    assert outcome["grade"]==(cons if cons==opt else None)


@pytest.mark.parametrize("case,counts", [
    ("exact",(1,1)),("disjoint",(2,2)),("overlapping",(2,1)),
    ("different_side",(2,2)),("conflicting_measurement",(2,1))])
def test_unassociated_site_ceiling_regression(case,counts):
    from gradeforge.gem import reconciled_flaw_bounds, numerical_grade_decision
    a=dict(id="f001",side="front",category="surface_linear_mark",target="artwork",
           box=[100,100,100,20],status="confirmed",classification="physical_probable_relief",
           severity="minor",measurements={"length_mm":6.35})
    b=dict(a,id="f002")
    if case=="disjoint": b["box"]=[100,300,100,20]
    if case=="overlapping": b["box"]=[101,100,100,20]
    if case=="different_side": b.update(side="back",id="b001")
    if case=="conflicting_measurement": b["measurements"]={"length_mm":7.0}
    chars=[dict(group="surface",side=f["side"],findings=[f["id"]],
                finding_states={f["id"]:"confirmed"}) for f in (a,b)]
    c,o=reconciled_flaw_bounds(chars,[a,b],{})
    assert (c["count"],o["count"])==counts
    if case=="exact": assert c["unassociated_aliases"]=={"f001":["f002"]}
    cons,opt=(8 if n>=2 else 9 for n in counts)
    result,_=numerical_grade_decision(cons,opt,[],[],[],None)
    assert result["grade"]==(cons if cons==opt else None)
