import pytest
import numpy as np
from gradeforge.ordinal_release import assess,authorize,POLICY_VERSION
from gradeforge.ordinal_statistics import scientific_metrics

def fixture_report():
    # Hypothetical control-flow values only; never registry evidence.
    return dict(policy_version=POLICY_VERSION,independent_registry_evidence=True,
        prospective_validation=True,metrics=dict(n=200,per_grade=[dict(grade=g,n=20) for g in range(1,11)],
        rps_improvement_lower95=.02,exact_lower95=.6,within_one_lower95=.9,
        mean_absolute_error=.5,max_threshold_ece=.03,ceiling_missing=0,ceiling_conflicts=0,
        ceiling_label_conflicts=0,joint_subgroups=[dict(card_type="sports",finish="paper",n=200,
        within_one_lower95=.9,max_threshold_ece=.04)]))

def test_unapproved_policy_denies_even_passing_fixture():
    r=fixture_report()
    assert assess(r)["passed"]
    with pytest.raises(ValueError,match="approval"): authorize({},dict(r,prospective_validation=False),r)

@pytest.mark.parametrize("key,value,gate",[
    ("rps_improvement_lower95",None,"rps_improvement_ci"),
    ("exact_lower95",.49,"exact_accuracy_ci"),
    ("within_one_lower95",.84,"within_one_ci"),
    ("mean_absolute_error",.76,"mae"),
    ("max_threshold_ece",float("nan"),"calibration"),
    ("ceiling_missing",1,"ceiling_evidence"),
    ("ceiling_conflicts",1,"ceiling_conflicts"),
    ("ceiling_label_conflicts",1,"ceiling_label_conflicts"),
    ("joint_subgroups",[],"subgroup_coverage")])
def test_each_gate_rejects(key,value,gate):
    r=fixture_report();r["metrics"][key]=value
    assert gate in assess(r)["failures"]

def test_missing_prospective_evidence():
    r=fixture_report();del r["prospective_validation"]
    assert "prospective_validation" in assess(r)["failures"]

def test_physical_conflict_and_insufficient_groups():
    p=np.eye(10)[[9,7]]
    rows=[dict(group_key="a",card_type="sports",finish="paper",
               snapshot=dict(grade_ceiling=dict(conservative=8))),
          dict(group_key="b",card_type="sports",finish="paper",snapshot={})]
    m=scientific_metrics(p,np.array([10,8]),np.ones(10)/10,rows)
    assert m["ceiling_conflicts"]==1 and m["ceiling_label_conflicts"]==1
    assert m["ceiling_missing"]==1 and m["exact_lower95"] is None

@pytest.mark.parametrize("value",[None,[],{"metrics":None},{"metrics":{"per_grade":[None]*10}}])
def test_malformed_report_fails_closed(value):
    assert assess(value)["passed"] is False

@pytest.mark.parametrize("key,value",[("n",200.5),("exact_lower95",1.1),
    ("ceiling_missing",False),("within_one_lower95",2)])
def test_invalid_metric_domains(key,value):
    r=fixture_report()
    r["metrics"][key]=value
    assert not assess(r)["passed"]

def test_inconsistent_grade_counts():
    r=fixture_report()
    r["metrics"]["per_grade"][0]["n"]=21
    assert not assess(r)["passed"]

def test_inconsistent_subgroup_counts():
    r=fixture_report()
    r["metrics"]["joint_subgroups"][0]["n"]=199
    assert not assess(r)["passed"]

@pytest.mark.parametrize("cohort",["heldout","prospective"])
def test_both_cohorts_must_pass(monkeypatch,cohort):
    from gradeforge import ordinal_release as release
    monkeypatch.setattr(release,"POLICY_APPROVED",True)
    h=fixture_report(); h["prospective_validation"]=False
    p=fixture_report()
    (h if cohort=="heldout" else p)["metrics"]["ceiling_conflicts"]=1
    with pytest.raises(ValueError,match=cohort+":ceiling_conflicts"):
        release.authorize({"validated_scope":{"fixture":True}},h,p)

def test_missing_prospective_report_denied(monkeypatch):
    from gradeforge import ordinal_release as release
    monkeypatch.setattr(release,"POLICY_APPROVED",True)
    h=fixture_report(); h["prospective_validation"]=False
    with pytest.raises(ValueError,match="prospective:"):
        release.authorize({"validated_scope":{"fixture":True}},h)

def test_dual_gate_control_flow(monkeypatch):
    from gradeforge import ordinal_release as release
    monkeypatch.setattr(release,"POLICY_APPROVED",True)
    h=fixture_report(); h["prospective_validation"]=False
    assert release.authorize({"validated_scope":{"fixture":True}},h,fixture_report()) is True
