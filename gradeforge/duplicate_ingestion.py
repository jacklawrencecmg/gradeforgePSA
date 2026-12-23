"""Server-side candidate comparison. Never clears quarantine automatically."""
import hashlib
import cv2
import numpy as np
from . import duplicate_review as review

def compare_candidate(store, reference_id, moving_id, side, *, conn=None):
    evidence=dict(method="registered_duplicate_v1",side=side,
                  reference_analysis=reference_id,moving_analysis=moving_id,
                  physical_identity="undetermined",registered=False,
                  defect_status="unavailable",defect_matches=None,source_hashes={})
    try:
        images=[]
        for aid in (reference_id,moving_id):
            path=store.image_path(aid,side)
            if path is None:
                evidence["status"]="missing_rectified_image"
                return evidence
            data=path.read_bytes()
            evidence["source_hashes"][aid]=hashlib.sha256(data).hexdigest()
            image=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
            if image is None:
                evidence["status"]="invalid_rectified_image"
                return evidence
            images.append(image)
        result=review.compare_images(*images)
        if result.get("registered") is not True:
            evidence["status"]="registration_unverified"
            return evidence
        # No current finding schema establishes independent physical corroboration.
        # Never promote a human confirmation or client assertion into that evidence.
        evidence["registration"]=result
        evidence["registered"]=True
        evidence["status"]="registered_review_required"
        evidence["defect_reason"]="independent_physical_provenance_unavailable"
        if conn is not None:
            from .defect_provenance import verified
            findings=[verified(conn,aid,side,evidence["source_hashes"][aid],
                      (im.shape[1],im.shape[0])) for aid,im in zip((reference_id,moving_id),images)]
            if all(findings):
                matches=review.defect_correspondence(*findings,result)
                for match in matches:
                    match["reference_evidence"]=findings[0][match["reference"]]["evidence_refs"]
                    match["moving_evidence"]=findings[1][match["moving"]]["evidence_refs"]
                evidence.update(defect_status="human_corroborated",defect_matches=matches,
                                defect_reason=None,defect_observations=findings)
        return evidence
    except Exception as exc:
        evidence["status"]="comparison_error"
        evidence["error_type"]=type(exc).__name__
        return evidence

def persist_candidate(c,store,uid,aid,other_uid,other_aid,side,actor):
    # Persist the baseline case first; advanced comparison can never clear it.
    baseline=review.open_case(c,uid,other_uid,actor,
        dict(method="dhash",side=side,analysis_id=aid,other_analysis=other_aid))
    evidence=compare_candidate(store,other_aid,aid,side,conn=c)
    evidence["baseline_case"]=baseline
    return review.open_case(c,uid,other_uid,actor,evidence)
