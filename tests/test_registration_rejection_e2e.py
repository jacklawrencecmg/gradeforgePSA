from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for
from gradeforge.cv import register
from .synth import textured_side, photograph, encode


def test_rejected_landmark_evidence_cannot_supply_grade(monkeypatch):
    card,mask=textured_side(17)
    back,bm=textured_side(117)
    files={"front_full":encode(photograph(card,mask,scale=1.,seed=17)),
           "back_full":encode(photograph(back,bm,scale=1.,seed=117)),
           "angled_1":encode(photograph(card,mask,scale=1.,seed=18)),
           "front_closeup":encode(photograph(card,mask,scale=1.2,seed=19))}
    # Fault injection at the validation boundary, not at grading or detection.
    monkeypatch.setattr(register,"independent_landmark_validation",
                        lambda *a,**k:dict(verified=False,landmarks=[],p95_error_px=5.))
    monkeypatch.setattr(register,"heldout_registration_validation",
                        lambda *a,**k:dict(verified=False,landmarks=[],p95_error_px=5.))
    f,l,m=inputs_for(files,"front")
    b,bl,bm=inputs_for(files,"back")
    result,_=analyze_card(f,b,l,bl,m,bm,submission={"mode":"smart"})
    front=result["front"]
    assert front["ok"]
    supplemental=[r for r in front["view_analysis"] if r["role"]!="primary"]
    assert len(supplemental)==2
    assert all(not r["usable"] for r in supplemental)
    assert all(not m["registered"] for m in front["registration"]["macros"])
    assert all(not l["ok"] for l in front["registration"]["lighting"])
    assert all(o["role"]=="primary" for g in front["physical_reconciliation"]["groups"]
               for o in g["observations"])
    assert result["gem"]["most_likely"]["grade"] is None
