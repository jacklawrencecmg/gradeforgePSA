"""Profile conflicts are review requests. Never erase detections or override a review."""
from .taxonomy import norm

SURFACE = ("surface_linear_mark","surface_gloss_variation","surface_periodic_banding")
RELIEF = ("surface_relief_line","surface_relief_dipole","corner_relief")
OUTLINE = ("corner_missing_stock","corner_chip","edge_notch","edge_rough_cut","alteration_indicator")
PROFILES = {
    "Standard paper": ([], "Inspect edges and paper fibers in diffuse light."),
    "Glossy paper": (["surface_gloss_variation"], "Compare glare across the lighting views."),
    "Chrome": (SURFACE, "Separate mirrored reflections from persistent marks."),
    "Refractor": (SURFACE + RELIEF, "Check the repeating refractor pattern against a matching print."),
    "Prizm": (SURFACE + RELIEF, "Compare prism facets under different lights."),
    "Holographic": (SURFACE, "Verify changes in the hologram against the same finish."),
    "Textured foil": (SURFACE + RELIEF, "Distinguish manufactured foil texture from local deformation."),
    "Acetate": (["surface_stain","surface_spot","edge_layer_anomaly"], "Check transparency on a neutral backing."),
    "Die-cut": (OUTLINE, "Compare openings and the intended outline before calling stock loss."),
    "Thick cardstock": (["edge_layer_anomaly","edge_rough_cut"], "Inspect exposed layers in an edge view."),
    "Premium memorabilia": (RELIEF + ("edge_layer_anomaly","surface_spot"), "Compare the patch window and fabric boundaries."),
    "Autographed": (["surface_linear_mark","surface_stain","surface_spot"], "Compare ink strokes and sticker edges."),
    "Printing plate": (SURFACE + ("surface_stain",), "Check ink residue and the plate surface separately."),
    "Borderless": (OUTLINE, "Use design landmarks from the same printing. An absent printed border cannot establish trimming."),
    "Patterned stock": (SURFACE, "Check repeated pattern spacing across the print before interpreting isolated interruptions."),
    "Vintage": (["surface_stain","surface_spot"], "Review original stock tone against a matching print."),
    "Specialty materials": (SURFACE + RELIEF, "Compare the intended material and embossing to a reference."),
}


def select_profiles(card):
    card = card or {}
    def words(key):
        v = card.get(key)
        return norm(" ".join(v) if isinstance(v,list) else v)
    material = " ".join(words(k) for k in ("finish","construction","pattern"))
    parallel = words("parallel")
    product = words("product")
    tests = {
        "Glossy paper": "gloss" in material or "uv coated" in material,
        "Chrome": "chrome" in material + product,
        "Refractor": "fractor" in parallel or (parallel and parallel != "base" and "chrome" in product),
        "Prizm": "prizm" in product + parallel,
        "Holographic": ("holo" in material and "non holo" not in material) or "rainbow foil" in material,
        "Textured foil": "textured" in material or "etched" in material,
        "Acetate": "acetate" in material or "transparent" in material,
        "Die-cut": "die cut" in material + words("variation"),
        "Thick cardstock": "thick" in material or "layered" in material,
        "Premium memorabilia": card.get("memorabilia") or any(t in material for t in ("patch","jersey","relic","memorabilia")),
        "Autographed": card.get("autograph") or "autograph" in material,
        "Printing plate": "printing plate" in material,
        "Borderless": "borderless" in " ".join((material, words("artwork"), words("variation"))),
        "Patterned stock": bool(card.get("pattern")),
        "Vintage": card.get("year") and int(card["year"]) < 1980,
        "Specialty materials": any(t in material for t in ("emboss","deboss","canvas","leather","wood","fabric","metal","lenticular")),
    }
    label = " " + " ".join((product, parallel, material, words("memorabilia"))) + " "
    for name,(terms,_,_) in SPECIAL.items():
        tests[name] = any(" "+term+" " in label for term in terms.split("|"))
    return [k for k,active in tests.items() if active] or ["Standard paper"]


