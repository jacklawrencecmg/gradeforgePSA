"""Import reviewed MTGJSON paper sets. See MTGJSON-LICENSE.txt.

Only facts are retained. Reference IDs on pre-Exodus cards are not
photographable collector numbers. Group indistinguishable art printings.
"""
import hashlib
import json
import re
from datetime import date

GAME = "Magic: The Gathering"
FINISH = {"foil": "Traditional Foil", "nonfoil": "Non-Foil", "etched": "Etched Foil"}
RARITY = {"common": "Common", "uncommon": "Uncommon", "rare": "Rare", "mythic": "Mythic Rare"}


PAIRED = {"transform", "modal_dfc", "flip", "adventure"}


def parse(raw, code, reviewed):
    if len(raw) > 10_000_000 or not re.fullmatch("[A-Z0-9]{3}", code):
        raise ValueError("Invalid set file")
    doc = json.loads(raw)
    data = doc["data"]
    issued = date.fromisoformat(data["releaseDate"])
    if (data["code"] != code or not data["name"].strip() or data.get("isOnlineOnly")
            or not issued <= date.fromisoformat(doc["meta"]["date"]) <= date.fromisoformat(reviewed)):
        raise ValueError("Check set or release date")
    cards = {}
    for card in data["cards"]:
        num = card["number"]
        faces = cards.setdefault(num, {})
        side = card.get("side")
        if (not num.strip() or side in faces or not card["name"].strip()
                or card["layout"] not in {"normal", "split", *PAIRED} or card["setCode"] != code
                or not card["finishes"] or len(set(card["finishes"])) != len(card["finishes"])):
            raise ValueError("Malformed or duplicate card")
        faces[side] = card
    if not cards or len(cards) != data["totalSetSize"]:
        raise ValueError("Incomplete set")
    entries = {}
    for ref, faces in cards.items():
        card = next(iter(faces.values()))
        expected = {"a", "b"} if card["layout"] != "normal" else {None}
        if set(faces) != expected or any(
                face[k] != card[k] for face in faces.values()
                for k in ("name", "language", "finishes", "rarity", "layout", "availability")):
            raise ValueError("Conflicting or missing face")
        aliases = []
        if card["layout"] in PAIRED:
            aliases = [faces[side].get("faceName") for side in ("a", "b")]
            if (not all(isinstance(v, str) and v.strip() for v in aliases)
                    or aliases[0] == aliases[1] or " // ".join(aliases) != card["name"]):
                raise ValueError("Invalid printed face names")
        if card["language"] != "English" or "paper" not in card["availability"]:
            continue
        number = ref.removesuffix("★") if issued >= date(1998, 6, 15) else None
        name = card["name"]
        rarity = RARITY[card["rarity"]]
        entry = entries.setdefault((name, number), dict(subject=name, number=number,
            variants=[]))
        if aliases:
            entry["aliases"] = aliases
        for finish in sorted(card["finishes"]):
            label = [FINISH[finish]]
            variant = next((v for v in entry["variants"] if v["finish"] == label and v["rarity"] == rarity), None)
            if variant is None:
                variant = dict(finish=label, rarity=rarity, reference_numbers=[])
                entry["variants"].append(variant)
            variant["reference_numbers"].append(ref)
    if not entries:
        raise ValueError("No English paper records")
    source = dict(type="reference", url=f"https://mtgjson.com/api/v5/{code}.json",
                  sha256=hashlib.sha256(raw).hexdigest(), verified_on=reviewed)
    release = dict(id=code.lower(), sources=[code+".json"], year=issued.year,
                   manufacturer="Wizards of the Coast", brand=GAME, domain=GAME,
                   product=GAME, set=data["name"], language="English", entries=list(entries.values()))
    return source, release


def import_folder(manifest, folder, reviewed, version):
    """Stage a new snapshot, never overwrite a changed or conflicting source."""
    import copy
    if version == manifest["version"]:
        raise ValueError("New version required")
    result = copy.deepcopy(manifest)
    by_id = {r["id"]: r for r in result["releases"]}
    changed = False
    for path in sorted(folder.glob("*.json")):
        if path.is_symlink() or path.stat().st_size > 10_000_000:
            raise ValueError("Unexpected source file")
        source, release = parse(path.read_bytes(), path.stem, reviewed)
        prior = by_id.get(release["id"])
        if prior or path.name in result["sources"]:
            if (prior and path.name in prior["sources"]
                    and result["sources"][path.name]["sha256"] == source["sha256"]):
                continue
            raise ValueError(f"Review required for changed release {path.name}")
        if any(r["domain"] == GAME and r["set"] == release["set"] for r in by_id.values()):
            raise ValueError("Duplicate set under different ID")
        result["sources"][path.name] = source
        result["releases"].append(release)
        by_id[release["id"]] = release
        changed = True
    if changed:
        result["version"] = version
    return result
