"""Discovery vocabulary, not a verified release checklist.
Terms can overlap; never infer a specific parallel from a finish alone.
"""
import re

VOCABULARY = {
    "color": ("gold", "orange", "red", "black", "blue", "green", "purple", "pink", "aqua", "teal", "yellow", "white", "bronze", "copper", "silver", "magenta", "rose gold"),
    "optical": ("refractor", "superfractor", "prizm", "holo", "reverse holo", "x-fractor", "atomic refractor", "rainbow foil", "spectral", "shimmer", "sparkle"),
    "pattern": ("zebra", "tiger", "elephant", "snake skin", "peacock", "disco", "fast break", "mojo", "pulsar", "scope", "wave", "cracked ice", "lava", "velocity", "hyper", "laser", "checkerboard", "genesis", "honeycomb", "reactive", "master ball", "poke ball", "poké ball", "galactic", "cosmic", "dragon scale", "camo", "speckle", "sonar", "raywave", "mini diamond", "sapphire"),
    "distribution": ("first off the line", "fotl", "choice", "hobby", "retail", "asia", "mega box", "blaster", "exclusive"),
    "construction": ("acetate", "die-cut", "metal", "lenticular", "embossed", "textured", "canvas", "wood", "printing plate", "clear", "patch", "relic"),
    "insert": ("kaboom", "downtown", "color blast", "manga", "stained glass", "color wheel", "starcade", "alter ego"),
    "rarity": ("illustration rare", "special illustration rare", "ultra rare", "hyper rare", "secret rare", "double rare", "art rare", "alternate art", "full art", "serialized", "enchanted", "manga rare"),
}

PRODUCT_FAMILIES = {
    "Topps": ("Chrome", "Finest", "Inception", "Sapphire", "Cosmic Chrome", "Heritage", "Stadium Club", "Pristine", "Museum Collection", "Dynasty", "Tribute", "Triple Threads", "Archives", "Allen & Ginter", "Series 1", "Series 2", "Update"),
    "Bowman": ("Chrome", "Draft", "Sterling", "Sapphire", "Best", "Platinum"),
    "Panini": ("Prizm", "Select", "Mosaic", "Optic", "Donruss", "Origins", "Phoenix", "Revolution", "Absolute", "Immaculate", "National Treasures", "Rookies & Stars", "Spectra", "One", "Contenders", "Flawless", "Obsidian", "Certified", "Chronicles", "Illusions", "Prestige", "Score", "Luminance", "Clearly Donruss", "Court Kings", "Noir"),
    "Upper Deck": ("Series 1", "Series 2", "Extended Series", "SP Authentic", "Metal Universe", "Allure", "The Cup", "O-Pee-Chee", "Ultimate Collection"),
    "Pokemon": ("Pokemon TCG",),
    "Other TCG": ("Magic: The Gathering", "One Piece", "Yu-Gi-Oh!", "Lorcana", "Flesh and Blood", "Dragon Ball", "Star Wars Unlimited"),
}

def discover_terms(text):
    """Return literal text matches, not visual recognition or identity."""
    return {category: [term for term in terms if re.search(
        r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.IGNORECASE)]
        for category, terms in VOCABULARY.items()}

def inspection_guidance(finish="", construction=""):
    """Advisory only: do not suppress defects or alter grade ceilings."""
    terms = discover_terms(f"{finish} {construction}")
    notes = []
    if terms["optical"] or terms["pattern"]:
        notes.append("Compare against the same verified finish under multiple lighting angles; foil reflections and printed patterns alone are not damage.")
    if terms["construction"]:
        notes.append("Compare intentional contours, texture and material against a verified reference before classifying anomalies.")
    return {"advisory_only": True, "grade_adjustment": None, "notes": notes}
