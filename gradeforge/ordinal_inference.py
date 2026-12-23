"""Server-side inference boundary; never pass client-supplied evidence or models."""
import math
import logging
from . import gem_model as gm
from .ordinal_model import research_distribution

log = logging.getLogger(__name__)

def abstain(reason):
    return dict(grade=None, probabilities=None, abstention_reason=reason)

def predict(registry, *, features, ceiling, evidence, finish, card_type, analysis_id=None):
    """Evidence must be the server-generated assessment, not request JSON."""
    try:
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
            bound=bounds.get(name)
            if (type(value) not in (int,float) or not math.isfinite(value)
                    or not isinstance(bound,list) or len(bound)!=2
                    or any(type(b) not in (int,float) or not math.isfinite(b) for b in bound)
                    or not bound[0]<=value<=bound[1]):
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
            from .evidence_manifest import verify_images
            if not verify_images(c,registry.store,analysis_id):return abstain("missing_original_evidence")
            from .prediction_publication import record
            output=dict(grade=grade,probabilities=p,abstention_reason=None)
            key=record(c,analysis_id,"ordinal",active[0],epoch,model,output)
            return dict(output,publication_id=key)
    except Exception:
        log.exception("Ordinal inference withheld")
        return abstain("inference_integrity_failure")
