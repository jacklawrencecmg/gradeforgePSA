"""Transient capture advice. Neither the request nor the response authorizes a grade."""
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from .cv.pipeline import analyze_side, duplicate_roles
from .cv.quality import MIN_PX_FINE
from .intelligence.profiles import select_profiles, PROFILES
from .integrity import REQUIRED

SIDES = ("front", "back")
SLOTS = REQUIRED | {"angled_2", "detail"} | {
    side + "_edge_" + pos for side in SIDES for pos in ("left", "right", "top", "bottom")}
PREVIEW_SLOTS = SLOTS | {"back_light_1"}
REFLECTIVE = {"Chrome", "Refractor", "Prizm", "Holographic", "Textured foil", "Glossy paper",
              "Patterned stock", "Acetate", "Specialty materials"}


def inputs_for(files, side):
    keys = ("angled_1", "angled_2") if side == "front" else ("back_light_1",)
    lights = [files[k] for k in keys if k in files]
    macros = []
    for key in sorted(files):
        if key in keys:
            continue
        if key == "detail" and side == "front":
            macros.append((key, files[key], "surface"))
        elif key.startswith(side+"_") and key != side+"_full":
            part = key[len(side)+1:]
            macros.append((key, files[key], None if part == "closeup" else part))
    return files[side+"_full"], lights, macros


