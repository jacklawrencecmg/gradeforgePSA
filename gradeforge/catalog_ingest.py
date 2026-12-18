"""Explicit ingestion of sourced records; no synthetic production checklist data."""
import json
import sqlite3
from dataclasses import asdict
from .card_catalog import CardRecord, normalize, rank_candidates

KEYS = ("manufacturer", "year", "product", "set_name", "card_number", "subject", "parallel")


class Catalog:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS card_catalog (
                record_id TEXT PRIMARY KEY, identity_key TEXT UNIQUE NOT NULL,
                payload TEXT NOT NULL, source_url TEXT NOT NULL,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

            for i, field in enumerate(KEYS):
                db.execute(f"""CREATE INDEX IF NOT EXISTS card_catalog_{field}
                                ON card_catalog(json_extract(identity_key,'$[{i}]'))""")

    def ingest(self, records):
        rows = []
        for item in records:
            record = CardRecord(**item)
            key = json.dumps([normalize(getattr(record, f)) for f in KEYS])
            rows.append((record.record_id, key, json.dumps(asdict(record)), record.source_url))
        with sqlite3.connect(self.path) as db:
            before = db.total_changes
            db.executemany("""INSERT INTO card_catalog(record_id, identity_key, payload, source_url)
                VALUES (?, ?, ?, ?) ON CONFLICT(record_id) DO UPDATE SET
                identity_key=excluded.identity_key, payload=excluded.payload,
                source_url=excluded.source_url, imported_at=CURRENT_TIMESTAMP
                WHERE card_catalog.payload != excluded.payload""", rows)
            return {"submitted": len(rows), "changed": db.total_changes-before}

    def count(self):
        with sqlite3.connect(self.path) as db:
            return db.execute("SELECT COUNT(*) FROM card_catalog").fetchone()[0]

    def rank(self, evidence, limit=10):
        conditions, args = [], []
        for i, field in enumerate(KEYS):
            if evidence.get(field) is not None and normalize(evidence[field]):
                conditions.append(f"json_extract(identity_key,'$[{i}]')=?")
                args.append(normalize(evidence[field]))
        sql = "SELECT payload FROM card_catalog"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        with sqlite3.connect(self.path) as db:
            records = (CardRecord(**json.loads(row[0])) for row in db.execute(sql, args))
            return rank_candidates(records, evidence, limit)
