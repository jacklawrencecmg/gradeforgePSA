"""Rank reviewed checklist records without turning similarity into a grade or sales probability."""
from __future__ import annotations

import os
import time

import cv2

from ..card_intelligence import read_rect, read_identity_regions
from .references import fingerprint, descriptor, compare
from .recognition import contains, extract, number_in, numkey
from .taxonomy import norm

WEIGHTS = dict(subject=22, number=22, year=12, product=13, manufacturer=5, set=6, language=5,
               parallel=12, finish=6, serial=6, edition=9, insert=10, tier=8, rarity=6, artwork=4,
               autograph=5, memorabilia=5, color=2, pattern=4, construction=4, first_bowman=5, reference=12, subset=13, image_variation=13)
MATERIAL = ("subset","variation","image_variation","parallel","finish","edition","language","insert","tier","print_run","autograph",
            "memorabilia","artwork","rarity","number","product","year","subject","set","color","pattern")
FIELDS_SCORED = ("manufacturer","product","year","subject","number","parallel","finish","serial")
METHOD = "Checklist evidence v2. Weighted agreement, explicit contradictions and top-two separation. Scores are not probabilities."


def limits():
    try:
        lo,hi = (int(os.getenv("GRADEFORGE_ID_"+key,default)) for key,default in (("MODERATE","40"),("HIGH","78")))
        if 0 < lo < hi <= 100:
            return lo,hi
    except ValueError:
        pass
    return 40,78


def seq(v):
    return v if isinstance(v,list) else [v] if v is not None else []


def game_conflict(domain, observed):
    return any(d!=domain for d in observed)


def _matches(card, text, raw, evidence):
    yes, no = set(), set()
    if any(contains(text,a) for a in card["aliases"]):
        yes.add("subject")
    if number_in(raw,card["number"]):
        yes.add("number")
    if evidence["number"] and any(numkey(n)!=numkey(card["number"]) for n in evidence["number"]):
        no.add("number")
    if card["subset"] and contains(text, card["subset"]):
        yes.add("subset")
    if "Image Variation" in evidence["variation"]:
        (yes if card.get("image_variation") else no).add("image_variation")
    if card["set"] and contains(text,card["set"]):
        yes.add("set")
    if contains(text,card["manufacturer"]) or contains(text,card["brand"]):
        yes.add("manufacturer")
    if card["product"]=="Topps Baseball" and contains(text,"Topps"):
        yes.add("product")
    if card["first_bowman"] is not None and "First Bowman" in evidence["variation"]:
        (yes if card["first_bowman"] else no).add("first_bowman")
    for key in ("year","product","language","parallel","finish","edition","insert","tier","rarity",
                "autograph","memorabilia","color","pattern","construction","artwork"):
        got,expected = set(evidence.get(key,[])),set(seq(card.get(key)))
        if not got:
            continue
        if got & expected:
            yes.add(key)
        if key in ("year","language","parallel","edition","insert","tier","rarity","autograph","memorabilia") and got-expected:
            no.add(key)
        elif key in ("product","finish","color","pattern","construction","artwork") and expected and (not got & expected or (key=="product" and got-expected)):
            no.add(key)
    if any(m not in (card["brand"],card["manufacturer"]) for m in evidence["manufacturer"] if m in ("Panini","Topps","Upper Deck","Leaf","Fleer","Bandai")):
        no.add("manufacturer")
    if evidence["domain"] and game_conflict(card["domain"], evidence["domain"]):
        no.add("domain")
    if len(set(map(tuple,evidence["serial"])))>1:
        no.add("serial")
    for _,run in evidence["serial"]:
        (yes if run==card["print_run"] else no).add("serial")
    if evidence["invalid_serial"]:
        no.add("serial")
    return yes,no


def _distinct(choices):
    return [k for k in MATERIAL if len({str(c.get(k)) for c in choices})>1]


def _unverified_printing(card, text, parsed, matches):
    # Printing-specific cues can distinguish different cards sharing the
    # same checklist number. Neither a missing entry nor an unobserved
    # variant designation can confirm the default printing.
    expected = set(seq(card.get("variation")))
    observed = set(parsed["variation"])
    # Release-only phrases such as "Award Winners Variation" may be absent
    # from the global taxonomy but present on a sibling checklist entry.
    for candidate in matches:
        if candidate["release_id"] == card["release_id"] and candidate["number"] == card["number"]:
            observed.update(flag for flag in seq(candidate.get("variation")) if contains(text, flag))
    supported = expected | set(seq(card.get("artwork"))) | set(seq(card.get("image_variation")))
    if card.get("insert"):
        supported.add("Insert")
    if card.get("first_bowman"):
        supported.add("First Bowman")
    if card.get("rookie"):
        supported.add("Rookie")
    if card.get("prospect"):
        supported.add("Prospect")
    if card.get("subset") == "Base" or card.get("parallel") == "Base":
        supported.add("Base")
    return bool(observed - supported or any(not contains(text, flag) for flag in expected - {"Insert"}))


