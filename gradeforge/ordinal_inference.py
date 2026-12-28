"""Server-side inference boundary; never pass client-supplied evidence or models."""
import math
import logging
from . import gem_model as gm
from .ordinal_model import research_distribution

log = logging.getLogger(__name__)

def abstain(reason):
    return dict(grade=None, probabilities=None, abstention_reason=reason)

def bound_inputs(c,store,analysis_id):
    import json
    from .publication_gate import digest
    from .evidence_manifest import verify_images
    if not isinstance(analysis_id,str) or not analysis_id.isalnum():
        raise ValueError("Invalid analysis identity")
    row=c.execute("SELECT result_json FROM analyses WHERE id=?",(analysis_id,)).fetchone()
    if not row:raise ValueError("Missing assessment")
    result=json.loads(row[0])
    pub=c.execute("SELECT id,result_sha,payload,generation FROM prediction_publications WHERE analysis_id=? AND registry='binary' ORDER BY rowid DESC LIMIT 1",(analysis_id,)).fetchone()
    if not pub or not pub[3] or digest(result)!=pub[1] or digest(json.loads(pub[2]))!=pub[1]:
        raise ValueError("Assessment publication mismatch")
    from .evidence_backend import required
    derived_binding = None
    if required():
        from .derived_evidence import verify_binding
        derived_binding = digest(verify_binding(c,analysis_id))
    manifest=verify_images(c,store,analysis_id)
    if not manifest:raise ValueError("Missing original evidence")
    gem=result["gem"]
    snap=gm.snapshot(gem,result)
    confidence=result["analysis_confidence"]
    integrity=result["integrity"]
    # Independent verification must be explicitly recorded by the assessment.
    # Never infer it from completion or a successful model prediction.
    evidence={"projection_supported":confidence.get("projection_supported"),
              "assessment_complete":integrity.get("assessment_complete"),
              "independent_verification":integrity.get("independent_verification")}
    for k in ("missing_evidence","unresolved_characteristics","unreviewed_findings"):
        evidence[k]=gem.get(k)
    if integrity.get("unresolved_features")!=[]:raise ValueError("Unresolved features")
    traits=gem["card_traits"]
    card_type=traits.get("card_type")
    finish=snap["finish"]
    if not isinstance(card_type,str) or not card_type or not isinstance(finish,str) or not finish:
        raise ValueError("Missing applicability metadata")
    return {"features":snap["features"],"ceiling":snap["grade_ceiling"]["conservative"],
            "evidence":evidence,"finish":finish,"card_type":card_type,
            "assessment_publication_id":pub[0],"assessment_sha":pub[1],"manifest_sha":digest(manifest),"derived_binding_sha":derived_binding}

def predict(registry, *, features, ceiling, evidence, finish, card_type, analysis_id=None):
    """Evidence must be the server-generated assessment, not request JSON."""
    try:
        supplied=dict(features=features,ceiling=ceiling,evidence=evidence,finish=finish,card_type=card_type)
        from .publication_gate import digest
        with registry.store._conn() as c:
            bound=bound_inputs(c,registry.store,analysis_id)
        if digest(supplied)!=digest({k:bound[k] for k in supplied}):
            return abstain("assessment_input_mismatch")
        features,ceiling,evidence,finish,card_type=(bound[k] for k in ("features","ceiling","evidence","finish","card_type"))
        if type(ceiling) is not int or not 1 <= ceiling <= 10:
            return abstain("invalid_physical_ceiling")
        if (evidence.get("projection_supported") is not True
                or evidence.get("assessment_complete") is not True
                or evidence.get("independent_verification") is not True
                or any(evidence.get(k) != [] for k in
                       ("missing_evidence","unresolved_characteristics","unreviewed_findings"))):
            return abstain("unresolved_evidence")
        from .publication_gate import generation, publication_transaction
        with registry.store._conn() as c:
            epoch=generation(c)
        model=registry.load_champion()
        if not model or model.get("feature_version") != gm.FEATURE_VERSION:
            return abstain("authorized_champion_required")
        # Applicability must be sealed in the authorized model. Missing scope
        # is not permission to extrapolate or impute missing evidence.
        scope=model.get("validated_scope", {})
        if [card_type,finish] not in scope.get("card_type_finish_pairs", []):
            return abstain("out_of_distribution")
        bounds=scope.get("feature_bounds", {})
        for name in gm.FEATURE_NAMES:
            value=features.get(name)
            feature_bound=bounds.get(name)
            if (type(value) not in (int,float) or not math.isfinite(value)
                    or not isinstance(feature_bound,list) or len(feature_bound)!=2
                    or any(type(b) not in (int,float) or not math.isfinite(b) for b in feature_bound)
                    or not feature_bound[0]<=value<=feature_bound[1]):
                return abstain("out_of_distribution")
        result=research_distribution(model,features,ceiling)
        p=result["probabilities"]
        if (set(p)!={str(i) for i in range(1,11)}
                or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in p.values())
                or not math.isclose(sum(p.values()),1,abs_tol=1e-9)):
            return abstain("invalid_distribution")
        # Do not clip or renormalize probabilities to hide a model/physics
        # conflict. Conservative policy: any nonzero forbidden mass abstains.
        if any(p[str(g)]>0 for g in range(ceiling+1,11)):
            return abstain("physical_ceiling_conflict")
        grade=max(range(1,11),key=lambda g:p[str(g)])
        if grade>ceiling:
            return abstain("physical_ceiling_conflict")
        with publication_transaction(registry.store) as c:
            if generation(c)!=epoch:return abstain("authorization_changed")
            active=c.execute("SELECT version FROM ordinal_activation WHERE id=1").fetchone()
            if not active or registry._authorized(c,active[0])!=model:return abstain("authorization_changed")
            if not analysis_id or not c.execute("SELECT 1 FROM analyses WHERE id=?",(analysis_id,)).fetchone():return abstain("persisted_analysis_required")
            if digest(bound_inputs(c,registry.store,analysis_id))!=digest(bound):return abstain("assessment_changed")
            from .prediction_publication import record
            output=dict(grade=grade,probabilities=p,abstention_reason=None,assessment_publication_id=bound["assessment_publication_id"],assessment_sha=bound["assessment_sha"],manifest_sha=bound["manifest_sha"],derived_binding_sha=bound.get("derived_binding_sha"))
            key=record(c,analysis_id,"ordinal",active[0],epoch,model,output)
            return dict(output,publication_id=key)
    except Exception:
        log.exception("Ordinal inference withheld")
        return abstain("inference_integrity_failure")
