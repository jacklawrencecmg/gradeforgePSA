from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from gradeforge.cv.precision import geometry, texture, EXTRA, measure, TEXTURE
from gradeforge.precision import fuse, registry


def test_optical_controls():
    rng=np.random.default_rng(17)
    x=rng.integers(35,220,(128,192),dtype=np.uint8)
    image=np.stack([np.roll(x,-1,1),x,np.roll(x,2,1)],axis=2)
    mask=np.ones_like(x,bool)
    raw=texture(image,mask)
    assert set(raw)==set(TEXTURE)
    assert raw["red_green_edge_shift"]==2 and raw["blue_green_edge_shift"]==-1
    blur=texture(cv2.GaussianBlur(image,(13,13),2),mask)
    for k in ("pair_contrast","ridge_response_p95","haar_detail_mad"):
        assert raw[k]>blur[k]
    assert not texture(image,~mask)
    assert not texture(image*0,mask)
    assert "pair_correlation" not in texture(np.full_like(image,120),mask)
    assert {r["id"] for r in registry()}==set(EXTRA)
    row={}
    measure(row,TEXTURE,texture,image,mask)
    assert all(x["status"]=="measured" for x in row["diagnostics"].values())


def test_projection_and_unmeasurable_centering():
    det=SimpleNamespace(quad=[[0,0],[50,0],[50,100],[0,100]])
    g=geometry(det,{"measurable":False},[100,200])
    assert g["card_frame_fraction"]==.25
    assert g["max_angle_error"]==0 and g["opposite_width_ratio"]==1
    assert "border_top" not in g


def test_only_matching_distinct_registered_same_side_signals():
    def view(role,dx=0,**kw):
        return dict(role=role, usable=True,side="front",resolution=[100,100],
                    quality_index=.9,sha256=role,
                    view_to_card=[[1,0,dx],[0,1,0],[0,0,1]],
                    local_inspection={"candidates":[dict(box_normalized=[.2-dx/100,.2,.1,.1],
                        response=.6,kind="dark",linear_shape=True)]},**kw)
    rows=[view("primary"),view("macro1",10),view("light1",-2),view("light2",duplicate_of="primary"),
          dict(view("other"),side="back"),dict(view("wrong"),usable=False),dict(view("copy"),sha256="primary")]
    g,=fuse("front",rows)
    assert set(g["views"])=={"primary","macro1","light1"}
    assert g["views"]["macro1"]["source_box_px"]==[10,20,10,10]
    assert g["grade_effect"] is None
    assert not fuse("back",rows)


def test_surface_maps_and_holes():
    from gradeforge.surface_research import solve_surface, LIGHTS
    valid=np.ones((64,48),bool)
    valid[30,30]=False
    values=np.broadcast_to(LIGHTS[:,2,None,None]*.6,(4,64,48))
    maps=solve_surface(values,valid)["maps"]
    assert maps["normals"][2][0][0]==1
    assert maps["diffuse_response"][30][30] is None
    assert maps["curvature"][30][31] is None
    assert abs(maps["curvature"][10][10])<1e-5


def test_advisory_profile_selection():
    from gradeforge.intelligence.profiles import select_profiles
    assert {"Wave","Mosaic"} <= set(select_profiles(dict(product="Mosaic",parallel="Blue Wave")))
    assert "Ball foil" in select_profiles(dict(pattern=["Poké Ball"]))
    assert "Metal" not in select_profiles(dict(autograph="Autograph"))


def test_safe_decoding_and_exif():
    from PIL import Image, ImageCms
    from io import BytesIO
    from gradeforge.cv.decode import decode
    original=Image.new("RGB",(100,200),"green")
    exif=Image.Exif()
    exif[274]=6
    stream=BytesIO()
    profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    original.save(stream,format="JPEG",exif=exif,icc_profile=profile)
    assert decode(stream.getvalue()).shape==(100,200,3)
    bad=BytesIO()
    Image.new("RGB",(17000,10)).save(bad,format="PNG")
    assert decode(bad.getvalue()) is None
    assert decode(b"not a photograph") is None


