import pytest
from .benchmark_perimeter import CASES,SITES,accuracy_gate


def rows():
    return [dict(seed=seed,slot=slot,case=case,expected=v[-1],accepted=v[-1],
                 false_accept=False,false_reject=False,errors_mm=[.1] if v[-1] else None)
            for seed in (3,17) for slot in SITES for case,v in CASES.items()]


def test_pass():
    assert accuracy_gate(rows())["passed"]


def test_false_accept():
    data=rows()
    r=next(r for r in data if not r["expected"])
    r.update(accepted=True,false_accept=True)
    assert not accuracy_gate(data)["passed"]


@pytest.mark.parametrize("count,passed",[(5,True),(6,False)])
def test_false_rejection_boundary(count,passed):
    data=rows()
    for r in [r for r in data if r["expected"]][:count]:
        r.update(accepted=False,false_reject=True,errors_mm=None)
    assert accuracy_gate(data)["passed"] is passed


@pytest.mark.parametrize("errors,metric",[
    ([.16],"mean_error_mm"),([.01]*90+[.26]*10,"p95_error_mm"),
    ([.01]*99+[.51],"max_error_mm"),([], "Missing"),([float("nan")],"invalid")])
def test_coordinate_limits(errors,metric):
    data=rows()
    for r in data:
        if r["accepted"]:
            r["errors_mm"]=errors
    result=accuracy_gate(data)
    assert not result["passed"]
    assert any(metric in f for f in result["failures"])


def test_incomplete_or_duplicate():
    data=rows()
    assert not accuracy_gate(data[:-1])["passed"]
    assert not accuracy_gate(data[:-1]+[data[0]])["passed"]