def apply_profiles(result):
    identification = result.get("identification") or {}
    card = identification.get("identity") or {}
    active = identification.get("status") in ("high","confirmed")
    traits = result.setdefault("card_traits", {})
    baseline = traits.setdefault("submitted_finish", traits.get("finish","unknown"))
    names = select_profiles(card if active else {"finish":baseline})
    traits["finish"] = baseline
    for name, finish in [("Refractor","refractor"),("Chrome","chrome"),("Prizm","chrome"),
                         ("Holographic","holographic"),("Textured foil","foil"),("Acetate","acetate")]:
        if name in names:
            traits["finish"] = finish
            break
    reviews = []
    for side in ("front","back"):
        for f in (result.get(side) or {}).get("findings",[]):
            f.pop("profile_review",None)
            if f.get("status") in ("rejected","confirmed") or f.get("classification","").startswith("artifact"):
                continue
            conflicts = [p for p in names if f.get("category") in PROFILES[p][0]]
            if conflicts:
                f["profile_review"] = conflicts
                reviews.append({"side":side, "finding":f["id"], "profiles":conflicts})
    result["inspection_profile"] = {"version":"2.0.0","profiles":names, "origin":"identity" if active else "submitted or default",
        "review":reviews,"instructions":[PROFILES[k][1] for k in names],
        "note":"Check manufacturing features against an equivalent print. Candidate defects remain available for review."}


# Context only. Reuse detector groups instead of defining a second grading rule.
SPECIAL = {
    "Mosaic":("mosaic",SURFACE,"Compare each tessellated facet under both lighting directions."),
    "Optic":("optic",SURFACE,"Inspect clear coating separately from printed contours."),
    "Sapphire":("sapphire",SURFACE,"Compare fractured background facets against the same parallel."),
    "Reverse holographic":("reverse holo",SURFACE,"Compare foil outside the artwork window separately."),
    "Ball foil":("poke ball|master ball",SURFACE,"Verify repeated ball symbols against the correct language and edition."),
    "Cracked Ice":("cracked ice",SURFACE,"Check apparent breaks across changes in facet orientation."),
    "Atomic":("atomic",SURFACE,"Compare repeating angular refractor cells across fields."),
    "Superfractor":("superfractor",SURFACE,"Compare concentric gold swirls under alternate lighting."),
    "Gold Vinyl":("gold vinyl",SURFACE,"Separate concentric printing from isolated grooves."),
    "Animal print":("zebra|tiger|elephant|peacock|snake skin",SURFACE,"Compare motifs with a matching reference before calling discoloration."),
    "Shimmer":("shimmer",SURFACE,"Inspect persistent lines across two reflection angles."),
    "Wave":("wave|raywave",SURFACE,"Check for interruptions crossing the repeated wave direction."),
    "Speckle":("speckle",SURFACE,"Distinguish repeated flecks from isolated contamination."),
    "Canvas":("canvas",SURFACE,"Compare weave pitch with adjacent undisturbed regions."),
    "Metal":("metal",OUTLINE,"Inspect burrs in an edge view. Paper fiber tests do not establish metal wear."),
    "Lenticular":("lenticular",SURFACE,"Compare grooves at the same angle before assessing print shifts."),
    "Embossed":("embossed|embossing",RELIEF,"Compare raised outlines against the intended design."),
    "Debossed":("debossed|debossing",RELIEF,"Compare recessed outlines with a matching printing."),
    "Booklet":("booklet",OUTLINE,"Review hinge and leaf edges separately. Flat-card dimensions may not apply."),
    "Patch":("patch",RELIEF,"Inspect patch-window corners separately from fabric texture."),
}
PROFILES.update({name:(checks,note) for name,(_,checks,note) in SPECIAL.items()})