def test_bounded_parallel_macro_order(monkeypatch):
    from gradeforge.cv.pipeline import _macro_jobs
    from tests.synth import encode
    items=[encode(np.full((110,130,3),i,dtype=np.uint8)) for i in range(5)]
    for setting in ("0","1"):
        monkeypatch.setenv("GRADEFORGE_PARALLEL_MACROS",setting)
        assert list(_macro_jobs(items,lambda i:i))==list(range(5))


def test_luminance_histogram_equivalence():
    from gradeforge.cv.view_analysis import _luminance_percentiles
    rng = np.random.default_rng(121)
    for n in (1, 2, 10, 251, 80000):
        pixels = rng.integers(0, 256, n, dtype=np.uint8)
        assert _luminance_percentiles(np.bincount(pixels, minlength=256)) == pytest.approx(
            np.percentile(pixels.astype(float), [10, 50, 90]))


def test_clipping_cannot_be_hidden_by_downsampling():
    image = np.full((768, 768, 3), 105, dtype=np.uint8)
    image[::2, ::2] = 255
    assert not texture(image, np.ones(image.shape[:2], bool))


def test_shared_finding_cannot_trigger_multiple_site_ceiling():
    from gradeforge.gem import _flaw_sites
    first = dict(group="corners", side="front", findings=["tip"], finding_states={"tip":"confirmed"})
    other = dict(first, group="edges")
    assert _flaw_sites([first, other], True) == 1
    assert _flaw_sites([first, dict(other, side="back")], False) == 2
    possible = dict(other, findings=["chip"], finding_states={"chip":"candidate"})
    assert _flaw_sites([first, possible], True) == 2
    assert _flaw_sites([first, possible], False) == 1


def test_fusion_uses_best_registered_anchor_and_rejects_ambiguous_overlap():
    def row(role, quality, xs):
        return dict(role=role, side="front", usable=True, sha256=role, quality_index=quality,
                    resolution=[100,100], view_to_card=[[1,0,0],[0,1,0],[0,0,1]],
                    local_inspection={"candidates":[dict(box_normalized=[x,.2,.2,.1],
                        response=.6,kind="dark",linear_shape=False) for x in xs]})
    best = row("macro1", .96, [.2,.34])
    ambiguous = row("primary", .8, [.27])
    unrelated = dict(row("macro2", .99, [.2]), region_verified=False)
    assert not fuse("front", [ambiguous, unrelated, best])
    matched, = fuse("front", [ambiguous, unrelated, row("light1", .7, [.2]), best])
    assert matched["best_view"] == "macro1"
    assert set(matched["views"]) == {"macro1","light1"}
    assert matched["grade_effect"] is None


def test_alternative_regions_only_distinct_verified_measurements():
    from gradeforge.precision import alternative_regions
    def row(role, digest, quality, **overrides):
        return dict(dict(side="front", role=role, sha256=digest, usable=True,
                         region_verified=True, view_to_card=[[1,0,0],[0,1,0],[0,0,1]],
                         quality_index=quality, checks={"surface_spot":{"status":"evaluated","value":0},
                         "surface_stain":{"status":"failed","value":0}}), **overrides)
    rows = [row("primary","a",.7), row("macro1","b",.9),
            row("macro2","b",.95), row("macro3","c",1.,region_verified=False),
            row("macro4","d",1.,duplicate_of="primary"), row("macro5","e",1.,usable=False)]
    evidence = alternative_regions(rows)
    assert list(evidence) == ["front:surface_spot"]
    assert [x["role"] for x in evidence["front:surface_spot"]] == ["macro1","primary"]
    assert all(x["value"] == 0 for x in evidence["front:surface_spot"])


