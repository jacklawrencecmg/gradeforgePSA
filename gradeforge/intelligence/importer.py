"""Offline Topps publisher adapter. Never fetch user-supplied URLs or execute document content."""
import argparse
from collections import Counter
import hashlib
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile

from .catalog import Catalog, migrate
from .taxonomy import norm

# Only sections whose layout and meaning have been reviewed.
SECTIONS = {
    "tc24": {"BASE CARDS":"Base", "FUTURE STARS":"Future Stars",
             "TOPPS CHROME RADIATING ROOKIES":"Topps Chrome Radiating Rookies",
             "ULTRA VIOLET ALL STARS":"Ultra Violet All Stars", "STROKES":"Strokes",
             "SUMMERTIME IN THE PARK":"Summertime in the Park"},
    "bc25": {"BASE CARDS":"Base", "BOWMAN CHROME PROSPECTS":"Bowman Chrome Prospects",
             "BASE CARDS IMAGE VARIATIONS":"Image Variation",
             "BASE CARDS CHROME ROOKIE RED RC VARIATION":"Chrome Rookie Red RC Variation"},
    "ti25": {"BASE CARDS":"Base", "BASE CARDS SHORT PRINTS":"Short Print",
             "INCEPTION AUTOGRAPH PATCH CARDS":"Inception Autograph Patch Cards"},
    "sw23": {"CHARACTERS":"Characters", "CHARACTERS AUTOGRAPH PARALLEL":"Characters Autographs",
             "FIRST APPEARANCES SHORT PRINTS":"First Appearances",
             "MONIKERS":"Monikers", "JOURNEY OF GROGU":"Journey of Grogu"},
}


# Explicitly reviewed publisher headings with a single subject and team per row.
for release_id, headings in {
    "tc24": ("Chrome All Etch", "Chrome All Etch Rookie Rush", "Topps Chrome Expose",
             "Fanatical", "Helix", "Award Winners Variation", "Rookie Autographs",
             "Chrome Legend Autographs", "Future Stars Autographs",
             "Chrome All Etch Autographs", "Chrome All Etch Rookie Rush Autographs"),
    "bc25": ("Bowman Ascensions", "Bowman GPK", "Bowman Spotlights", "Etched In Glass Variation",
             "Rookie Color Run Variation", "International Refractor Variation", "Retrofractor Variation",
             "Rookie Short Print Image Variations", "It Came To The League", "Melt Mashers",
             "Max Volume", "Adios", "Chrome Rookie Autographs",
             "Prime Chrome Signatures", "Bowman Ascension Autographs"),
    "ti25": ("Rookie And Emerging Stars Autographs", "Inception Signings", "Dawn Of Greatness Autographs",
             "Inception Transformation Autographs", "Inception Molecular Autographs", "Inception Immersion Autographs"),
}.items():
    SECTIONS[release_id].update({heading.upper(): heading for heading in headings})


def validated_path(root, data, key):
    path = (root / key).resolve()
    if path.parent != root.resolve() or path.stat().st_size > 10000000:
        raise ValueError("Unexpected checklist path or size")
    if hashlib.sha256(path.read_bytes()).hexdigest() != data["sources"][key]["sha256"]:
        raise ValueError(f"Source changed, review before accepting: {key}")
    return path


def document(root, data, key):
    path = validated_path(root, data, key)
    return subprocess.check_output(["pdftotext", "-layout", str(path), "-"], timeout=20).decode()


def rows(text, release):
    text = re.sub(r"(?<=Strand)\n +(?=Cincinnati Reds)", "  ", text)
    teams = set(re.findall(r"  ([A-Za-z .]+?[®™])", text))
    teams = sorted({t.strip() for t in teams if "  " not in t.strip()}, key=len, reverse=True)
    section = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line in ("1989 TOPPS BASEBALL", "LETS GO!") or line.isupper() and re.fullmatch(r"[A-Z &-]+", line):
            section = SECTIONS[release].get(line)
            continue
        if not section:
            continue
        number, rest = line.split(None, 1)
        if not re.fullmatch(r"(?:[A-Z0-9]+-)?[A-Z0-9]+", number):
            raise ValueError(line)
        if release == "sw23" and section in ("First Appearances", "Monikers", "Journey of Grogu"):
            entry = dict(number=number, subject=rest.strip(), subset=section, insert=section,
                         variants=[{}], finish=["Chrome"])
            if section == "First Appearances":
                entry["variation"] = ["Short Print"]
            yield entry
            continue
        rookie = rest.endswith("Rookie")
        parts = re.split(r"\s{2,}", rest.removesuffix("Rookie").strip())
        if len(parts) != 2 and section != "Characters":
            value = rest.removesuffix("Rookie").strip()
            for team_name in teams:
                if value.endswith(" " + team_name):
                    parts = [value[:-len(team_name)].strip(), team_name]
                    break
        if len(parts) != 2:
            raise ValueError(line)
        name, team = parts
        entry = dict(number=number, subject=name, team=team.rstrip("®™"), subset=section, variants=[{}])
        if rookie:
            entry["rookie"] = True
        if release != "ti25":
            entry["finish"] = ["Chrome"]
        if section == "Characters Autographs":
            entry.update(aliases=[team], team=None, autograph="Autograph", parallel="Characters Autograph")
        elif section == "Characters":
            entry.update(subject=team, aliases=[name], team=None)
        elif section == "Base":
            entry["parallel"] = "Base"
        elif section == "Bowman Chrome Prospects":
            entry["prospect"] = True
        elif section == "Inception Autograph Patch Cards":
            entry.update(autograph="Autograph", memorabilia="Patch")
        elif section == "Short Print":
            entry["variation"] = [section]
        elif section == "Image Variation":
            entry.update(variation=[section], image_variation=section)
        elif section == "Chrome Rookie Red RC Variation":
            entry.update(parallel=section, color=["Red"])
        elif section.endswith(("Autographs", "Signatures", "Signings")):
            entry["autograph"] = "Autograph"
        elif "Variation" in section:
            entry["variation"] = [section]
            if "Image" in section:
                entry["image_variation"] = section
            elif section == "International Refractor Variation":
                entry.update(parallel="International Refractor", finish=["Chrome", "Refractor"])
        else:
            entry["insert"] = section
        yield entry


