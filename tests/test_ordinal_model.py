"""Arithmetic fixtures only, not empirical grading evidence."""
import numpy as np
import pytest
from gradeforge import ordinal_model as om
from gradeforge import gem_model as gm

def test_ordinal_distribution_monotonic_and_abstains(monkeypatch):
    q=iter([.9,.8,.85,.6,.5,.4,.3,.2,.1])
    monkeypatch.setattr(om.ev,"apply_calibration",lambda c,p: np.full(len(p),next(q)))
    n=len(gm.FEATURE_NAMES)
    model=dict(feature_version=gm.FEATURE_VERSION,mu=[0]*n,sd=[1]*n,
               weights=[[0]*(n+1)]*9,calibration=[None]*9,
               impute=dict.fromkeys(gm.FEATURE_NAMES,0))
    out=om.research_distribution(model,{},8)
    p=list(out["probabilities"].values())
    assert len(p)==10 and min(p)>=0 and sum(p)==pytest.approx(1)
    assert out["mass_above_ceiling"]==pytest.approx(.2)
    assert out["grade"] is None

@pytest.mark.parametrize("fault",["synthetic","duplicate","group_overlap","invalid_grade"])
def test_partition_rejects_invalid_evidence(fault):
    rows=[[dict(card_uid=f"{s}-{g}-{i}",group_key=f"{s}-{g}-{i}",
                synthetic=False,psa_grade=g) for g in range(1,11) for i in range(20)]
          for s in range(3)]
    if fault=="synthetic": rows[2][0]["synthetic"]=True
    elif fault=="duplicate": rows[2][0]["card_uid"]=rows[0][0]["card_uid"]
    elif fault=="group_overlap": rows[2][0]["group_key"]=rows[0][0]["group_key"]
    else: rows[2][0]["psa_grade"]=True
    with pytest.raises(ValueError): om._check(rows)

def test_empty_partitions_rejected():
    with pytest.raises(ValueError): om._check(([],[],[]))
