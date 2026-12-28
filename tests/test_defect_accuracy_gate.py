import pytest
from . import benchmark_defect_resolution as b

def valid(kind,seed):
    expected=kind in ("scratch","dent")
    return dict(control=kind,seed=seed,expected_damage=expected,corroborated=expected,
                false_positive=False,false_negative=False,front_ok=True)

@pytest.mark.parametrize("fault",["none","fp","fn","exception","front","identity","inconsistent"])
def test_gate(fault):
    attempted=[]
    def measure(kind,seed):
        attempted.append((kind,seed))
        row=valid(kind,seed)
        if seed==3:
            if kind=="clean" and fault=="fp":row.update(corroborated=True,false_positive=True)
            if kind=="scratch" and fault=="fn":row.update(corroborated=False,false_negative=True)
            if kind=="scratch" and fault=="exception":raise RuntimeError("injected")
            if kind=="clean" and fault=="front":row["front_ok"]=False
            if kind=="clean" and fault=="identity":row["seed"]=99
            if kind=="clean" and fault=="inconsistent":row["false_positive"]=True
        return row
    emitted=[]
    rows,summary=b.run_controls(measure,emitted.append)
    assert tuple(attempted)==b.SCENARIOS
    assert len(rows)==16 and len(emitted)==17
    assert summary["positives"]==4 and summary["negatives"]==12
    assert summary["passed"] is (fault=="none")
    assert summary["runtime_exceptions"]==int(fault in ("exception","identity","inconsistent"))

@pytest.mark.parametrize("passed",[True,False])
def test_cli_exit(monkeypatch,passed):
    monkeypatch.setattr(b,"run_controls",lambda **kw:([],{"passed":passed}))
    assert b.main()==(0 if passed else 1)
