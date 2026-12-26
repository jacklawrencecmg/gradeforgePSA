"""Proposed scientific release protocol; approval is deliberately not implied."""
import math
POLICY_VERSION="ordinal-science-v1"
POLICY_APPROVED=False

def _assess(report, *, prospective=True):
    failures=[]
    def require(name,condition):
        if not condition: failures.append(name)
    def number(v):
        return type(v) in (int,float) and math.isfinite(v)
    def at_least(v,x): return number(v) and v>=x
    def count(v,x): return type(v) is int and v>=x
    def probability(v,x): return at_least(v,x) and v<=1
    def zero(v): return type(v) is int and v==0
    def at_most(v,x): return number(v) and 0<=v<=x
    m=report.get("metrics",{})
    require("policy_version",report.get("policy_version")==POLICY_VERSION)
    require("independent_registry_evidence",report.get("independent_registry_evidence") is True)
    require("test_size",count(m.get("n"),200))
    grades=m.get("per_grade",[])
    require("grade_coverage",len(grades)==10 and {g.get("grade") for g in grades}==set(range(1,11))
            and all(type(g.get("grade")) is int and count(g.get("n"),20) for g in grades)
            and sum(g["n"] for g in grades)==m.get("n"))
    require("rps_improvement_ci",at_least(m.get("rps_improvement_lower95"),.01))
    require("exact_accuracy_ci",probability(m.get("exact_lower95"),.50))
    require("within_one_ci",probability(m.get("within_one_lower95"),.85))
    require("mae",at_most(m.get("mean_absolute_error"),.75))
    require("calibration",at_most(m.get("max_threshold_ece"),.05))
    require("ceiling_evidence",zero(m.get("ceiling_missing")))
    require("ceiling_conflicts",zero(m.get("ceiling_conflicts")))
    require("ceiling_label_conflicts",zero(m.get("ceiling_label_conflicts")))
    groups=m.get("joint_subgroups",[])
    require("subgroup_coverage",bool(groups) and all(
        g.get("card_type") not in (None,"","unknown") and g.get("finish") not in (None,"","unknown")
        and count(g.get("n"),50) and probability(g.get("within_one_lower95"),.80)
        and at_most(g.get("max_threshold_ece"),.08) for g in groups) and sum(g["n"] for g in groups)==m.get("n")
        and len({(g["card_type"],g["finish"]) for g in groups})==len(groups))
    require("prospective_validation",report.get("prospective_validation") is prospective)
    return dict(policy_version=POLICY_VERSION,passed=not failures,failures=failures)

def assess(report, *, prospective=True):
    """Malformed evidence must fail closed rather than crash administration."""
    try:
        return _assess(report, prospective=prospective)
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
        return dict(policy_version=POLICY_VERSION,passed=False,failures=["malformed_evidence"])

def authorize(model,report,prospective_report=None):
    heldout=assess(report,prospective=False)
    prospective=assess(prospective_report)
    failures=["heldout:"+x for x in heldout["failures"]]+["prospective:"+x for x in prospective["failures"]]
    if not POLICY_APPROVED or failures:
        raise ValueError("Ordinal promotion blocked: "+", ".join(failures or ["policy approval required"]))
    if not model.get("validated_scope"):
        raise ValueError("Ordinal promotion blocked: validated applicability scope missing")
    return True
