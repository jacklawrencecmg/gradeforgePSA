"""Proposed scientific release protocol; approval is deliberately not implied."""
import math
POLICY_VERSION="ordinal-science-v1"
POLICY_APPROVED=False

def assess(report):
    failures=[]
    def require(name,condition):
        if not condition: failures.append(name)
    def number(v):
        return type(v) in (int,float) and math.isfinite(v)
    def at_least(v,x): return number(v) and v>=x
    def at_most(v,x): return number(v) and 0<=v<=x
    m=report.get("metrics",{})
    require("policy_version",report.get("policy_version")==POLICY_VERSION)
    require("independent_registry_evidence",report.get("independent_registry_evidence") is True)
    require("test_size",at_least(m.get("n"),200))
    grades=m.get("per_grade",[])
    require("grade_coverage",len(grades)==10 and {g.get("grade") for g in grades}==set(range(1,11))
            and all(at_least(g.get("n"),20) for g in grades))
    require("rps_improvement_ci",at_least(m.get("rps_improvement_lower95"),.01))
    require("exact_accuracy_ci",at_least(m.get("exact_lower95"),.50))
    require("within_one_ci",at_least(m.get("within_one_lower95"),.85))
    require("mae",at_most(m.get("mean_absolute_error"),.75))
    require("calibration",at_most(m.get("max_threshold_ece"),.05))
    require("ceiling_evidence",m.get("ceiling_missing")==0)
    require("ceiling_conflicts",m.get("ceiling_conflicts")==0)
    require("ceiling_label_conflicts",m.get("ceiling_label_conflicts")==0)
    groups=m.get("joint_subgroups",[])
    require("subgroup_coverage",bool(groups) and all(
        g.get("card_type") not in (None,"","unknown") and g.get("finish") not in (None,"","unknown")
        and at_least(g.get("n"),50) and at_least(g.get("within_one_lower95"),.80)
        and at_most(g.get("max_threshold_ece"),.08) for g in groups))
    require("prospective_validation",report.get("prospective_validation") is True)
    return dict(policy_version=POLICY_VERSION,passed=not failures,failures=failures)

def authorize(model,report):
    result=assess(report)
    if not POLICY_APPROVED or not result["passed"]:
        raise ValueError("Ordinal promotion blocked: "+", ".join(result["failures"] or ["policy approval required"]))
    # Scope must be part of the sealed artifact; never infer it from a flag.
    if not model.get("validated_scope"):
        raise ValueError("Ordinal promotion blocked: validated applicability scope missing")
    return True
