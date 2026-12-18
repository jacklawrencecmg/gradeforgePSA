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
            rect=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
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
            added+=c.execute("INSERT OR IGNORE INTO ci_references VALUES(?,?,?,?)",
                             (key,source,side,value)).rowcount
    return added


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    for name in ("database","csv","images"):
        args.add_argument(name,type=Path)
    values=args.parse_args()
    print("Reference records added", load(values.database,values.csv,values.images))
