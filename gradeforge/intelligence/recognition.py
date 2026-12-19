"""Structured evidence extraction shared by local OCR, corrections and listing comparison."""
from __future__ import annotations

import re
from functools import lru_cache
from .taxonomy import DOMAINS, GAMES, MANUFACTURERS, PRODUCTS, TERMS, RARITIES, GAME_FINISHES, norm, values

ALIASES = {
    "Non-Foil":["Nonfoil"],
    "Upper Deck":["UD"],"National Treasures":["NT"],"O-Pee-Chee Platinum":["OPC Platinum","OPC Plat"],
    "Pokémon":["Pokemon TCG","ポケモン"],"Magic: The Gathering":["MTG"],"Yu-Gi-Oh!":["Yugioh"],
    "Topps":["Topps Company"],"Japanese":["JPN","JP","Japan"],"English":["EN","ENG"],
    "First Edition":["1st edition","1st ed"],"First Bowman":["1st Bowman","Bowman 1st","Bowman Chrome 1st"],
    "Reverse Holofoil":["Reverse Holo","Rev Holo","RH"],"Holofoil":["Holo","Holographic"],
    "Non-Holo":["Nonholo","Non foil"],"Full Art":["FA"],"Alternate Art":["Alt Art"],
    "Illustration Rare":["IR"],"Special Illustration Rare":["SIR"],"Special Art Rare":["SAR"],
    "Superfractor":["Super Fractor"],"Refractor":["Refr","Refrac"],"X-Fractor":["Xfractor"],
    "Gold Wave":["Gold Wave Refractor"],"Silver Prizm":["Silver Prizm","Prizm Silver"],
    "Zebra":["Zebra Prizm"],"Donruss Optic":["Optic"],"Young Guns":["YG"],
    "Young Guns Canvas":["UD Canvas Young Guns","Canvas Young Guns","Canvas YG","YG Canvas"],
    "Autograph":["Auto","Autographs","Signed","RPA"],"Patch":["RPA","Patch Auto"],
    "Die-Cut":["Diecut"],"Rookie":["RC","RPA"],"Super Short Print":["SSP"],"Short Print":["SP"],
    "Kaboom!":["Kaboom"],"Alter Ego":["Alter Egos"],"Downtown":["Downtown!"],
    "Premier Level":["Select Premier"],"Field Level":["Fieldlevel"],"Scarlet & Violet 151":["SV 151","Pokemon 151","151"],
    "Pokémon Card 151":["Pokemon 151","SV2a"],"Star Wars Chrome":["Chrome Star Wars"],
    "Black Lotus":["Black Lotus"],"Romance Dawn":["OP01","OP 01"],
}
BRANDS = list(PRODUCTS)
LINES = sorted({v for names in PRODUCTS.values() for v in names})
# Generic adjectives have no manufacturer or parallel meaning by themselves.
LINES = [p for p in LINES if p not in ("Black","Ice","Premier","Limited","Status","One","Score","Bowman","Magic: The Gathering")]
COLORS = {norm(v) for v in TERMS["color"]}
PARALLELS = [p for p in TERMS["parallel"] if norm(p) not in COLORS | {"mosaic","ice","prism","wave","sapphire"}]


def contains(text, label):
    padded = " " + text + " "
    return any(" " + norm(a) + " " in padded for a in (label, *ALIASES.get(label,[])) if norm(a))


@lru_cache(maxsize=100)
def lexicon(labels):
    d = {norm(a):name for name in labels for a in (name,*ALIASES.get(name,[]))}
    return d, re.compile(r"(?<!\w)(?:"+"|".join(map(re.escape,sorted(d,key=len,reverse=True)))+r")(?!\w)")


def hits(text, options):
    if not options:
        return []
    d,rx = lexicon(tuple(options))
    return list(dict.fromkeys(d[m[0]] for m in rx.finditer(text)))


def numkey(value):
    return re.sub(r"\b0+(?=\d)", "", norm(value)).replace(" ","")


def number_in(raw, number, allow_bare=False):
    if not number:
        return False
    # Require collector numbers to include the denominator. A print run is a different field.
    if "/" in number:
        a,b=number.split("/",1)
        return bool(re.search(r"(?<!\w)0*"+re.escape(a.lstrip("0") or "0")+r"\s*/\s*"+re.escape(b)+r"(?!\w)",raw,re.I))
    pattern = re.escape(number).replace(r"\-",r"[ -]?")
    if allow_bare and number.isdigit():
        raw = re.sub(r"(?i)\b(?:PSA|SGC|BGS|CGC|TAG|HGA|CSG|grade)\s*(?:gem\s*(?:mint|mt)\s*)?\d+(?:\.\d+)?|\d*\s*/\s*\d+", " ", raw)
    prefix = r"(?<![\w/])" if allow_bare or not number.isdigit() else r"(?:#|\bno\.?\s*|\bcard\s+)"
    return bool(re.search(prefix + r"\s*0*" + pattern + r"(?![\w/])",raw,re.I))


