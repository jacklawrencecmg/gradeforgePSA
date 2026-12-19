"""Import reviewed Pokemon checklist transcriptions, without guessing reverse variants.

CSV columns: number,subject,rarity,finish. One row per documented printing.
The original publisher document must be retained separately for audit.
"""
import csv
import hashlib
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
from .taxonomy import RARITIES, values

def add_release(manifest, *, csv_path, source_path, source_url, release_id,
                set_name, year, version, language="English", verified_on):
    if version == manifest["version"]:
        raise ValueError("New catalog version required")
    if any(r["id"] == release_id for r in manifest["releases"]):
        raise ValueError("Release already exists; review merge separately")
    url = urlparse(source_url)
    if url.scheme != "https" or url.hostname not in ("assets.pokemon.com", "www.pokemon.com"):
        raise ValueError("Official Pokemon source required")
    date.fromisoformat(verified_on)
    raw = Path(source_path).read_bytes()
    if not raw or len(raw) > 20_000_000:
        raise ValueError("Invalid source document")
    entries = {}
    with Path(csv_path).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            number, subject, rarity, finish = (row[k].strip() for k in ("number","subject","rarity","finish"))
            if not number or not subject or rarity not in values(RARITIES["Pokémon"]):
                raise ValueError("Invalid checklist row")
            entry = entries.setdefault(number, dict(number=number, subject=subject, rarity=rarity, variants=[]))
            if (entry["subject"], entry["rarity"]) != (subject, rarity):
                raise ValueError("Conflicting identity")
            variant = {"finish":[finish]} if finish else {}
            if variant in entry["variants"]:
                raise ValueError("Duplicate printing")
            entry["variants"].append(variant)
    if not entries:
        raise ValueError("Empty checklist")
    import copy
    result = copy.deepcopy(manifest)
    key = "pokemon-" + release_id
    if key in result["sources"]:
        raise ValueError("Duplicate source key")
    result["sources"][key] = dict(url=source_url, sha256=hashlib.sha256(raw).hexdigest(),
                                  type="publisher", verified_on=verified_on)
    result["releases"].append(dict(id=release_id, sources=[key], year=year,
        manufacturer="The Pokémon Company International", brand="Pokémon",
        product="Pokémon TCG", domain="Pokémon", set=set_name,
        language=language, entries=list(entries.values())))
    result["version"] = version
    return result


def english_151(text, existing):
    """Read the pinned English checklist only, excluding the separate promotion table."""
    import re
    from html import unescape

    prior = {entry["number"]: entry for entry in existing}
    records = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) != 5 or "Promotion" not in cells[4]:
            continue
        number = cells[0].strip()
        if not re.fullmatch(r"\d{3}/165", number):
            continue
        title = re.search(r'title="([^"]+) \(151 (\d+)\)"', cells[2])
        if not title:
            continue
        rarity = re.search(r'alt="([^"]+)"', cells[3])
        if (not rarity or rarity[1] not in values(RARITIES["Pokémon"])
                or int(title[2]) != int(number[:3]) or number in records):
            raise ValueError("Invalid or duplicate English checklist entry")
        name = unescape(title[1])
        record = dict(prior.get(number, dict(number=number, subject=name, variants=[{}])))
        if record["subject"] != name or record.get("rarity", rarity[1]) != rarity[1]:
            raise ValueError("Conflicting English checklist entry")
        record["rarity"] = rarity[1]
        records[number] = record
    if set(records) != {f"{i:03d}/165" for i in range(1,208)} or prior.keys() - records.keys():
        raise ValueError("Incomplete English 151 checklist")
    return list(records.values())
