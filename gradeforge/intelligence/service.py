"""One card identity for the report, inspection policy and user-initiated economics."""
from __future__ import annotations

from typing import Protocol
from .catalog import FIELDS, Catalog, migrate
from .identify import identify, inspect, rank, FIELDS_SCORED
from .market import query
from .taxonomy import norm


class CatalogProvider(Protocol):
    def find(self, text, fingerprints=None) -> list[dict]: ...
    def get(self, key) -> dict | None: ...


PROVIDERS = {
    "local":"Reviewed, versioned checklist records and aliases",
    "eBay":"Active fixed-price offers only when operator-authorized",
    "TCGplayer":"Unavailable. New API access closed. No approved integration established.",
    "Pokémon TCG API":"Unavailable. Deprecated, registration closed.",
    "Scryfall":"Unavailable. No production usage approval established.",
    "licensed_sales":"Unavailable. No completed-transaction feed configured.",
}


def attach_confidence(result):
    rec = result.get("identification")
    if not rec:
        return
    scores = rec["confidence"]
    scores["photo_quality"] = next((f["score"] for f in result["analysis_confidence"].get("breakdown",[])
                                    if f["id"] == "image_quality"), None)
    for key in ("centering","corners","edges","surface","structural_integrity","defect_detection",
                "front_surface","back_surface","front_geometry","back_geometry"):
        category=result["analysis_confidence"].get("categories",{}).get(key,{})
        scores[key]=category.get("confidence") if category.get("evaluated",1) else None
    scores["condition"] = result["analysis_confidence"].get("score")
    # Only validated model probabilities may be shown as probabilities.
    scores["projected_grade"] = None
    scores["market"] = None
    rec["market_query"]=None if rec["requires_confirmation"] else query(rec["identity"])
    rec["grade_confidence_note"]="Independent grade estimate. No calibrated point-grade probability."
    rec["market_confidence_note"]="A listing match is not evidence of a completed sale."


class Intelligence:
    def __init__(self, db):
        migrate(db)
        self.catalog = Catalog(db)

    def inspect_primary(self, rect, quality, checks):
        """Choose a reading direction without combining OCR from different rotations."""
        import cv2
        import time
        started = time.monotonic()
        side = {"ok":True, "quality":quality, "view_analysis":[{"checks":checks}]}
        # Use a unique fingerprint orientation as the first OCR direction.
        # This also recovers upside-down visual suggestions when OCR is offline.
        # The original rectification and the grading coordinate frame stay intact.
        from .references import fingerprint
        turns = ((180, cv2.ROTATE_180), (90, cv2.ROTATE_90_CLOCKWISE),
                 (270, cv2.ROTATE_90_COUNTERCLOCKWISE))
        initial = 0
        if self.catalog.references and quality.get("sharpness_var", 0) >= 20 and rect.shape[1] >= 350:
            orientations = []
            for degrees, turn in ((0, None), *turns):
                fp = fingerprint(rect if turn is None else cv2.rotate(rect, turn))
                if self.catalog.reference_matches({"front": fp, "back": fp}):
                    orientations.append((degrees, turn))
            if len(orientations) == 1 and orientations[0][0]:
                initial, turn = orientations[0]
                rect = cv2.rotate(rect, turn)
        text, info = inspect(side, rect, self.catalog.artwork)
        info["reading_rotation"] = initial
        if info.get("ocr") != "evaluated":
            return text, info

        def strength(text):
            words = norm(text).split()[:700]
            names = {" ".join(words[i:i+n]) for i in range(len(words)) for n in range(1,7)}
            if names & self.catalog.names:
                return 2
            # Retain useful reverse identifiers even when a subject is absent.
            from .recognition import extract
            parsed = extract(text)
            return int(any(parsed.get(k) for k in ("number", "manufacturer", "year", "product")))

        best = strength(text)
        for degrees, turn in turns:
            if best == 2 or time.monotonic()-started > 1.5:
                break
            candidate, other = inspect(side, cv2.rotate(rect, turn), self.catalog.artwork)
            score = strength(candidate)
            if score > best:
                text, info, best = candidate, other, score
                info["reading_rotation"] = (initial + degrees) % 360
        return text, info

    def analyze(self, jobs, label):
        return identify(self.catalog, jobs, label)

    def lookup(self,text):
        return rank(self.catalog,{"label":text})

    def corrected(self, previous, variant_id, edits):
        original = previous.get("identity") or {}
        selected = self.catalog.get(variant_id) if variant_id else None
        if variant_id and not selected:
            raise ValueError("Unknown catalog variant")
        if selected and selected["catalog_version"]!=self.catalog.version:
            raise ValueError("Choose an entry from the current catalog")
        card = dict(selected or original)
        changed = {}
        for key,value in edits.items():
            if key not in FIELDS:
                raise ValueError("Unsupported identity field")
            if key in ("year","serial_number","print_run"):
                if value is not None and (type(value) is not int or not 1<=value<=999999):
                    raise ValueError("Invalid year or serial number")
                if key=="year" and value and not 1800<=value<=2100:
                    raise ValueError("Invalid release year")
            elif key in ("rookie","prospect","first_bowman"):
                if type(value) is not bool and value is not None:
                    raise ValueError("Invalid designation")
            elif key in ("thickness_pt","width_mm","height_mm"):
                raise ValueError("Dimensions require a verified source")
            else:
                if value is not None and (not isinstance(value,str) or len(value)>120 or not value.isprintable()):
                    raise ValueError("Invalid card detail")
                value=(value or "").strip() or None
                if key in ("finish","construction","pattern","color","variation") and value:
                    value=[v.strip() for v in value.split(",") if v.strip()]
            if card.get(key)!=value:
                changed[key]=value
        # Replace, do not silently carry over another card's rarity or printing.
        if set(changed)-{"serial_number"}:
            card={k:None for k in FIELDS}
            for key in edits:
                card[key]=changed.get(key,(selected or original).get(key))
            card.update(verification="collector_only",sources=[],aliases=[card["subject"]] if card["subject"] else [])
        else:
            card.update(changed)
        if not card.get("subject") or not norm(card["subject"]):
            raise ValueError("Enter a card subject or select a catalog record")
        if card.get("serial_number") and (not card.get("print_run") or card["serial_number"]>card["print_run"]):
            raise ValueError("The serial numerator must fit the documented print run")
        if not selected and not edits:
            raise ValueError("Confirm a record or supply a correction")
        return {"status":"confirmed","requires_confirmation":False,"identity":card,"alternatives":[],
                "catalog_version":self.catalog.version,"revision":previous["revision"]+1,
                "unresolved":[k for k in ("number","year","product","manufacturer","finish","parallel") if not card.get(k)],
                "confidence":dict.fromkeys((*FIELDS_SCORED,"identity","probability"),None) | {"calibrated":False},
                "methodology":"Collector confirmation for this report only. No probability assigned.",
                "evidence":{"collector_confirmed":True,"replaces":previous["revision"],"edited":list(changed)},
                "latency_ms":previous.get("latency_ms")}