def advise(side, result, supplied, profiles):
    """Rank avoidable gaps, not predicted grade improvements. One action at a time."""
    suggestions = []
    categories = dict.fromkeys(("centering", "corners", "edges", "surface"), False)
    primary = side+"_full"
    profiles = set(profiles)
    layered = bool(profiles & {"Thick cardstock", "Premium memorabilia"})
    special_outline = bool(profiles & {"Die-cut", "Borderless"})
    registration = result.get("registration") or {}
    stack = registration.get("lighting_stack") or {}
    changes = stack.get("illumination") or {}
    directional = any(change.get("directional") for change in changes.values())
    failed_slots = {side+"_"+m["slot"] for m in registration.get("macros", [])
                    if m.get("slot") and not (m.get("registered") and m.get("slot_valid", True))}

    def ask(priority, slot, group, message):
        if slot in failed_slots:
            message = "Retake this view with more of the surrounding artwork so it can be matched."
        if slot not in supplied or slot == primary or slot == "back_light_1" or slot in failed_slots:
            suggestions.append(dict(priority=priority, slot=slot, category=group, message=message))

    def summary():
        warnings = {}
        for row in result.get("view_analysis", []):
            if row.get("usable") and row.get("region_verified") and not row.get("duplicate_of"):
                continue
            role = row.get("role") or ""
            if role == "primary":
                slot = primary
            elif role.startswith("light") and role[5:].isdigit():
                slots = [k for k in (("angled_1", "angled_2") if side == "front" else ("back_light_1",)) if k in supplied]
                slot = dict(enumerate(slots, 1)).get(int(role[5:]))
            else:
                region = row.get("slot")
                slot = "detail" if region == "surface" else side + "_" + (region or "closeup")
            if not slot or slot not in supplied:
                continue
            if row.get("duplicate_of"):
                warnings[slot] = "Duplicate photo. Use a different view."
            elif not row.get("decoded"):
                warnings[slot] = "This photo could not be read. Replace it."
            elif role == "primary":
                warnings[slot] = "Include the entire card on a contrasting background."
            elif role.startswith("light"):
                warnings[slot] = "Keep the card still and move the light to one side."
            else:
                warnings[slot] = "Could not match this region. Include more surrounding artwork."
        lights = [k for k in (("angled_1", "angled_2") if side == "front" else ("back_light_1",))
                  if k in supplied]
        for index, slot in enumerate(lights, 1):
            change = changes.get(f"light{index}")
            if change and (not change.get("directional") or not stack.get("diversity_ok")):
                warnings.setdefault(slot, "Keep the card flat and move the light to a different side.")
        ranked = []
        seen = set()
        for suggestion in sorted(suggestions, key=lambda r: -r["priority"]):
            if suggestion["slot"] not in seen:
                ranked.append(suggestion)
                seen.add(suggestion["slot"])
        return dict(ready=categories, suggestions=ranked, limitations=limitations, photo_warnings=warnings, illumination=changes)

    limitations = []

    if not result.get("ok"):
        message = f"Retake the {side} with the entire outline on a contrasting background."
        if "Duplicate" in result.get("reason", ""):
            message = f"Retake the {side}. This matches another photograph."
        elif "Acetate" in profiles:
            message = f"Retake the {side} on a plain contrasting backing so the transparent edge is visible."
        ask(100, primary, "centering", message)
        return summary()
    quality = result["quality"]
    if quality["sharpness_var"] < 20 or quality["card_width_px"] < MIN_PX_FINE or quality["perspective_skew"] > .08:
        ask(95, primary, "centering", f"Retake the {side} in focus, straight above the card. Fill the guide.")
        return summary()
    rois = {r["id"]: r for r in result["completeness"]["rois"]}
    categories["centering"] = bool(quality["sufficient_for"]["centering"]
                                   and result.get("centering", {}).get("measurable"))
    if not categories["centering"]:
        limitations.append(f"The {side} design has no reliable centering reference." if special_outline else
                           f"The {side} border could not be measured reliably.")
    findings = {f.get("target") for f in result["findings"] if f.get("severity") != "info"
                and f.get("status") != "rejected" and not f.get("classification","").startswith("artifact")}
    for row in result.get("view_analysis", []):
        if row.get("suggested_slot") and row.get("slot") and row["slot"] != row["suggested_slot"]:
            group = "corners" if row["slot"].startswith("corner_") else "edges"
            ask(94, side+"_"+row["slot"], group, "Check the selected region and include more artwork.")
    for kind, positions in (("corner", ("tl", "tr", "bl", "br")), ("edge", ("top", "right", "left", "bottom"))):
        group = kind+"s"
        ok = True
        for pos in positions:
            key = kind+"_"+pos
            region = rois.get(key, {})
            flagged = key in findings
            if region.get("inspectable") != "yes" or flagged:
                ok = False
                if not region.get("outline_only") or flagged:
                    location = {"tl":"upper-left","tr":"upper-right","bl":"lower-left","br":"lower-right"}.get(pos,pos)
                    priority = 85 if flagged else 60
                    message = f"Show the {location} {kind} on the {side} with some surrounding artwork."
                    if layered and kind == "edge":
                        priority += 7
                        message = f"Show the {location} edge on the {side} from a slight angle so the stock layers are visible."
                    elif special_outline:
                        message = f"Include the full {location} {kind} and nearby design to check the intended outline."
                    elif "Vintage" in profiles:
                        message = f"Show the {location} {kind} on the {side} in soft light to check the paper fibers."
                    ask(priority, side+"_"+key, group, message)
        categories[group] = ok
    if side == "front":
        glare = result["surface"]["glare"].get("clipped_fraction", 0) > .04
        relief = rois.get("artwork_relief", {}).get("inspectable") == "yes" and (not changes or directional)
        reflective = bool(REFLECTIVE.intersection(profiles))
        surface_flag = any(t == "artwork" or str(t).startswith("ring_") for t in findings)
        categories["surface"] = relief and not glare and not surface_flag and bool(result["surface"].get("ring", {}).get("assessed"))
        if not relief or glare or (reflective and surface_flag):
            slot = "angled_1" if "angled_1" not in supplied else "angled_2"
            message = ("Tilt the front away from glare to check the reflective finish." if reflective or glare else
                       "Tilt the front under a different light to check for surface marks.")
            if "Textured foil" in profiles:
                message = "Light the front from the side to separate the raised texture from surface marks."
            elif "Premium memorabilia" in profiles:
                message = "Tilt the front slightly so the patch window and its edges are visible."
            elif "Acetate" in profiles:
                message = "Keep the transparent card on a plain backing and move the light to the side."
            if slot in supplied and not relief and registration.get("lighting"):
                # Allow a deliberate retake without automatically repeating the same view.
                failed = next((i for i, light in enumerate(registration["lighting"])
                               if not light.get("ok") and str(light.get("role", "light")).startswith("light")), 1)
                suggestions.append(dict(priority=90, slot=f"angled_{min(failed+1, 2)}", category="surface",
                                        message="Retake the angled front with all four edges visible and move the light sideways."))
            else:
                ask(90 if glare or reflective else 75, slot, "surface", message)
        if surface_flag:
            ask(70, "detail", "surface", "Show the front surface mark closely in diffuse light.")
    else:
        glare = result["surface"]["glare"].get("clipped_fraction", 0) > .04
        relief = rois.get("artwork_relief", {}).get("inspectable") == "yes" and (not changes or directional)
        categories["surface"] = relief and not glare and result["surface"]["ring"]["assessed"]
        if not relief or glare:
            ask(89 if glare else 74, "back_light_1", "surface",
                "Review the back lighting photo. Move the light farther to one side." if "back_light_1" in supplied
                else "Show the whole back again. Keep the camera steady and move the light to one side.")
    if not categories["surface"] and not any(r["category"]=="surface" for r in suggestions):
        limitations.append(f"Some {side} surface details remain unclear.")
    return summary()


