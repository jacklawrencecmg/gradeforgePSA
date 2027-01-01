"""Transient capture advice. Neither the request nor the response authorizes a grade."""
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from .cv.pipeline import analyze_side, duplicate_roles
from .capture_validation import full_view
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
    views = {r["role"]: r for r in result.get("view_analysis", []) if r.get("role")}
    source = views.get("primary")
    structure = "unavailable"
    light_slots = ("angled_1", "angled_2") if side == "front" else ("back_light_1",)
    lights = [slot for slot in light_slots if slot in supplied]
    # Roles are compacted when a slot is empty. A recovered macro keeps its
    # original role and must never displace a dedicated light in that mapping.
    by_role = {f"light{i}": slot for i, slot in enumerate(lights, 1)}
    failed_lights = {r.get("role", f"light{i}") for i, r in enumerate(registration.get("lighting", []), 1)
                     if not r.get("ok")}
    failed_lights.update(role for role, row in views.items()
                         if row.get("duplicate_of") or not row.get("usable") or not row.get("region_verified"))
    directions = {role for role, change in changes.items()
                  if change.get("directional") and role not in failed_lights}
    # A lighting-stack summary alone cannot certify the individual detector
    # executions. Require actual comparison roles whenever a ledger is present.
    relief_gaps = []
    contributing_roles = set()
    execution_failed = False
    if source and "checks" in source:
        # Use the same independent witness gate for choosing a replacement.
        # Otherwise a directional but unregistered first view can displace
        # the only verified light when both front slots are occupied.
        registered = {role for role, row in views.items() if role != "primary"
                      and (row.get("landmark_validation") or {}).get("verified")}
        failed_lights.update(set(by_role) - registered)
        directions.intersection_update(registered)
        for key, feature in (("surface_relief_line", "linear_marks"), ("surface_relief_dipole", "dents")):
            check = source["checks"].get(key, {})
            witnesses = set(check.get("compared_views") or ())
            count = check.get("value")
            if check.get("status") == "failed" or (
                    check.get("status") == "evaluated" and count is not None
                    and (type(count) not in (int, float) or not count >= 0 or count % 1 != 0)):
                # Both detectors return counts. Invalid output is a processing
                # limitation, not evidence that a different exposure will help.
                execution_failed = True
            if (check.get("status") != "evaluated" or check.get("value") is None
                    or "primary" not in witnesses or not witnesses.intersection(directions)):
                relief_gaps.append(side+"_"+feature)
            else:
                contributing_roles.update(witnesses & directions)

    def macro_slot(region):
        # Invert inputs_for, including the generic and surface containers.
        return "detail" if region == "surface" else side + "_" + (region or "closeup")

    failed_slots = {macro_slot(m.get("slot")) for m in registration.get("macros", [])
                    if not (m.get("registered") and m.get("slot_valid", True))}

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
                slot = by_role.get(role)
            else:
                slot = macro_slot(row.get("slot"))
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
        for role, slot in by_role.items():
            change = changes.get(role)
            if change and (not change.get("directional") or not stack.get("diversity_ok")):
                warnings.setdefault(slot, "Keep the card flat and move the light to a different side.")
        ranked = []
        seen = set()
        for suggestion in sorted(suggestions, key=lambda r: -r["priority"]):
            if suggestion["slot"] not in seen:
                slot = suggestion["slot"]
                # These are opportunities, never predicted grades or probabilities.
                if slot in light_slots:
                    suggestion["targets"] = relief_gaps or [side+"_surface_visibility"]
                elif slot == primary:
                    suggestion["targets"] = [side+"_"+key for key, ok in categories.items() if not ok]
                else:
                    suggestion["targets"] = [slot]
                ranked.append(suggestion)
                seen.add(suggestion["slot"])
        # Recheck after one corrective full view before prescribing close-ups
        # for each region obscured by the very same exposure.
        if ranked and ranked[0]["slot"] == primary:
            ranked = ranked[:1]
        return dict(ready=categories, structure=structure, suggestions=ranked,
                    limitations=limitations, photo_warnings=warnings, illumination=changes)

    limitations = []
    exterior = result.get("exterior_screen") or {}
    if exterior.get("status") == "possible_interference" and exterior.get("guidance"):
        limitations.append(exterior["guidance"])

    if not result.get("ok") or (source is not None and (
            source.get("duplicate_of") or source.get("status") != "evaluated"
            or not source.get("usable") or not source.get("region_verified"))):
        message = f"Retake the {side} with the entire outline on a contrasting background."
        if "Duplicate" in result.get("reason", "") or (source and source.get("duplicate_of")):
            message = f"Retake the {side}. This matches another photograph."
        elif "Acetate" in profiles:
            message = f"Retake the {side} on a plain contrasting backing so the transparent edge is visible."
        ask(100, primary, "centering", message)
        return summary()
    quality = result["quality"]
    surface = result["surface"]
    reason, correction = full_view(quality, surface["glare"])
    # Alternate lighting can recover surface detail but not a blurred primary.
    if reason not in ("ready", "glare") or quality["sharpness_var"] < 20:
        ask(95, primary, "centering", f"Retake the {side}. {correction}")
        return summary()
    # The same scope as the confidence report: measured exterior geometry
    # cannot verify internal damage, authenticity, or stock separation.
    if source and 0 < (result.get("detection", {}).get("rectangularity") or 0) <= 1:
        structure = "visible_outline_only"
    rois = {r["id"]: r for r in result["completeness"]["rois"]}
    categories["centering"] = bool(quality["sufficient_for"]["centering"]
                                   and result.get("centering", {}).get("measurable"))
    if not categories["centering"]:
        measured = result.get("centering") or {}
        axes = {"lr": "left/right", "tb": "top/bottom"}
        disputed = [name for key, name in axes.items() if key in measured.get("conflicting_axes", [])]
        available = [name for key, name in axes.items() if key in measured.get("partial_axes", {})]
        if disputed:
            message = f"The {side} photos disagree on {' and '.join(disputed)} centering."
        elif special_outline:
            message = f"The {side} design has no reliable centering reference."
        else:
            message = f"The {side} border could not be measured reliably."
        if available:
            message += f" Only {' and '.join(available)} measurements are available for review."
        limitations.append(message)
    interrupted = {failure.get("component") for failure in (source or {}).get("detector_failures", [])}
    if interrupted:
        limitations.append(f"Some {side} checks were interrupted. Keep your photos for analysis.")
    findings = {f.get("target") for f in result["findings"] if f.get("severity") != "info"
                and f.get("status") not in ("confirmed", "rejected")
                and not f.get("classification","").startswith("artifact")}
    # An incorrectly assigned supplemental photo remains flagged above. Its
    # mere presence is not a reason to retake an independently covered area.
    for kind, positions in (("corner", ("tl", "tr", "bl", "br")), ("edge", ("top", "right", "left", "bottom"))):
        group = kind+"s"
        if group in interrupted:
            continue
        ok = True
        for pos in positions:
            key = kind+"_"+pos
            region = rois.get(key, {})
            flagged = key in findings
            if region.get("inspectable") != "yes" or region.get("outline_only") or flagged:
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
    glare = reason == "glare"
    relief = bool(rois.get("artwork_relief", {}).get("inspectable") == "yes"
                  and surface.get("artwork_relief_assessed") and stack.get("diversity_ok") and directions and not relief_gaps)
    if surface["glare"].get("border_overexposed") or (glare and relief):
        ask(96, primary, "surface", f"Retake the {side} in soft, indirect light to clear glare from the card.")
        return summary()
    if execution_failed or "multi_light" in interrupted:
        if not interrupted:
            limitations.append(f"Some {side} checks were interrupted. Keep your photos for analysis.")
        return summary()
    surface_flag = any(t == "artwork" or str(t).startswith("ring_") for t in findings)
    if side == "front":
        reflective = bool(REFLECTIVE.intersection(profiles))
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
                failed = next((key for role, key in by_role.items() if role in failed_lights), None)
                if failed is None:
                    failed = next((key for role, key in by_role.items()
                                   if not changes.get(role, {}).get("directional")), None)
                if failed is None:
                    failed = next((key for role, key in by_role.items()
                                   if role not in contributing_roles), slot)
                suggestions.append(dict(priority=90, slot=failed, category="surface",
                                        message="Retake the angled front with all four edges visible and move the light sideways."))
            else:
                ask(90 if glare or reflective else 75, slot, "surface", message)
        if surface_flag:
            ask(70, "detail", "surface", "Show the front surface mark closely in diffuse light.")
    else:
        categories["surface"] = relief and not glare and not surface_flag and result["surface"]["ring"]["assessed"]
        if surface_flag and relief and not glare:
            ask(70, "back_closeup", "surface", "Show the back surface mark closely with nearby artwork in diffuse light.")
        if not relief or glare:
            ask(89 if glare else 74, "back_light_1", "surface",
                "Review the back lighting photo. Move the light farther to one side." if "back_light_1" in supplied
                else "Show the whole back again. Keep the camera steady and move the light to one side.")
    if len(relief_gaps) == 1:
        feature = "dents" if relief_gaps[0].endswith("_dents") else "linear marks"
        for item in suggestions:
            if item["slot"] in light_slots:
                item["message"] += f" This helps check for {feature}."
    if not categories["surface"] and not any(r["category"]=="surface" for r in suggestions):
        limitations.append(f"Some {side} surface details remain unclear.")
    return summary()


