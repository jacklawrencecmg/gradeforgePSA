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


@pytest.mark.parametrize("failure_case",["baseline","wrong_card"])
def test_runtime_exception_fails_even_when_completed_metrics_pass(monkeypatch,failure_case):
    from . import benchmark_perimeter as bench
    monkeypatch.setattr(bench,"textured_side",lambda seed:(None,None))
    monkeypatch.setattr(bench,"artwork_features",lambda card:None)
    monkeypatch.setattr(bench,"orb_features",lambda card:None)
    calls=[]
    def measure(card,mask,features,slot,case,seed):
        calls.append((seed,slot,case))
        if seed==3 and slot==next(iter(bench.SITES)) and case==failure_case:
            raise RuntimeError("injected scenario failure")
        expected=bench.CASES[case][-1]
        return dict(seed=seed,slot=slot,case=case,expected=expected,accepted=expected,
                    false_accept=False,false_reject=False,errors_mm=[.1] if expected else None)
    monkeypatch.setattr(bench,"measure",measure)
    data=list(bench.run_scenarios())
    assert len(calls)==len(set(calls))==len(data)==160
    summary=bench.summarize(data)
    assert summary["completed"]==159
    assert summary["runtime_exceptions"]==1
    assert summary["false_accept_rate"]==summary["false_reject_rate"]==0
    failure=next(r for r in data if r.get("runtime_error"))
    assert failure["accepted"] is None
    assert failure["runtime_error"]["type"]=="RuntimeError"
    assert "injected scenario failure" in failure["runtime_error"]["traceback"]
    gate=bench.accuracy_gate(data)
    assert not gate["passed"]
    assert any("Runtime exception" in f for f in gate["failures"])


@pytest.mark.parametrize("fault", [{"detector_error": True},
                                   {"reason": "Close-up registration failed: KeyError"}])
def test_caught_detector_failure_cannot_count_as_correct_rejection(fault):
    data = rows()
    next(r for r in data if not r["expected"]).update(fault)
    gate = accuracy_gate(data)
    assert not gate["passed"]
    assert any("Registration exception" in reason for reason in gate["failures"])
