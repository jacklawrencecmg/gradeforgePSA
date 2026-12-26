import hashlib
from .model_revocation import revoke_cards

def scan(c,store):
    """Run under the same writer lock as authorization. Never repair historical hashes."""
    from .model_revocation import tables
    if not {"card_images","frozen","gem_snapshots"}<=tables(c):return []
    bad=set()
    from .evidence_manifest import verify_images, verify_certification
    available=tables(c)
    from .evidence_backend import required
    from .derived_evidence import verify_binding
    for row in c.execute("SELECT card_uid,analysis_id FROM card_images WHERE phase='pre_grading'"):
        try:
            if "evidence_manifests" not in available or not verify_images(c,store,row["analysis_id"]):
                raise ValueError("Missing original evidence")
            if required():verify_binding(c,row["analysis_id"])
        except (ValueError,OSError,TypeError,KeyError):
            bad.add(row["card_uid"])
    if "submissions" in available:
        for row in c.execute("SELECT card_uid FROM submissions WHERE verification_status='verified'"):
            try:
                if "certification_manifests" not in available:raise ValueError("Missing certification manifest")
                verify_certification(c,row["card_uid"])
            except (ValueError,TypeError,KeyError):
                bad.add(row["card_uid"])
    for row in c.execute("SELECT card_uid,analysis_id,content_sha FROM card_images WHERE content_sha IS NOT NULL"):
        try:
            manifest=verify_images(c,store,row["analysis_id"])
            parts=[f"{side}:{manifest[side+'_primary.bin']['sha256']}" for side in ("front","back") if side+"_primary.bin" in manifest]
            if "|".join(parts)!=row["content_sha"]:bad.add(row["card_uid"])
        except (ValueError,OSError,TypeError,KeyError):
            bad.add(row["card_uid"])
    for row in c.execute("SELECT f.card_uid,f.snapshot_sha,s.snapshot_json,s.frozen FROM frozen f LEFT JOIN gem_snapshots s ON s.analysis_id=f.analysis_id"):
        if not row["frozen"] or not row["snapshot_json"] or hashlib.sha256(row["snapshot_json"].encode()).hexdigest()!=row["snapshot_sha"]:bad.add(row["card_uid"])
    if bad:revoke_cards(c,bad,"Scientific image or frozen evidence integrity failure")
    return sorted(bad)
