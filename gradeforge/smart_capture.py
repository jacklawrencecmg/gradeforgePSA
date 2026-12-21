"""Transient capture advice. Neither the request nor the response authorizes a grade."""
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from .cv.pipeline import analyze_side, duplicate_roles
from .cv.quality import MIN_PX_FINE
from .intelligence.profiles import select_profiles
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

    def ask(priority, slot, group, message):
        if slot not in supplied or slot == primary or slot == "back_light_1":
            suggestions.append(dict(priority=priority, slot=slot, category=group, message=message))

    def summary():
        return dict(ready=categories, suggestions=sorted(suggestions, key=lambda r: -r["priority"]))

    if not result.get("ok"):
        ask(100, primary, "centering", f"Retake the {side} with all four edges visible on a contrasting background.")
        return summary()
    quality = result["quality"]
    if quality["sharpness_var"] < 20 or quality["card_width_px"] < MIN_PX_FINE or quality["perspective_skew"] > .08:
        ask(95, primary, "centering", f"Retake the {side} in focus, straight above the card. Fill the guide.")
        return summary()
    rois = {r["id"]: r for r in result["completeness"]["rois"]}
    categories["centering"] = bool(quality["sufficient_for"]["centering"])
    findings = {f.get("target") for f in result["findings"] if f.get("severity") != "info"}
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
                    ask(85 if flagged else 60, side+"_"+key, group,
                        f"Show the {location} {kind} on the {side} with some surrounding artwork.")
        categories[group] = ok
    if side == "front":
        glare = result["surface"]["glare"].get("clipped_fraction", 0) > .04
        relief = rois.get("artwork_relief", {}).get("inspectable") == "yes"
        reflective = bool(REFLECTIVE.intersection(profiles))
        surface_flag = any(t == "artwork" or str(t).startswith("ring_") for t in findings)
        categories["surface"] = relief and not glare and not surface_flag and bool(result["surface"].get("ring", {}).get("assessed"))
        if not relief or glare or (reflective and surface_flag):
            slot = "angled_1" if "angled_1" not in supplied else "angled_2"
            ask(90 if glare or reflective else 75, slot, "surface",
                "Tilt the front away from glare to check the reflective finish." if reflective or glare else
                "Tilt the front under a different light to check for surface marks.")
        if surface_flag:
            ask(70, "detail", "surface", "Show the front surface mark closely in diffuse light.")
    else:
        glare = result["surface"]["glare"].get("clipped_fraction", 0) > .04
        relief = rois.get("artwork_relief", {}).get("inspectable") == "yes"
        categories["surface"] = relief and not glare and result["surface"]["ring"]["assessed"]
        if not relief or glare:
            ask(89 if glare else 74, "back_light_1", "surface",
                "Review the back lighting photo. Move the light farther to one side." if "back_light_1" in supplied
                else "Show the whole back again. Keep the camera steady and move the light to one side.")
    return summary()


def preview(files, intelligence, finish="", identify=True):
    started = perf_counter()
    inputs = {s: inputs_for(files, s) for s in SIDES if s+"_full" in files}
    duplicates = duplicate_roles(inputs)
    jobs, sides = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        def primary(side, rect, quality, checks):
            jobs[side] = pool.submit(intelligence.inspect_primary, rect, quality, checks)
        for side, (data, lights, macros) in inputs.items():
            sides[side], _ = analyze_side(data, side, lights, macros, duplicates=duplicates[side],
                                          on_primary=primary if identify and intelligence else None,
                                          preview_only=True)
        try:
            match = intelligence.analyze(jobs, "") if jobs else {}
        except (RuntimeError, ValueError, OSError, KeyError, TypeError):
            match = {}
    card = match.get("identity") or {}
    certain = bool(card and not match.get("requires_confirmation", True))
    profiles = select_profiles(card) if certain else []
    if finish:
        profiles += select_profiles({"finish": finish, "parallel": finish})
    def label(row):
        return " · ".join(str(row[k]) for k in ("year","manufacturer","product","subject","number","parallel")
                          if row.get(k))[:240]
    candidates = ([card] if card else []) + [a["identity"] for a in match.get("alternatives", [])]
    return {"sides": {s: advise(s, result, files, profiles) for s, result in sides.items()},
            "identified": certain, "choices": list(dict.fromkeys(label(c) for c in candidates if label(c)))[:3],
            "seconds": round(perf_counter()-started, 3)}