def _photo_hints(inputs, visual):
    """Unverified, parsed fields only. Preserve disagreement, omit labels and raw names."""
    hints = {}
    for source in ("front", "back", "front_closeup", "back_closeup"):
        if visual.get(source.removesuffix("_closeup"), {}).get("usable") is False:
            continue
        for field in ("manufacturer", "product", "year", "number"):
            values = inputs.get(source, {}).get(field, ())
            if values:
                hints[field] = list(dict.fromkeys([*hints.get(field, ()), *map(str, values)]))[:12]
    return hints


def rank(catalog, texts, visual=None, calibration=None, *, neighbors=None):
    """Texts are kept separate for conflict detection. No raw OCR is sent to a provider."""
    visual = visual or {}
    raw = "\n".join(t[:6000] for t in texts.values() if t)
    text = norm(raw)
    fps = {s:v["fingerprint"] for s,v in visual.items() if v.get("usable") and v.get("fingerprint")}
    matches = catalog.find(raw,fps)
    neighbors = neighbors or {}
    present = {m["variant_id"] for m in matches}
    for key in neighbors.keys() - present:
        candidate = catalog.get(key)
        if candidate:
            matches.append(candidate)
    # A matching front must not cancel a conflicting reverse (or vice versa).
    # An empty set means no side-specific reference, not contradictory evidence.
    side_hits = {side: catalog.reference_matches({side: fp}) for side, fp in fps.items()}
    reference_hits = set().union(*side_hits.values())
    low, high = limits()
    by_game = {}
    ranked=[]
    for card in matches:
        game=card["domain"]
        if game not in by_game:
            by_game[game]=extract(raw,game)
        parsed = by_game[game]
        if card["subset"] == "Base":
            options = [o for o in catalog.options.get(card["release_id"], ()) if contains(text, o[0])]
            # An observed print can suggest a release option, never a certified card variant.
            if options:
                label, color, pattern, finish = max(options, key=lambda o: len(o[0]))
                name = next((v for v in parsed["parallel"] if norm(v)==norm(label)), label.title())
                card = dict(card, parallel=name, color=[color] if color else None,
                            pattern=[pattern] if pattern else None, variant_id=None,
                            variant_scope="release", verification="release_option_only")
                if finish:
                    card["finish"] = [*seq(card["finish"]), "Reflective"]
        yes,no = _matches(card,text,raw,parsed)
        if card["variant_id"] in reference_hits:
            yes.add("reference")
        for evidence in visual.values():
            if evidence.get("conflicts"):
                no.update(evidence["conflicts"])
        score = min(100,max(0,sum(WEIGHTS[k] for k in yes)-sum(max(12,WEIGHTS.get(k,0)) for k in no)))
        ranked.append({"identity":card,"score":score,"matched":sorted(yes),"conflicts":sorted(no)})
    ranked.sort(key=lambda r:(-r["score"],len(r["conflicts"]),-neighbors.get(r["identity"]["variant_id"],0),r["identity"]["variant_id"] or ""))
    best = ranked[0] if ranked else {"identity":None,"score":0,"matched":[],"conflicts":[]}
    score = best["score"]
    close = [c["identity"] for c in ranked if score-c["score"]<10]
    card = best["identity"]
    different = _distinct(close)
    conflict = best["conflicts"]
    parsed = by_game[card["domain"]] if card else extract(raw)
    reasons = list(dict.fromkeys(different+conflict))
    if not card:
        reasons.extend(("subject","product","number"))
    else:
        if any(hits and card["variant_id"] not in hits for hits in side_hits.values()):
            reasons.append("reference conflict")
        if visual.get("front", {}).get("side_hint") == "back":
            reasons.append("card side")
        if _unverified_printing(card, text, parsed, matches):
            reasons.append("variation")
        for k in ("subject","number","year","product"):
            if k not in best["matched"] and k not in reasons:
                reasons.append(k)
        if card.get("image_variation") and "image_variation" not in best["matched"]:
            reasons.append("image variation")
        if card.get("parallel") and "parallel" not in best["matched"]:
            reasons.append("parallel")
        if card.get("print_run") and "serial" not in best["matched"]:
            reasons.append("serial")
        if card.get("variant_scope")=="release" and card.get("parallel")!="Base":
            reasons.append("release-level parallel")
        if parsed["color"] and not parsed["parallel"] and not card.get("color"):
            reasons.append("color alone")
    seen={norm(a) for r in ranked for a in r["identity"]["aliases"] if contains(text,a)}
    if card and any(not any(k in norm(a) or norm(a) in k for a in card["aliases"]) for k in seen):
        reasons.append("subject conflict")
    # Do not auto-resolve a printing based only on the collector label.
    if card:
        for key in ("parallel","tier","edition","language","insert"):
            if card.get(key) and key in best["matched"] and not any(
                    card[key] in extract(texts.get(s,""),card["domain"])[key] for s in ("front","back")):
                reasons.append(key)
    # A label supplied by the collector is a hint. It cannot verify a photograph by itself.
    observed = norm(" ".join(texts.get(side,"") for side in ("front","back")))
    if not card or not (any(contains(observed,a) for a in card["aliases"]) and
                         number_in(" ".join(texts.get(s,"") for s in ("front","back")),card.get("number"))):
        reasons.append("photo identifiers")
    if card and any(contains(text,a) for a in ("First Bowman","Rookie Debut","Photo Variation","Image Variation","Error","Redemption")) and not card["first_bowman"]:
        reasons.append("variation")
    if visual and not any(v.get("usable") for v in visual.values()):
        reasons.append("photo quality")
    if card and parsed["serial"] and "serial" not in conflict and len(parsed["serial"])==1:
        card=dict(card,serial_number=parsed["serial"][0][0])
    # A collector correction can retrieve a candidate, but cannot create
    # automatic certainty by completing the year, product or print run.
    if not reasons and score >= high and texts.get("label"):
        photo_only = rank(catalog, {s: texts[s] for s in ("front", "back") if s in texts},
                          visual, neighbors=neighbors)
        photographed = photo_only.get("identity") or {}
        if photo_only["requires_confirmation"] or any(
                photographed.get(k) != card.get(k) for k in ("variant_id", "serial_number")):
            reasons.append("label-only evidence")
    status = "high" if not reasons and score>=high else "moderate" if score>=low and not conflict else "low"
    if status!="high" and not reasons:
        reasons.append("identity")
    unresolved=list(dict.fromkeys(reasons))
    fields={k:(0 if k in conflict else 45 if k in different and k in best["matched"] else 90 if k in best["matched"] else None)
            for k in FIELDS_SCORED}
    evidence={k:extract(v,card and card["domain"]) for k,v in texts.items() if v}
    # An unresolved candidate's domain can change interpretation of collector
    # fractions. Parse hints independently of manual labels and candidate domains.
    observed_inputs = ({k:extract(v) for k,v in texts.items() if k in ("front","back") and v}
                       if card else evidence)
    hints = _photo_hints(observed_inputs, visual)
    # Names must originate in reviewed metadata and match a photographic alias.
    visible = [norm(texts[side]) for side in ("front", "back") if texts.get(side)
               and visual.get(side, {}).get("usable") is not False]
    for entry in ranked:
        if "subject" not in entry["matched"]:
            continue
        candidate = entry["identity"]
        if any(contains(view, a) for view in visible for a in candidate["aliases"]):
            names = hints.setdefault("subject", [])
            if candidate["subject"] not in names:
                names.append(candidate["subject"])
            if len(names) == 3:
                break
    # Save only parsed evidence, never arbitrary text or image bytes.
    return dict(status=status,partial_identity=hints,requires_confirmation=status!="high", revision=1,catalog_version=catalog.version,
                identity=card if score>=low or (card and "subject" in best["matched"]) else None,
                alternatives=ranked[1:6] if card and score>=low else ranked[:5],
                unresolved=unresolved, confidence={"identity":score,**fields,"calibrated":False,
                "probability":None,"condition":None,"projected_grade":None,"market":None},
                methodology=METHOD, thresholds={"moderate":low,"high":high},
                evidence={"matched":best["matched"],"conflicts":conflict,"inputs":evidence,"visual":visual})