def preview(files, intelligence, finish="", identify=True, reuse_scope=None, profile_hint=()):
    started = perf_counter()
    inputs = {s: inputs_for(files, s) for s in SIDES if s+"_full" in files}
    duplicates = duplicate_roles(inputs)
    jobs, sides = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        def primary(side, rect, quality, checks):
            jobs[side] = pool.submit(intelligence.inspect_primary, rect, quality, checks)
        def closeup(key, rect):
            from .intelligence.identify import read_closeup
            jobs[key] = pool.submit(read_closeup, rect)
        def inspect(side):
            data, lights, macros = inputs[side]
            result, _ = analyze_side(data, side, lights, macros, duplicates=duplicates[side],
                                     on_closeup=closeup if identify and intelligence else None,
                                     on_primary=primary if identify and intelligence else None,
                                     preview_only=True, reuse_scope=reuse_scope)
            return result

        # Only run the two primary inputs concurrently. Supplemental views
        # already use their own bounded workers and need more image memory.
        if len(files) == len(inputs) == 2:
            sides.update(zip(inputs, pool.map(inspect, inputs)))
        else:
            for side in inputs:
                sides[side] = inspect(side)
        try:
            match = intelligence.analyze(jobs, "") if jobs else {}
        except (RuntimeError, ValueError, OSError, KeyError, TypeError):
            match = {}
    card = match.get("identity") or {}
    suggestions = scan_choices(match, intelligence)
    certain = suggestions["identified"]
    profiles = select_profiles(card) if certain else []
    if not identify:
        profiles.extend(p for p in profile_hint if p in PROFILES)
    if finish:
        profiles += select_profiles({"finish": finish, "parallel": finish})
    return {"sides": {s: advise(s, result, files, profiles) for s, result in sides.items()},
            **suggestions,
            "profiles": sorted(set(profiles)),
            "reused": sum(bool(step.get("reused")) for result in sides.values()
                          for row in result.get("view_analysis", [])
                          for step in row.get("region_execution", {}).values()),
            "seconds": round(perf_counter()-started, 3)}


def scan_choices(match, intelligence):
    """Expose only checklist data. Never pass OCR text or a numerical score to capture."""
    import base64
    import sqlite3
    card = match.get("identity") or {}
    evidence = match.get("evidence", {})
    visual = evidence.get("visual", {})
    wrong_side = visual.get("front", {}).get("side_hint") == "back"
    certain = bool(card and not wrong_side and not match.get("requires_confirmation", True))
    def label(row):
        parts = [row.get(k) for k in ("year", "manufacturer", "product", "subject")]
        if row.get("number"):
            parts.append("#"+str(row["number"]))
        for field in ("subset", "parallel", "variation", "finish", "set", "language"):
            value = row.get(field)
            parts.extend(value if isinstance(value, list) else [value])
        if row.get("print_run"):
            parts.append("/"+str(row["print_run"]))
        return " · ".join(dict.fromkeys(str(v) for v in parts if v))[:120]

    matched = set(evidence.get("matched", ()))
    certain = certain and {"subject", "number"} <= matched and not evidence.get("conflicts")
    artwork = set(evidence.get("artwork_candidates", ()))
    choices, thumbnails, card_ids = [], [], []
    candidates = ([dict(identity=card, matched=matched, conflicts=evidence.get("conflicts"))] if card else [])
    candidates.extend(match.get("alternatives", []))
    for entry in candidates:
        item = entry["identity"]
        key = item.get("variant_id")
        signals = set(entry.get("matched", ()))
        if entry.get("conflicts") or wrong_side:
            continue
        if not (signals & {"subject", "reference"} or key in artwork or
                {"number", "product"} <= signals):
            continue
        name = label(item)
        if not name or name in choices:
            continue
        choices.append(name)
        card_ids.append(item.get("card_id"))
        thumb = None
        if key and (key in artwork or "reference" in signals):
            try:
                with sqlite3.connect(intelligence.catalog.db) as db:
                    row = db.execute("SELECT jpeg FROM ci_scan_thumbnails WHERE variant=? ORDER BY source LIMIT 1",
                                     (key,)).fetchone()
                    if row:
                        thumb = base64.b64encode(row[0]).decode("ascii")
            except sqlite3.Error:
                pass  # A missing optional preview must not prevent capture.
        thumbnails.append(thumb)
        if len(choices) == 3:
            break
    unresolved = set(match.get("unresolved", ()))
    if wrong_side:
        level = "reverse"
    elif certain and "reference" in matched and {"subject", "number"} <= matched:
        level = "corroborated"
    elif choices and unresolved & {"parallel", "variation", "image variation", "serial", "finish"}:
        level = "printing"
    elif choices:
        level = "probable"
    elif {"set", "product"} & matched and not evidence.get("conflicts"):
        level = "set"
    else:
        level = "unknown"
    return {"choices": choices, "card_ids": card_ids, "thumbnails": thumbnails, "scan_status": level,
            "identified": certain and bool(choices),
            "capture_card": {k: card[k] for k in ("width_mm", "height_mm", "domain", "product", "set")
                             if certain and card.get(k)}}


def scan_front(intelligence, rect, quality, checks):
    """Run within the existing bounded photo check, without creating a grading job."""
    from concurrent.futures import Future
    job = Future()
    job.set_result(intelligence.inspect_primary(rect, quality, checks))
    return scan_choices(intelligence.analyze({"front": job}, ""), intelligence)
