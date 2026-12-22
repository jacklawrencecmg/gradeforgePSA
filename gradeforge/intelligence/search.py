"""Read-only search over the active checklist, separate from OCR confidence."""
from array import array
from collections import defaultdict
import json
import re
import sqlite3
from functools import cached_property
from threading import Lock

from .taxonomy import norm

IDENTITY = ("subject", "aliases", "team", "year", "brand", "manufacturer", "domain",
            "product", "set", "release_id", "number")
PRINTING = ("subset", "insert", "parallel", "color", "finish", "pattern", "rarity",
            "language", "edition", "printing", "variation", "image_variation", "tier",
            "construction", "autograph", "memorabilia", "artwork", "channel", "print_run")


def words(text):
    return re.sub(r"\b0+(?=\d)", "", norm(text))


class ChecklistSearch:
    def __init__(self, catalog):
        self.catalog = catalog
        self.lock = Lock()

    @cached_property
    def rows(self):
        # Immutable catalog versions allow reuse without caching user queries.
        with sqlite3.connect(self.catalog.db) as db:
            result = []
            prefixes = defaultdict(lambda: array("I"))
            for (doc,) in db.execute("SELECT document FROM ci_variants WHERE id LIKE ?",
                                     (self.catalog.version + ":%",)):
                card = json.loads(doc)
                identity = words(" ".join(str(card[k]) for k in IDENTITY if card.get(k)))
                printing = words(" ".join(str(card[k]) for k in PRINTING if card.get(k)))
                result.append((card["variant_id"], " "+identity+" "+printing+" ",
                               " "+printing+" ", words(card["subject"]), words(card["number"])))
                # Only index catalog tokens. Exact matching and pagination below
                # are unchanged, including numbers, abbreviations and variant filters.
                for prefix in {token[:3] for token in result[-1][1].split() if len(token)>=3}:
                    prefixes[prefix].append(len(result)-1)
            return result, dict(prefixes)

    def search(self, text, variant="", offset=0):
        exact = re.search(r"#\s*([\w/-]+)", text)
        number = words(exact[1]) if exact else ""
        query = words(text)
        def tokens(s):
            return [" "+v+(" " if v.isdigit() else "") for v in set(s.split())]
        terms, filters = tokens(query), tokens(words(variant))
        if not (terms or filters):
            return {"total": 0, "items": []}
        with self.lock:
            rows, prefixes = self.rows
        buckets = [prefixes.get(t[1:4], ()) for t in terms+filters if len(t.strip())>=3]
        candidates = min(buckets, key=len) if buckets else range(len(rows))
        hits = []
        for index in candidates:
            key, full, printing, subject, num = rows[index]
            if number and number != num and number != num.split(" ")[0]:
                continue
            if all(t in full for t in terms) and all(t in printing for t in filters):
                hits.append((subject != query, not subject.startswith(query), subject, num, key))
        page = [row[-1] for row in sorted(hits)[offset:offset+10]]
        with sqlite3.connect(self.catalog.db) as db:
            marks = ",".join("?" for _ in page)
            cards = {key: json.loads(doc) for key, doc in db.execute(
                f"SELECT id,document FROM ci_variants WHERE id IN ({marks})", page)} if page else {}
        return {"total": len(hits), "items": [cards[key] for key in page]}