def extract(raw, domain=None):
    raw = raw[:6000]
    text = norm(raw)
    games = hits(text,GAMES)
    if not domain and games:
        domain=games[0]
    products = hits(text,LINES)
    if "Star Wars Chrome" in products:
        products = ["Chrome" if p == "Star Wars Chrome" else p for p in products]
    if "Prizm" in products and "Select" in products and ("zebra prizm" in text or "select prizm" in text):
        products.remove("Prizm")
    if "Bowman Chrome" in products and "Chrome" in products:
        products.remove("Chrome")
    if "Panini One" in products and "One Piece" in products:
        products.remove("Panini One")
    years = list(dict.fromkeys(int(v) for v in re.findall(r"(?<![\d/#])(?:18|19|20)\d{2}\b",raw)))
    codes = list(dict.fromkeys(x.upper() for x in re.findall(
        r"(?:#\s*|\bNo\.?\s+|\bcard\s+)(OP[0-9]{2}-[0-9]{3}|[A-Za-z]{0,5}-?\d{1,5}[A-Za-z]?|[A-Za-z]{1,6}-[A-Za-z]{1,5})(?![\w/])", raw, re.I)))
    codes += [v.upper() for v in re.findall(r"\b(?:BCP-?\d{1,4}|OP\d\d-\d{3}|RESA-[A-Z]+|IAPC-[A-Z]+|C\d{2,3})\b",raw,re.I)]
    fractions = re.findall(r"(?<!\w)(\d{0,6})\s*/\s*(\d{1,6})(?!\w)",raw)
    runs,invalid=[],False
    for a,b in fractions:
        if a and (domain in GAMES or (b in ("165","102","132") and len(a)==3)) and "serial" not in text:
            codes.append(a+"/"+b)
        elif (not a or 0<int(a)<=int(b)) and int(b)>0:
            runs.append([int(a) if a else None,int(b)])
        else:
            invalid=True
    if re.search(r"\b1\s+of\s+1\b",text):
        runs.append([1,1])
    parallels = hits(text,PARALLELS)
    if "Prizm" in products and "silver" in text.split() and not parallels:
        parallels.append("Silver Prizm")
    if "Select" in products and "zebra" in text.split() and "Zebra" not in parallels:
        parallels.append("Zebra")
    if "O-Pee-Chee Platinum" in products and "rainbow" in text.split():
        parallels.append("Rainbow")
    if domain in GAMES:
        parallels=[]
    gamespecific = values(GAME_FINISHES.get(domain,""))
    finishes = hits(text,TERMS["finish"]+gamespecific)
    if domain and domain!="Pokémon":
        finishes=[x for x in finishes if x not in GAME_FINISHES["Pokémon"].split("|")]
    color_text = text.replace("black lotus","").replace("black diamond","").replace("gold standard","").replace("o pee chee platinum","").replace("opc platinum","")
    features = {"year":years,"product":products,"brand":hits(text,BRANDS),
        "manufacturer":hits(text,MANUFACTURERS),"number":list(dict.fromkeys(codes)),
        "parallel":parallels,"finish":finishes,"color":hits(color_text,TERMS["color"]),
        "rarity":hits(text,values(RARITIES.get(domain,""))),"domain":hits(text,DOMAINS),
        "serial":runs,"invalid_serial":invalid}
    if "Rainbow" in parallels:
        features["color"]=[x for x in features["color"] if x!="Rainbow"]
    for kind in ("tier","channel","edition","autograph","memorabilia","insert","construction","variation","artwork","language","pattern"):
        features[kind]=hits(text,TERMS[kind])
    if domain == "Magic: The Gathering" and contains(text, domain):
        features["product"] = [domain]
    if domain=="Pokémon":
        features["product"]=["Pokémon TCG"] if "pokemon" in text or "ポケモン" in text else products
        features["color"]=[]
        features["parallel"]=[]
    if re.search(r"[\u3040-\u30ff]",raw) and "Japanese" not in features["language"]:
        features["language"].append("Japanese")
    if "Zebra" in parallels:
        features["pattern"]=["Zebra"]
    if domain=="Pokémon":
        features["gameplay"]=list(dict.fromkeys(re.findall(r"\b(?:EX|ex|GX|VSTAR|VMAX|V)\b",raw)))
    return features
