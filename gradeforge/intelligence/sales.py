"""Operator-only licensed transaction ingestion. No active offers are accepted."""
import argparse
import csv
import hashlib
import io
import re
import sqlite3
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from .market import GRADERS, match_title

FIELDS = ("transaction","variant_id","title","company","grade","sold_on","usd_cents","status")


def ingest(db, catalog, blob, provider, expected_digest):
    """Require an independently supplied feed hash and a trusted provider name."""
    if not re.fullmatch(r"[A-Za-z0-9 ._-]{1,64}",provider) or len(blob)>32_000_000:
        raise ValueError("Invalid provider or oversized source")
    if hashlib.sha256(blob).hexdigest()!=expected_digest:
        raise ValueError("Feed digest mismatch")
    rows=csv.DictReader(io.StringIO(blob.decode("utf-8-sig")))
    if tuple(rows.fieldnames or ())!=FIELDS:
        raise ValueError("Unexpected transaction columns")
    accepted=0
    excluded=Counter()
    with sqlite3.connect(db,timeout=10) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""CREATE TABLE IF NOT EXISTS sales(
          provider TEXT, transaction_hash TEXT, variant TEXT, company TEXT, grade REAL,
          sold_on TEXT, cents INTEGER, source_hash TEXT, PRIMARY KEY(provider,transaction_hash))""")
        conn.execute("CREATE INDEX IF NOT EXISTS exact_sale ON sales(variant,company,grade,sold_on)")
        for row in rows:
            if None in row or None in row.values() or not row["transaction"].strip():
                raise ValueError("Malformed transaction")
            if row["status"]!="completed":
                excluded["not completed"]+=1
                continue
            card=catalog.get(row["variant_id"])
            if not card or card["catalog_version"]!=catalog.version:
                excluded["unknown variant"]+=1
                continue
            company=row["company"]
            grade=float(row["grade"] or 0)
            if not ((company=="raw" and not row["grade"]) or
                    (company in GRADERS and 1<=grade<=10 and grade*2%1==0)):
                raise ValueError("Invalid grading condition")
            day=date.fromisoformat(row["sold_on"])
            cents=int(row["usd_cents"])
            if not 0<cents<10**12 or day>date.today() or len(row["title"])>300:
                raise ValueError("Invalid price, date or title")
            matched=match_title(card,row["title"],company,grade or None)
            if not matched["accepted"]:
                excluded.update(matched["conflicts"])
                continue
            key=hashlib.sha256(row["transaction"].encode()).hexdigest()
            facts=(row["variant_id"],company,grade,day.isoformat(),cents)
            previous=conn.execute("SELECT variant,company,grade,sold_on,cents FROM sales WHERE provider=? AND transaction_hash=?",
                                  (provider,key)).fetchone()
            if previous:
                if previous!=facts:
                    raise ValueError("Conflicting transaction")
                excluded["duplicate"]+=1
                continue
            conn.execute("INSERT INTO sales VALUES (?,?,?,?,?,?,?,?)",(provider,key,*facts,expected_digest))
            accepted+=1
    return dict(added=accepted,excluded=dict(excluded))


def summary(db,card,company,grade):
    if not card.get("variant_id") or not Path(db).is_file():
        return None
    try:
        with sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro",uri=True,timeout=1) as c:
            rows=c.execute("""SELECT provider,sold_on,cents FROM sales
                WHERE variant=? AND company=? AND grade=? AND sold_on BETWEEN ? AND ?
                ORDER BY sold_on DESC,transaction_hash LIMIT 500""",
                (card["variant_id"],company,grade or 0,(date.today()-timedelta(days=90)).isoformat(),date.today().isoformat())).fetchall()
    except sqlite3.Error:
        return None
    if not rows:
        return None
    prices=[r[2] for r in rows]
    return dict(kind="licensed_completed_sales",count=len(rows),sources=sorted({r[0] for r in rows}),
                first=rows[-1][1],last=rows[0][1],median_usd=round(median(prices)/100,2),
                range_usd=[min(prices)/100,max(prices)/100],valuation_confidence=None)


if __name__=="__main__":
    from .catalog import Catalog
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("catalog",type=Path)
    cli.add_argument("sales",type=Path)
    cli.add_argument("csv",type=Path)
    cli.add_argument("provider")
    cli.add_argument("sha256")
    args=cli.parse_args()
    if args.csv.stat().st_size>32_000_000 or args.catalog.resolve()==args.sales.resolve():
        cli.error("Use a separate sales database and a bounded CSV")
    print(ingest(args.sales,Catalog(args.catalog),args.csv.read_bytes(),args.provider,args.sha256))
