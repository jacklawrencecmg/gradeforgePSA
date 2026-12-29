"""Offline import of licensed, upright, already rectified card views."""
import argparse
import csv
from datetime import date
from hashlib import sha256
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

import cv2
import numpy as np

from .catalog import digest, manifest


VECTOR_VERSION="luma-dct-63-v1"


def descriptor(image):
    """L2-normalized low-frequency coefficients, excluding mean brightness."""
    gray=cv2.cvtColor(cv2.resize(image,(32,32),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
    v=cv2.dct(gray.astype(np.float32))[:8,:8].flatten()[1:]
    length=np.linalg.norm(v)
    return (v/length).astype("<f4") if length>1e-4 else None


def _unit(vector):
    """Cosine retrieval assumes the exact finite normalized descriptor format."""
    if not isinstance(vector, np.ndarray) or vector.shape != (63,) or vector.dtype.kind != "f":
        return False
    return bool(np.isfinite(vector).all() and abs(np.linalg.norm(vector.astype(float))-1) <= 1e-5)


def _read_vector(blob):
    if not isinstance(blob, bytes) or len(blob) != 252:
        return None
    vector = np.frombuffer(blob, dtype="<f4")
    return vector if _unit(vector) else None


def compare(db,variant,side,vector):
    """Exact variant and side first, bounded cosine scan second. No grade effect."""
    if not _unit(vector) or not variant:
        return None
    with sqlite3.connect(db) as c:
        rows=c.execute("""SELECT vector FROM ci_visual_vectors
            WHERE variant=? AND side=? AND method=? AND usage='identity' AND rights='licensed'
            ORDER BY source LIMIT 64""",(variant,side,VECTOR_VERSION))
        matches=[v for r in rows if (v := _read_vector(r[0])) is not None]
    if not matches:
        return None
    cosine=np.stack(matches)@vector
    if not np.isfinite(cosine).all():
        return None
    return dict(method=VECTOR_VERSION,variant_id=variant,references_compared=len(matches),
                max_cosine=round(float(np.clip(cosine.max(),-1,1)),5),calibrated=False)


def fingerprint(rect):
    gray = cv2.cvtColor(rect,cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray,(9,8),interpolation=cv2.INTER_AREA)
    return np.packbits(small[:,1:] > small[:,:-1]).tobytes().hex()


def load(db, manifest_csv, root):
    root=Path(root).resolve()
    added=0
    with Path(manifest_csv).open(encoding="utf-8-sig",newline="") as f, sqlite3.connect(db) as c:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("BEGIN IMMEDIATE")
        for row in csv.DictReader(f):
            key,side=row["variant_id"],row["side"]
            url=urlsplit(row["source_url"])
            if (url.scheme!="https" or not url.hostname or url.username or url.password or url.query
                    or url.fragment or side not in ("front","back") or row["rights"]!="licensed"):
                raise ValueError("Expected a licensed front or back with a public provenance URL")
            if not key.startswith(manifest()["version"]+":") or not c.execute(
                    "SELECT 1 FROM ci_variants WHERE id=?",(key,)).fetchone():
                raise ValueError("Unknown current variant")
            image=(root/row["file"]).resolve()
            if not image.is_relative_to(root) or not image.is_file() or image.stat().st_size>20_000_000:
                raise ValueError("Invalid reference path")
            raw=image.read_bytes()
            if sha256(raw).hexdigest()!=row["sha256"]:
                raise ValueError("Image hash mismatch")
            from ..cv.decode import decode
            rect=decode(raw)
            if row.get("usage","identity")!="identity":
                raise ValueError("Reference requires identity matching rights")
            if rect is None or min(rect.shape[:2])<350 or np.std(rect)<8:
                raise ValueError("Insufficient image evidence")
            value=fingerprint(rect)
            if len(set(value))<3:
                raise ValueError("Low-information reference")
            source=digest([row["source_url"],row["sha256"]])
            c.execute("INSERT OR IGNORE INTO ci_sources VALUES(?,?,?,?,?)",
                      (source,row["source_url"],row["sha256"],"licensed",date.today().isoformat()))
            source=c.execute("SELECT id FROM ci_sources WHERE url=? AND digest=?",
                             (row["source_url"],row["sha256"])).fetchone()[0]
            if side == "front" and row.get("display_rights") == "licensed":
                scale = 192 / max(rect.shape[:2])
                small = cv2.resize(rect, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                ok, encoded = cv2.imencode(".jpg", small)
                if ok:
                    c.execute("INSERT OR REPLACE INTO ci_scan_thumbnails VALUES(?,?,?)",
                              (key, source, encoded.tobytes()))
            vector=descriptor(rect)
            if vector is not None:
                c.execute("INSERT OR IGNORE INTO ci_visual_vectors VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (key,side,source,VECTOR_VERSION,vector.tobytes(),rect.shape[1],rect.shape[0],
                     row["rights"],"identity",row.get("lighting","unknown")[:80]))
            added+=c.execute("INSERT OR IGNORE INTO ci_references VALUES(?,?,?,?)",
                             (key,source,side,value)).rowcount
    return added


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    for name in ("database","csv","images"):
        args.add_argument(name,type=Path)
    values=args.parse_args()
    print("Reference records added", load(values.database,values.csv,values.images))


class ArtworkIndex:
    """Immutable side-specific flat cosine index. Rebuild on catalog reload."""
    def __init__(self, connection, version):
        self.blocks = {}
        for side in ("front", "back"):
            rows = connection.execute("""
                SELECT variant,vector FROM ci_visual_vectors
                WHERE method=? AND side=? AND usage='identity' AND rights='licensed'
                  AND variant LIKE ? ORDER BY variant,source""", (VECTOR_VERSION, side, version+":%"))
            blocks = []
            while batch := rows.fetchmany(4096):
                items = [(k, value) for k, v in batch if k.startswith(version+":")
                         and (value := _read_vector(v)) is not None]
                if items:
                    keys, vectors = zip(*items)
                    blocks.append((keys, np.stack(vectors)))
            self.blocks[side] = blocks

    def nearest(self, side, vector, limit=8):
        if not _unit(vector):
            return {}
        scores = {}
        for keys, matrix in self.blocks.get(side, ()):
            cosine = np.einsum("ij,j->i", matrix, vector)
            # Retrieval only. A close neighbor is never proof of an exact printing.
            for i in np.flatnonzero(np.isfinite(cosine) & (cosine >= .90)):
                scores[keys[i]] = max(scores.get(keys[i], 0), float(cosine[i]))
        return dict(sorted(scores.items(), key=lambda kv: -kv[1])[:limit])