def inspect(side, rect, artwork=None):
    """Use the rectified pixels and the already measured quality and texture evidence."""
    q = side.get("quality") or {}
    row = (side.get("view_analysis") or [{}])[0]
    checks = row.get("checks",{})
    fp = fingerprint(rect)
    info = {"fingerprint":fp,"usable":bool(side.get("ok") and row.get("usable",True)
              and q.get("sharpness_var",0)>=20 and rect.shape[1]>=350),
            "quality":{k:q.get(k) for k in ("sharpness_var","perspective_skew","sufficient_for")},
            "measurements":{k:checks[k].get("value") for k in ("red_mean","green_mean","blue_mean",
              "texture_lbp_entropy","gabor_anisotropy","surface_gloss_variation","surface_periodic_banding",
              "rectangularity","edge_layer_anomaly") if k in checks}}
    if not info["usable"]:
        info["ocr"]="insufficient quality"
        return "",info
    info["_descriptor"]=descriptor(rect)
    if artwork is not None:
        # The OCR worker receives pixels without a trusted side assignment.
        # Keep the two retrieval lists separate until evidence is joined.
        info["_neighbors"] = {view: artwork.nearest(view, info["_descriptor"])
                              for view in ("front", "back")}
    response = read_identity_regions(rect, reader=read_rect)
    info["ocr"]=response["status"]
    text = "\n".join(response.get("recognized_lines",[]))
    if info["ocr"] == "evaluated":
        from ..centering_side import classify_card_side
        info["side_hint"] = classify_card_side(text)["side"]
    return text,info