BANDAI_COUNTS = {"op01":121, "op02":121, "op03":123, **{f"op{i:02}":119 for i in range(4,13)}, "op13":120}


def bandai_op01(text, release="op01"):
    """Parse English Bandai identity rows. Image suffixes alone don't specify printings."""
    rarities = {"C":"Common", "UC":"Uncommon", "R":"Rare", "SR":"Super Rare",
                "SEC":"Secret Rare", "L":"Leader"}
    seen = set()
    for block in text.split('<dl class="modalCol" id="')[1:]:
        key, _, body = block.partition('"')
        if not re.fullmatch(release.upper() + r"-\d{3}", key):
            continue
        fields = re.findall(r"<span>([^<]+)</span>", body.split("</dt>",1)[0])
        name = re.search(r'<div class="cardName">([^<]+)</div>', body[:1500])
        if len(fields)!=3 or fields[0]!=key or not name or key in seen:
            raise ValueError("Ambiguous Bandai checklist entry")
        seen.add(key)
        yield dict(number=key, subject=unescape(name[1]).strip(), subset=None,
                   rarity=rarities[fields[1]], gameplay=fields[2].title(), variants=[{}])
    if seen != {f"{release.upper()}-{i:03}" for i in range(1,BANDAI_COUNTS[release]+1)}:
        raise ValueError(f"Incomplete {release.upper()} source")


def expand(data, root):
    for release in data["releases"]:
        key = release["id"]
        if key == "sv151":
            from .pokemon_import import english_151
            source = validated_path(root, data, "p151")
            release["entries"] = english_151(source.read_text(encoding="utf-8"), release["entries"])
        if key in BANDAI_COUNTS:
            source = validated_path(root, data, release["sources"][0])
            text = source.read_text(encoding="utf-8")
            if key != "op01":
                product = validated_path(root, data, release["sources"][1]).read_text(encoding="utf-8")
                title = re.search(r'<option value="5691'+key[2:]+r'" selected>.*?&gt;-(.+?)- \[OP-'+key[2:]+r'\]', text)
                if not title or norm(unescape(title[1])) != norm(release["set"]):
                    raise ValueError("Publisher set mismatch")
                if not re.search(r'\w+ \d{1,2}, '+str(release["year"]), product):
                    raise ValueError("Publisher year mismatch")
            release["entries"] = list(bandai_op01(text, key))
        if key not in SECTIONS:
            continue
        text = document(root, data, release["sources"][0])
        old = {(e["subset"], e["number"]): e for e in release["entries"]}
        seen = set()
        for item in rows(text, key):
            identifier = item["subset"], item["number"]
            if identifier in seen:
                raise ValueError(f"Duplicate {key} {identifier}")
            seen.add(identifier)
            if identifier in old:
                prior = old[identifier]
                if norm(prior["subject"]) != norm(item["subject"]):
                    raise ValueError(f"Conflict {key} {identifier} {item['subject']}")
                item.update(prior)
            old[identifier] = item
        release["entries"] = list(old.values())
        if key == "tc24":
            odds = document(root, data, "odds.pdf")
            # Release-level options never imply that every player has each parallel.
            release["base_options"] = sorted(set(re.findall(r"^BASE CARDS (.+?)\s{2,}", odds, re.M)))
            if len(release["base_options"]) != 35:
                raise ValueError("Unexpected odds table")
    return data


def coverage(db, version):
    with sqlite3.connect(db) as c:
        groups = c.execute("""SELECT document FROM ci_variants WHERE id LIKE ?""", (version + ":%",))
        counts = Counter()
        for (payload,) in groups:
            card = json.loads(payload)
            counts[tuple(card.get(k) for k in ("manufacturer","year","product","set","subset","parallel",
                                                "variant_scope","verification"))] += 1
    fields = ("manufacturer","year","product","set","subset","parallel","scope","evidence")
    return [dict(zip(fields, key), count=n) for key, n in counts.items()]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("--pdf-dir", type=Path)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--database", type=Path)
    cli.add_argument("--mtg-dir", type=Path)
    cli.add_argument("--reviewed-on")
    cli.add_argument("--version")
    args = cli.parse_args()
    data = json.loads(args.manifest.read_text())
    if args.mtg_dir:
        from .mtg_import import import_folder
        if not args.reviewed_on or not args.version or not args.output or args.database:
            cli.error("Stage MTG sets using --reviewed-on --version --output without --database")
        data = import_folder(data, args.mtg_dir, args.reviewed_on, args.version)
    if args.pdf_dir:
        expand(data, args.pdf_dir)
    with tempfile.TemporaryDirectory() as folder:
        db = args.database or Path(folder) / "validate.db"
        migrate(db, data)
        catalog = Catalog(db, data["version"])
        print(json.dumps(dict(version=catalog.version, counts=catalog.counts,
                              coverage=coverage(db, catalog.version)), indent=2))
    if args.output:
        tmp = args.output.with_suffix(".pending")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
        tmp.replace(args.output)


if __name__ == "__main__":
    main()
