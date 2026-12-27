"""Versioned, additive catalog migrations. Only reviewed files enter the master catalog."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import tempfile
import time
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from .taxonomy import (MANUFACTURERS, PRODUCTS, DOMAINS, TERMS, RARITIES, GAME_FINISHES, norm, values)
from .profiles import PROFILES

ROOT = Path(__file__).parent
ATTRS = ("finish", "color", "pattern", "parallel", "edition", "printing", "construction", "channel",
         "autograph", "memorabilia", "variation", "artwork", "rarity", "tier", "gameplay", "image_variation", "insert")
FIELDS = ("manufacturer", "brand", "product", "domain", "year", "season", "language", "set", "subset",
          "subject", "team", "number", "rookie", "prospect", "first_bowman", "print_run", "serial_number",
          "thickness_pt", "width_mm", "height_mm", *ATTRS)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@lru_cache(maxsize=1)
def manifest():
    return json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))


def _terms():
    for kind, names in TERMS.items():
        scope = "Pokémon" if kind in ("era", "gameplay") else ""
        for name in names:
            yield kind, scope, name, norm(name)
    for kind, table in (("rarity", RARITIES), ("game_finish", GAME_FINISHES)):
        for game, text in table.items():
            for name in values(text):
                yield kind, game, name, norm(name)


def _install(c, data):
    version = data["version"]
    if not re.fullmatch(r"[0-9A-Za-z.-]{1,64}", version):
        raise ValueError("Invalid catalog version")
    stamp = digest(data)
    exists = c.execute("SELECT digest FROM ci_versions WHERE version=?", (version,)).fetchone()
    if exists and exists[0] != stamp:
        raise ValueError("A published catalog version cannot be modified in place")
    if not exists:
        c.execute("INSERT INTO ci_versions VALUES (?,?,?,2)", (version, stamp, time.time()))
    for table, names in (("ci_manufacturers", MANUFACTURERS), ("ci_domains", DOMAINS),
                         ("ci_brands", set(MANUFACTURERS) | set(PRODUCTS))):
        c.executemany(f"INSERT OR IGNORE INTO {table} VALUES (?)", [(n,) for n in names])
    c.executemany("INSERT OR IGNORE INTO ci_products VALUES (?,?,?)",
                  [(b+'/'+p,b,p) for b, prods in PRODUCTS.items() for p in prods])
    c.executemany("INSERT OR IGNORE INTO ci_terms VALUES (?,?,?,?)", _terms())
    c.executemany("INSERT OR IGNORE INTO ci_profiles VALUES (?,?)",
                  [(k,json.dumps(v)) for k,v in PROFILES.items()])
    # Discovery vocabulary is additive even when the immutable manifest is unchanged.
    if exists:
        return
    for key, src in data["sources"].items():
        url = urlparse(src["url"])
        if (url.scheme != "https" or not url.hostname or url.username or url.password
                or not re.fullmatch("[0-9a-f]{64}", src["sha256"]) or src["type"] not in ("publisher","reference","licensed")):
            raise ValueError("Invalid source reference")
        date.fromisoformat(src["verified_on"])
        c.execute("INSERT OR IGNORE INTO ci_sources VALUES (?,?,?,?,?)",
                  (digest(src),src["url"],src["sha256"],src["type"],src["verified_on"]))
    for item in data.get("brand_history", []):
        c.execute("INSERT OR IGNORE INTO ci_ownership VALUES (?,?,?,?,?)",
                  (item["brand"],item["owner"],item.get("from_year"),item.get("through_year"),
                   digest(data["sources"][item["source"]])))
    for release in data["releases"]:
        rid = version + ":" + release["id"]
        product = release["brand"] + "/" + release["product"]
        c.execute("INSERT INTO ci_releases VALUES (?,?,?,?,?,?,?,?)",
                  (rid,version,release["manufacturer"],product,release["domain"],release["year"],
                   release.get("season"),release.get("language")))
        sources = [data["sources"][k] for k in release["sources"]]
        if not sources or not release["entries"]:
            raise ValueError("Every release requires documented entries")
        c.executemany("INSERT INTO ci_release_sources VALUES (?,?)", [(rid,digest(s)) for s in sources])
        for option in release.get("base_options", []):
            words = option.title().split()
            color = words[0] if words[0] in TERMS["color"] else None
            pattern = next((v for v in TERMS["pattern"] if norm(v) == norm(words[-1])), None)
            finish = "Refractor" if words[-1] == "Refractor" else None
            c.execute("INSERT INTO ci_release_options VALUES (?,?,?,?,?,?,?)",
                      (rid,"Base",option,color,pattern,finish,digest(sources[1])))
        sid = rid + "/" + release["set"]
        c.execute("INSERT INTO ci_sets VALUES (?,?,?)", (sid, rid, release["set"]))
        for entry in release["entries"]:
            _entry(c, release, entry, sid, sources, version)


def _entry(c, release, entry, sid, sources, version):
    subset = entry.get("subset")
    subid = sid + "/" + subset if subset else None
    if subid:
        c.execute("INSERT OR IGNORE INTO ci_subsets VALUES (?,?,?)", (subid,sid,subset))
    subject, game = entry["subject"], release["domain"]
    person = digest([game, norm(subject), entry.get("subject_key")])
    c.execute("INSERT OR IGNORE INTO ci_subjects VALUES (?,?,?)", (person,subject,game))
    uid = digest([release["id"],release["set"],subset,person,entry["number"],entry.get("insert")])[:24]
    cid = version + ":" + uid
    c.execute("INSERT INTO ci_identities VALUES (?,?,?,?,?,?,?,?,?,?)", (cid,person,sid,subid,entry["number"],
              entry.get("team"),entry.get("rookie"),entry.get("prospect"),entry.get("first_bowman"),entry.get("insert")))
    status = "publisher_checklist" if sources[0]["type"] == "publisher" else "referenced_checklist"
    c.execute("INSERT INTO ci_checklist VALUES (?,?,?)", (cid,digest(sources[0]),status))
    aliases = [subject, *entry.get("aliases", [])]
    c.executemany("INSERT OR IGNORE INTO ci_aliases VALUES (?,?)", [(norm(a),cid) for a in aliases if norm(a)])
    variants = release["groups"][entry["group"]] if entry.get("group") else entry["variants"]
    if not variants:
        raise ValueError("Missing variant information")
    for variant in variants:
        combined = {**release, **entry, **variant}
        row = {k:combined.get(k) for k in FIELDS}
        if row["rarity"] and game in RARITIES and row["rarity"] not in values(RARITIES[game]):
            raise ValueError("Rarity outside game vocabulary")
        variant_key = digest({k:row[k] for k in (*ATTRS,"print_run","serial_number")})[:18]
        vid = cid + ":" + variant_key
        doc = dict(row,card_id=uid,variant_id=vid,release_id=release["id"],aliases=aliases,
                   catalog_version=version,verification=status,last_verified=min(s["verified_on"] for s in sources),
                   official_checklist=sources[0]["url"] if sources[0]["type"]=="publisher" else None,
                   sources=[s["url"] for s in sources],variant_scope="release" if entry.get("group") else "entry")
        if "reference_numbers" in variant:
            doc["reference_numbers"] = variant["reference_numbers"]
        c.execute("INSERT INTO ci_variants VALUES (?,?,?,?,?,?,?,?,?)",
                  (vid,cid,variant_key,row["print_run"],row["serial_number"],row["thickness_pt"],
                   row["width_mm"],row["height_mm"],json.dumps(doc,ensure_ascii=False)))
        for field in ATTRS:
            raw = row[field]
            for name in (raw if isinstance(raw,list) else [raw]):
                if not name:
                    continue
                scope = game if field in ("rarity","gameplay") else ""
                c.execute("INSERT OR IGNORE INTO ci_terms VALUES (?,?,?,?)", (field,scope,name,norm(name)))
                c.execute("INSERT INTO ci_attributes VALUES (?,?,?,?)", (vid,field,scope,name))
        for ref in variant.get("references", []):
            if ref["side"] not in ("front","back") or not re.fullmatch("[0-9a-f]{16}",ref["fingerprint"]):
                raise ValueError("Invalid reference fingerprint")
            c.execute("INSERT INTO ci_references VALUES (?,?,?,?)",
                      (vid,digest(sources[ref["source_index"]]),ref["side"],ref["fingerprint"]))


def _snapshot_before_upgrade(db, connection, version):
    """Capture a consistent, private SQLite snapshot before changing an existing app DB."""
    if Path(db).name != "gradeforge.sqlite3":
        return
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='ci_versions'").fetchone():
        return
    if connection.execute("SELECT 1 FROM ci_versions WHERE version=?", (version,)).fetchone():
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ci_visual_vectors'").fetchone():
            return
        version += "-precision-schema"
    folder = Path(db).parent / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / ("before-" + digest(version)[:16] + ".sqlite3")
    with tempfile.TemporaryDirectory(dir=folder) as private:
        pending = Path(private) / "snapshot.sqlite3"
        pending.touch(mode=0o600)
        with sqlite3.connect(pending) as copy:
            connection.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Backup verification failed")
        copy.close()
        pending.replace(target)


def migrate(db, data=None):
    """All DDL and seeds commit together, including on an empty volume or repeat startup."""
    with sqlite3.connect(db,timeout=25) as c:
        if data is None:
            _snapshot_before_upgrade(db, c, manifest()["version"])
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript("BEGIN IMMEDIATE;\n" + (ROOT / "schema.sql").read_text(encoding="utf-8"))
        _install(c, manifest() if data is None else data)


class Catalog:
    def __init__(self, db, version=None):
        self.db = str(db)
        self.version = version or manifest()["version"]
        with sqlite3.connect(self.db) as c:
            from .references import ArtworkIndex
            self.artwork = ArtworkIndex(c, self.version)
            self.options = {}
            for rid, name, color, pattern, finish in c.execute(
                    "SELECT release_id,parallel,color,pattern,finish FROM ci_release_options WHERE release_id LIKE ?",
                    (self.version+":%",)):
                self.options.setdefault(rid.split(":",1)[1], []).append((name,color,pattern,finish))
            self.names = frozenset(r[0] for r in c.execute("SELECT DISTINCT alias FROM ci_aliases"))
            self.references = list(c.execute("SELECT variant,side,fingerprint FROM ci_references WHERE variant LIKE ?",
                                             (self.version+":%",)))
            self.reference_index = {}
            for key, side, fp in self.references:
                for bucket in self._buckets(side,int(fp,16)):
                    self.reference_index.setdefault(bucket,[]).append((key,int(fp,16)))
            self.counts = {key:c.execute(f"SELECT count(*) FROM ci_{key}").fetchone()[0]
                           for key in ("manufacturers","products","brands","domains","terms","profiles","sources")}
            for kind in ("parallel","finish","construction","rarity","insert"):
                self.counts[kind] = c.execute("SELECT count(*) FROM ci_terms WHERE kind=?", (kind,)).fetchone()[0]
            for key,sql in {
                "release_options":"SELECT count(*) FROM ci_release_options WHERE release_id LIKE ?||':%'",
                "releases":"SELECT count(*) FROM ci_releases WHERE version=?",
                "checklist":"SELECT count(*) FROM ci_checklist WHERE identity LIKE ?||':%'",
                "variants":"SELECT count(*) FROM ci_variants WHERE id LIKE ?||':%'",
                "represented_manufacturers":"SELECT count(DISTINCT manufacturer) FROM ci_releases WHERE version=?",
                "represented_products":"SELECT count(DISTINCT product) FROM ci_releases WHERE version=?",
            }.items():
                self.counts[key] = c.execute(sql,(self.version,)).fetchone()[0]

    @lru_cache(maxsize=512)
    def lookup(self, alias):
        with sqlite3.connect(self.db) as c:
            return tuple(json.loads(v[0]) for v in c.execute(
                """SELECT v.document FROM ci_aliases a JOIN ci_variants v ON v.identity=a.identity
                   WHERE a.alias=? AND a.identity LIKE ? ORDER BY v.id LIMIT 150""",(alias,self.version+":%")))

    def get(self, key):
        with sqlite3.connect(self.db) as c:
            row = c.execute("SELECT document FROM ci_variants WHERE id=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    @staticmethod
    def _buckets(side, value):
        # At most five bit errors leave at least one of six disjoint bands intact.
        for shift in range(0,64,11):
            yield side,shift,(value >> shift) & 2047

    def reference_matches(self, fingerprints):
        hits=set()
        for side,fp in fingerprints.items():
            value=int(fp,16)
            for bucket in self._buckets(side,value):
                for key,ref in self.reference_index.get(bucket,()):
                    if (ref ^ value).bit_count()<=5:
                        hits.add(key)
        return hits

    def find(self, text, fingerprints=None):
        # Foil is also a Magic card. A compound finish is not a second subject.
        subject_text = re.sub(r"\b(?:non|traditional|etched|surge)[ -]+foil\b", " ", norm(text))
        words = subject_text.split()[:700]
        names = {" ".join(words[i:i+n]) for i in range(len(words)) for n in range(1,7)}
        rows = {r["variant_id"]:r for a in sorted(names & self.names)[:15] for r in self.lookup(a)}
        # Publisher codes carry their release prefix. A number-only match can
        # offer candidates but cannot satisfy the photographed subject gate.
        codes = sorted(set(re.findall(r"\bOP[0-9]{2}-[0-9]{3}\b", text.upper())))[:8]
        for numerator, denominator in re.findall(r"(?<!\w)([0-9]{1,3})\s*/\s*([0-9]{2,3})(?!\w)", text)[:4]:
            codes.extend([f"{int(numerator):03d}/{denominator}", f"{int(numerator)}/{denominator}"])
        if codes:
            with sqlite3.connect(self.db) as c:
                for code in dict.fromkeys(codes):
                    for (doc,) in c.execute("""SELECT v.document FROM ci_identities i
                            JOIN ci_variants v ON v.identity=i.id
                            WHERE i.number=? AND i.id LIKE ? LIMIT 25""",(code,self.version+":%")):
                        item=json.loads(doc)
                        rows[item["variant_id"]]=item
        for key in sorted(self.reference_matches(fingerprints or {})):
            if key not in rows:
                rows[key] = self.get(key)
        return list(rows.values())