def test_uncertainty_aware_physical_observations():
    from gradeforge.precision import reconcile_physical_observations
    def obs(digest, box, **changes):
        row=dict(sha256=digest,side="front",shape="linear",box_px=box,
                 registration_verified=True,registration_error_px=.5,
                 transform=[[1,0,0],[0,1,0],[0,0,1]])
        row.update(changes)
        return row
    a=obs("a",[10,10,100,20])
    b=obs("b",[11,10,100,20])
    result=reconcile_physical_observations([a,b])
    assert len(result["groups"])==1
    assert len(result["groups"][0]["observations"])==2
    # Two overlapping genuine sites in one photograph must remain distinct.
    c=obs("a",[25,10,100,20])
    result=reconcile_physical_observations([a,c,b])
    assert len(result["groups"])==3 and len(result["ambiguous"])==1
    assert result["ambiguous"][0]["possible_sites"]==[1,2]
    for other in (obs("b",[11,10,100,20],shape="spot"),
                  obs("b",[11,10,100,20],side="back"),
                  obs("b",[11,10,100,20],registration_error_px=20)):
        assert len(reconcile_physical_observations([a,other])["groups"])==2
    for other in (obs("b",[11,10,100,20],registration_verified=False),
                  obs("b",[11,10,100,20],registration_error_px=float("nan")),
                  obs("b",[11,10,100,20],transform=[[0,0,0]]*3)):
        assert len(reconcile_physical_observations([a,other])["excluded"])==1
    assert result["grade_effect"] is None


def test_registered_condition_projection_and_provenance():
    from gradeforge.precision import reconcile_registered_condition
    def row(role,digest,box,transform):
        return dict(side="front",role=role,sha256=digest,usable=True,view_to_card=transform,
                    independent_condition={"candidates":[dict(category="surface_linear_mark",
                    classification="physical_probable_relief",box=box)]})
    a=row("primary","a",[100,100,100,20],[[1,0,0],[0,1,0],[0,0,1]])
    b=row("light1","b",[80,100,100,20],[[1,0,20],[0,1,0],[0,0,1]])
    # Independent landmarks surround the projected candidate center (150, 110).
    b["landmark_validation"] = dict(verified=True, landmarks=[
        dict(point=[130,90],error_px=.4), dict(point=[170,90],error_px=.4),
        dict(point=[130,130],error_px=.4), dict(point=[170,130],error_px=.4)])
    reg=dict(role="light1",sha256="b",ok=True,residual_shift_px=.5)
    out=reconcile_registered_condition("front",[a,b],[reg])
    assert len(out["groups"])==1
    assert len(out["groups"][0]["observations"])==2
    assert out["groups"][0]["observations"][1]["box_px"]==[100,100,100,20]
    for invalid in ({}, dict(verified=False, landmarks=b["landmark_validation"]["landmarks"]),
                    dict(verified=True, landmarks=b["landmark_validation"]["landmarks"][:3]),
                    dict(verified=True, landmarks=[
                        dict(point=[x,y],error_px=.4) for x,y in
                        ((180,90),(190,90),(180,130),(190,130))])):
        rejected = reconcile_registered_condition("front",[a,dict(b,landmark_validation=invalid)],[reg])
        assert len(rejected["groups"][0]["observations"])==1
    for bad in (dict(reg,sha256="other"),dict(reg,ok=False),dict(reg,residual_shift_px=None)):
        out=reconcile_registered_condition("front",[a,b],[bad])
        assert len(out["groups"][0]["observations"])==1


def test_live_analysis_reconciliation_contract():
    from gradeforge.analyze import analyze_card
    from gradeforge.smart_capture import inputs_for
    from tests.synth import comprehensive_photos
    photos=comprehensive_photos()
    f,l,m=inputs_for(photos,"front")
    b,bl,bm=inputs_for(photos,"back")
    result,_=analyze_card(f,b,l,bl,m,bm,submission={"mode":"comprehensive"})
    for side in ("front","back"):
        assert result[side]["ok"]
        record=result[side]["physical_reconciliation"]
        assert record["grade_effect"] is None
        if record["ambiguous"]:
            assert result["gem"]["most_likely"]["grade"] is None
        for group in record["groups"]:
            assert len({o["sha256"] for o in group["observations"]})==len(group["observations"])