def read_closeup(rect):
    """Keep supplemental OCR in memory only. No extra detector or network call."""
    return "\n".join(read_rect(rect).get("recognized_lines", []))[:3000]


def identify(catalog, jobs, label=""):
    """Join the two local OCR jobs. A failed OCR attempt must never abort grading."""
    start = time.perf_counter()
    texts, visual = {"label": label[:120]}, {}
    for key in ("front", "back"):
        if key not in jobs:
            continue
        try:
            texts[key], visual[key] = jobs[key].result()
        except (ValueError, cv2.error, OSError, RuntimeError):
            visual[key] = {"usable":False, "ocr":"unavailable"}
    vectors={key:info.pop("_descriptor",None) for key,info in visual.items()}
    neighbors = {}
    for side, vector in vectors.items():
        cached = visual[side].pop("_neighbors", {})
        if getattr(catalog, "artwork", None) and visual[side].get("usable"):
            candidates = cached[side] if side in cached else catalog.artwork.nearest(side, vector)
            for key, similarity in candidates.items():
                neighbors[key] = max(neighbors.get(key, 0), similarity)
    result = rank(catalog, texts, visual, neighbors=neighbors)
    supplemental = {}
    for side in ("front", "back"):
        job = jobs.get(side+"_closeup")
        if not job or not visual.get(side, {}).get("usable"):
            continue
        try:
            extra = job.result()
        except (ValueError, cv2.error, OSError, RuntimeError):
            continue
        if extra and norm(extra) != norm(texts.get(side,"")):
            supplemental[side] = extra
    if supplemental:
        combined = dict(texts)
        for side, extra in supplemental.items():
            combined[side] = texts.get(side, "")[:2999] + "\n" + extra
        augmented = rank(catalog, combined, visual, neighbors=neighbors)
        old_id = (result.get("identity") or {}).get("variant_id")
        new_id = (augmented.get("identity") or {}).get("variant_id")
        # A possible card found only through close-up text is a suggestion.
        # Conflicting OCR must also stop an earlier auto-match reaching pricing.
        if result["requires_confirmation"] or old_id != new_id or augmented["requires_confirmation"]:
            if augmented.get("identity") or augmented.get("alternatives"):
                result = augmented
            result["requires_confirmation"] = True
            if result["status"] == "high":
                result["status"] = "moderate"
            result["unresolved"] = list(dict.fromkeys(result["unresolved"] + ["close-up identifiers"]))
        # Ranking may discard the augmented result when the checklist has no
        # matching record. Keep parsed observations with their actual source.
        inputs = dict(result["evidence"]["inputs"])
        for side, extra in supplemental.items():
            inputs[side] = extract(texts.get(side, ""))
            inputs[side+"_closeup"] = extract(extra)
        result["evidence"]["inputs"] = inputs
        hints = _photo_hints(inputs, visual)
        if "subject" in augmented["partial_identity"]:
            hints["subject"] = augmented["partial_identity"]["subject"]
        result["partial_identity"] = hints
        result["evidence"]["supplemental_views"] = sorted(s+"_closeup" for s in supplemental)
    if neighbors:
        result["evidence"]["artwork_candidates"] = list(neighbors)
    variant=(result.get("identity") or {}).get("variant_id")
    if variant and getattr(catalog,"references",None):
        for side,vector in vectors.items():
            match=compare(catalog.db,variant,side,vector)
            if match:
                visual[side]["licensed_reference_comparison"]=match
    # Only time on the critical path, excluding work already overlapped with CV.
    result["latency_ms"] = round((time.perf_counter()-start)*1000, 2)
    return result
