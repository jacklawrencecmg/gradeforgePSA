"""Mocked control-flow tests, not empirical calibration evidence."""
from types import SimpleNamespace
import pytest
from gradeforge import ordinal_inference as oi
from gradeforge import gem_model as gm

@pytest.fixture
def inputs(monkeypatch,tmp_path):
    import sqlite3
    from contextlib import contextmanager
    @contextmanager
    def connect():
        with sqlite3.connect(tmp_path/'inference.sqlite') as c:
            yield c
    with connect() as c:
        c.execute('CREATE TABLE analyses(id TEXT PRIMARY KEY)')
        c.execute("INSERT INTO analyses VALUES ('fixture')")
        c.execute('CREATE TABLE ordinal_activation(id INTEGER PRIMARY KEY,version TEXT)')
        c.execute("INSERT INTO ordinal_activation VALUES (1,'v1')")
    model=dict(feature_version=gm.FEATURE_VERSION,validated_scope=dict(
        card_type_finish_pairs=[["sports","paper"]],
        feature_bounds={n:[0,2] for n in gm.FEATURE_NAMES}))
    args=dict(registry=SimpleNamespace(store=SimpleNamespace(_conn=connect),load_champion=lambda:model,_authorized=lambda c,v:model),
        analysis_id='fixture',
        features={n:1 for n in gm.FEATURE_NAMES},ceiling=8,finish="paper",card_type="sports",
        evidence=dict(projection_supported=True,assessment_complete=True,
            independent_verification=True,missing_evidence=[],unresolved_characteristics=[],
            unreviewed_findings=[]))
    monkeypatch.setattr(oi,"research_distribution",lambda *a:dict(
        probabilities={str(g):float(g==8) for g in range(1,11)}))
    monkeypatch.setattr(oi,'bound_inputs',lambda c,s,aid: {**{k:args[k] for k in ('features','ceiling','evidence','finish','card_type')},'assessment_publication_id':'fixture-pub','assessment_sha':'fixture-sha','manifest_sha':'fixture-manifest'})
    from gradeforge import prediction_publication
    monkeypatch.setattr(prediction_publication,'record',lambda *a:'fixture-publication')
    return args

def test_authorized_control_flow(inputs):
    assert oi.predict(**inputs)["grade"]==8

@pytest.mark.parametrize("key",["projection_supported","assessment_complete","independent_verification",
    "missing_evidence","unresolved_characteristics","unreviewed_findings"])
def test_missing_evidence(inputs,key):
    del inputs["evidence"][key]
    assert oi.predict(**inputs)["abstention_reason"]=="unresolved_evidence"

@pytest.mark.parametrize("fault",["no_champion","wrong_finish","missing_feature","nan","outside_bounds","invalid_ceiling"])
def test_abstention(inputs,fault):
    n=gm.FEATURE_NAMES[0]
    if fault=="no_champion": inputs["registry"].load_champion=lambda:None
    elif fault=="wrong_finish": inputs["finish"]="unknown"
    elif fault=="missing_feature": del inputs["features"][n]
    elif fault=="nan": inputs["features"][n]=float("nan")
    elif fault=="outside_bounds": inputs["features"][n]=3
    else: inputs["ceiling"]=True
    result=oi.predict(**inputs)
    assert result["grade"] is None and result["probabilities"] is None

def test_ceiling_conflict(inputs):
    inputs["ceiling"]=7
    assert oi.predict(**inputs)["abstention_reason"]=="physical_ceiling_conflict"

def test_invalid_distribution(inputs,monkeypatch):
    monkeypatch.setattr(oi,"research_distribution",lambda *a:dict(probabilities={"8":1}))
    assert oi.predict(**inputs)["abstention_reason"]=="invalid_distribution"

def test_registry_exception(inputs):
    def fail(): raise RuntimeError("fixture")
    inputs["registry"].load_champion=fail
    assert oi.predict(**inputs)["abstention_reason"]=="inference_integrity_failure"
