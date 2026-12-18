"""Release-scoped card catalog. No inferred checklist entries or calibrated probabilities."""
from dataclasses import dataclass
from urllib.parse import urlsplit
import re
import unicodedata

def normalize(value):
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKC", str(value)).casefold()))

@dataclass(frozen=True)
class CardRecord:
    record_id: str
    manufacturer: str
    year: int
    product: str
    set_name: str
    card_number: str
    subject: str
    parallel: str
    source_url: str
    finish: str = ""
    pattern: str = ""
    rarity: str = ""
    construction: str = ""
    print_run: int | None = None

    def __post_init__(self):
        for field in ("record_id", "manufacturer", "product", "set_name", "card_number", "subject", "parallel"):
            if not normalize(getattr(self, field)):
                raise ValueError(f"Missing {field}")
        if type(self.year) is not int or not 1800 <= self.year <= 2100:
            raise ValueError("Invalid release year")
        source = urlsplit(self.source_url)
        if source.scheme != "https" or not source.hostname or source.username or source.password:
            raise ValueError("HTTPS source required")
        if self.print_run is not None and (type(self.print_run) is not int or self.print_run < 1):
            raise ValueError("Invalid print run")

WEIGHTS = {"manufacturer": 2, "year": 3, "product": 4, "set_name": 3,
           "card_number": 5, "subject": 5, "parallel": 6, "print_run": 4}

def rank_candidates(records, evidence, limit=10):
    """Exact normalized field matching; missing evidence never establishes identity."""
    if limit < 1:
        raise ValueError("limit must be positive")
    observed = {k: normalize(v) for k, v in evidence.items()
                if k in WEIGHTS and v is not None and normalize(v)}
    if not observed:
        return {"status": "insufficient_evidence", "candidates": []}
    candidates = []
    for record in records:
        matches, unknown, conflicts = [], [], []
        for field, value in observed.items():
            actual = getattr(record, field)
            if actual is None or not normalize(actual):
                unknown.append(field)
            elif normalize(actual) == value:
                matches.append(field)
            else:
                conflicts.append(field)
        if conflicts or not matches:
            continue
        score = sum(WEIGHTS[k] for k in matches)
        candidates.append({"record_id": record.record_id, "score": score,
                           "matched_fields": matches, "unknown_fields": unknown,
                           "source_url": record.source_url})
    candidates.sort(key=lambda c: (-c["score"], c["record_id"]))
    return {"status": "candidates" if candidates else "no_match",
            "candidates": candidates[:limit], "total_candidates": len(candidates),
            "score_type": "uncalibrated_evidence_weight",
            "identity_verified": False}
