"""Photographic end-to-end regression controls; synthetic, not PSA validation."""
import json
import cv2
import numpy as np
import pytest

from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for
from .synth import textured_side, photograph, encode, lit, CW, CH
from .benchmark_defect_localization import match_sites


def photographic_scene(case):
    card,mask=textured_side(17)
    back,bm=textured_side(117)
    lines=[((300,400),(550,400))]
    if case=="distinct":
        lines.append(((300,750),(550,750)))
    elif case=="overlapping":
        lines.append(((425,330),(425,470)))
    elif case in ("clean","print","glare"):
        lines=[]
    files={"back_full":encode(photograph(back,bm,scale=1.,seed=117))}
    for i,direction in enumerate((0,-1,1)):
        image=lit(card,ramp=(.14*direction,0))
        for p0,p1 in lines:
            image=lit(image,scratch=(p0,p1,65*direction,5))
        if case=="print":
            cv2.line(image,(300,400),(550,400),(35,35,35),5)
        if case=="glare" and i==2:
            image=lit(image,gloss=(425,400,130,70,100))
        if case=="registration" and i==2:
            image=cv2.warpAffine(image,np.float32([[1,0,30],[0,1,15]]),
                                 (image.shape[1],image.shape[0]))
        files[("front_full","angled_1","angled_2")[i]]=encode(
            photograph(image,mask,scale=1.,angle=2+direction,seed=17+i))
    if case=="duplicate":
        files["angled_2"]=files["angled_1"]
    return files,lines


def run_scene(case):
    files,lines=photographic_scene(case)
    f,l,m=inputs_for(files,"front")
    b,bl,bm=inputs_for(files,"back")
    result,_=analyze_card(f,b,l,bl,m,bm,submission={"mode":"smart"})
    return result,lines


@pytest.fixture(scope="module")
def reports():
    return {case:run_scene(case) for case in
            ("clean","single","duplicate","distinct","overlapping","registration","print","glare")}


@pytest.mark.parametrize("case",["clean","single","duplicate","distinct","overlapping","registration"])
def test_photographic_grade_ceiling_contract(reports,case):
    result,truth=reports[case]
    assert result["front"]["ok"] and result["back"]["ok"]
    for side in ("front", "back"):
        primary = next(row for row in result[side]["view_analysis"] if row["role"] == "primary")
        assert result[side]["detection"]["source_sha256"] == primary["sha256"]
    gem=result["gem"]
    ceiling=gem["grade_ceiling"]
    sites=gem["physical_defect_sites"]
    c,o=sites["conservative"],sites["optimistic"]
    assert 1<=ceiling["conservative"]<=ceiling["optimistic"]<=10
    assert 0<=o["count"]<=c["count"]
    assert ceiling["multi_flaw_rule_applied"]==(c["count"]>=2)
    if c["count"]>=2:
        assert ceiling["conservative"]<=8
    if o["count"]>=2:
        assert ceiling["optimistic"]<=8
    grade=gem["most_likely"]["grade"]
    if grade is not None:
        assert grade<=ceiling["conservative"]
    reconciliation=result["front"]["physical_reconciliation"]
    if reconciliation["ambiguous"]:
        assert grade is None
    for group in reconciliation["groups"]:
        hashes=[obs["sha256"] for obs in group["observations"]]
        assert len(hashes)==len(set(hashes))
    print(json.dumps(dict(case=case,known_sites=len(truth),ceiling=ceiling,
                          site_counts=[c["count"],o["count"]],grade=grade,
                          ambiguous=len(reconciliation["ambiguous"]),
                          findings=result["front"]["findings"]),default=str))


def test_duplicate_photo_not_independent_evidence(reports):
    result,_=reports["duplicate"]
    rows=result["front"]["view_analysis"]
    assert any(row.get("duplicate_of") for row in rows)
    for group in result["front"]["physical_reconciliation"]["groups"]:
        assert len(group["observations"])<=2


def test_distinct_scratch_detection_target(reports):
    # A deliberately strict detection target: a miss must fail, not be skipped.
    result,_=reports["distinct"]
    assert result["gem"]["physical_defect_sites"]["conservative"]["count"]>=2
    assert result["gem"]["grade_ceiling"]["conservative"]<=8


def test_single_scratch_no_extra_site_target(reports):
    result,_=reports["single"]
    assert result["gem"]["physical_defect_sites"]["conservative"]["count"]==1


def localized_scratch_boxes(result):
    front=result["front"]
    w,h=front["detection"]["canvas"]
    return [dict(box=[x*CW/w,y*CH/h,bw*CW/w,bh*CH/h],id=f["id"])
            for f in front["findings"]
            if f["category"] in ("surface_linear_mark","surface_relief_line")
            and f.get("classification","").startswith("physical")
            and f.get("status")!="rejected"
            for x,y,bw,bh in [f["box"]]]


@pytest.mark.parametrize("case",["single","distinct","overlapping"])
def test_ground_truth_localization(reports,case):
    result,lines=reports[case]
    truth=[dict(box=[min(a[0],b[0])-3,min(a[1],b[1])-3,
                     abs(a[0]-b[0])+7,abs(a[1]-b[1])+7],
                length_mm=float(np.hypot(b[0]-a[0],b[1]-a[1]))*63.5/CW,
                severity="moderate") for a,b in lines]
    observed=localized_scratch_boxes(result)
    matches=match_sites(truth,observed,threshold=.3)
    assert matches["missed"]==0, (case,truth,observed,matches)
    assert matches["unmatched"]==0, (case,truth,observed,matches)


@pytest.mark.parametrize("case",["clean","print","glare"])
def test_negative_photographic_controls(reports,case):
    result,_=reports[case]
    assert not localized_scratch_boxes(result), (case,result["front"]["findings"])


def test_measured_registration_rejection(reports):
    from gradeforge.cv.register import ECC_MAX_RESIDUAL_PX
    result,_=reports["registration"]
    rows=result["front"]["registration"]["lighting"]
    rejected=[r for r in rows if not r.get("ok") and
              r.get("residual_shift_px") is not None and
              r["residual_shift_px"]>ECC_MAX_RESIDUAL_PX]
    assert rejected, rows
    hashes={r["sha256"] for r in rejected}
    assert not any(o["sha256"] in hashes for g in
                   result["front"]["physical_reconciliation"]["groups"] for o in g["observations"])


def test_paired_grade_ceiling_controls(reports):
    def ceiling(case):
        return reports[case][0]["gem"]["grade_ceiling"]
    for bound in ("conservative","optimistic"):
        assert ceiling("duplicate")[bound]>=ceiling("single")[bound]
        assert ceiling("distinct")[bound]<=ceiling("single")[bound]
        assert ceiling("overlapping")[bound]<=ceiling("single")[bound]
        assert ceiling("print")[bound]>=ceiling("clean")[bound]
        assert ceiling("glare")[bound]>=ceiling("clean")[bound]
    assert ceiling("distinct")["multi_flaw_rule_applied"]
    assert ceiling("overlapping")["multi_flaw_rule_applied"]
