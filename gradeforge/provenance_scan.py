import hashlib
from .model_revocation import revoke_cards

def scan(c,store):
    """Run under the same writer lock as authorization. Never repair historical hashes."""
    from .model_revocation import tables
    if not {"card_images","frozen","gem_snapshots"}<=tables(c):return []
    bad=set()
    for row in c.execute("SELECT card_uid,analysis_id,content_sha FROM card_images WHERE content_sha IS NOT NULL"):
        parts=[]
        for side in ("front","back"):
            p=store.original_path(row["analysis_id"],side,"primary")
            if p:
                try:parts.append(f"{side}:{hashlib.sha256(p.read_bytes()).hexdigest()}")
                except OSError:bad.add(row["card_uid"])
        if "|".join(parts)!=row["content_sha"]:bad.add(row["card_uid"])
    for row in c.execute("SELECT f.card_uid,f.snapshot_sha,s.snapshot_json,s.frozen FROM frozen f LEFT JOIN gem_snapshots s ON s.analysis_id=f.analysis_id"):
        if not row["frozen"] or not row["snapshot_json"] or hashlib.sha256(row["snapshot_json"].encode()).hexdigest()!=row["snapshot_sha"]:bad.add(row["card_uid"])
    if bad:revoke_cards(c,bad,"Scientific image or frozen evidence integrity failure")
    return sorted(bad)