def preview(files, intelligence, finish="", identify=True, reuse_scope=None, profile_hint=(),
            *, experience="flat", camera=None, captures=None):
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
    advice = {s: advise(s, result, files, profiles) for s, result in sides.items()}
    from .scan_session import readiness
    return {"sides": advice,
            **suggestions,
            "profiles": sorted(set(profiles)),
            "reused": sum(bool(step.get("reused")) for result in sides.values()
                          for row in result.get("view_analysis", [])
                          for step in row.get("region_execution", {}).values()),
            "seconds": round(perf_counter()-started, 3),
            # Original files only. Region crops extracted later are not photos.
            "readiness": readiness(advice, photos=len(files), experience=experience,
                                   captures=len(files) if captures is None else captures,
                                   camera=camera)}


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
    hints = match.get("partial_identity") if not (wrong_side or choices or evidence.get("conflicts")) else None
    return {**({"partial_identity": hints} if hints else {}),
            "choices": choices, "card_ids": card_ids, "thumbnails": thumbnails, "scan_status": level,
            "identified": certain and bool(choices),
            "capture_card": {k: card[k] for k in ("width_mm", "height_mm", "domain", "product", "set")
                             if certain and card.get(k)}}


def scan_front(intelligence, rect, quality, checks):
    """Run within the existing bounded photo check, without creating a grading job."""
    from concurrent.futures import Future
    job = Future()
    job.set_result(intelligence.inspect_primary(rect, quality, checks))
    return scan_choices(intelligence.analyze({"front": job}, ""), intelligence)
