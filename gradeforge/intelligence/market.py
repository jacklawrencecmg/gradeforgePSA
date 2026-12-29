"""Conservative title matching. No active offer contributes a realized price or ROI."""
from __future__ import annotations

import math
from statistics import median, quantiles
import re
import time
from collections import Counter
from typing import Protocol

from .. import market_browse
from .recognition import ALIASES, contains, extract, norm, number_in, numkey
from .taxonomy import GAMES
from .identify import seq

from ..standards import valid_recorded_grade

GRADERS = ("PSA","BGS","SGC","CGC","CSG","TAG","HGA","BVG","BAS","GMA","ISA","AGS")
EXCLUDE = re.compile(r"\b(?:reprints?|rp|customs?|digital|nft|facsimile|replica|reproduction|proxy|"
    r"mystery|packs?|boxes?|box break|breaks?|spots?|lots?|bundle|collection lot|team set|"
    r"empty|slab only|case only|holders?|labels? only|display case|no card|poster|photo only|"
    r"jersey only|game worn jersey only|signed ball|ticket stub|pick your|you pick|choose|"
    r"inspired by|keyword|read description|look alike|chase for|chance at|style of|not a|"
    r"psa ready|psa worthy|psa candidate|psa potential|psa submission|or better|or higher)\b")
GRADE = re.compile(r"\b("+"|".join(g.lower() for g in GRADERS)+r")\s*(?:(?:gem|mint|mt|pristine|nm|black label)\s*)*(10|[1-9](?:\.5)?)(?![\d.])",re.I)
NOTE = "Active eBay asking prices only. No completed sales or market valuation are available."


def query(card, company="raw", grade=None):
    if not card or not card.get("subject") or not card.get("product") or not card.get("number") or not card.get("year"):
        return None
    if company!="raw" and (company not in GRADERS or not valid_recorded_grade(company, grade)):
        return None
    tokens = [card.get("season") or card["year"], card.get("brand") or card.get("manufacturer"),
              card["product"],card.get("set"),card["subject"],"#"+card["number"],card.get("tier"),
              card.get("insert"),card.get("parallel"),card.get("edition"),card.get("rarity"),
              "1st Bowman" if card.get("first_bowman") else None,
              "/"+str(card["print_run"]) if card.get("print_run") else None,
              "Auto" if card.get("autograph") else None,card.get("memorabilia"),card.get("language"),
              *seq(card.get("finish")), *seq(card.get("pattern")), *seq(card.get("color"))]
    parts = []
    for token in tokens:
        if not token:
            continue
        part=str(token)
        if not part.startswith(("#","/")) and any(norm(part)==norm(item) or norm(part) in norm(item).split() for item in parts):
            continue
        if part==card.get("set") and card.get("product") and norm(card["product"]) in norm(part) and card.get("domain")!="Entertainment":
            continue
        parts.append(part)
    if company!="raw":
        parts.append(f"{company} {grade:g}")
    return " ".join(parts)[:180]


def match_title(card, title, company="raw", grade=None):
    t=norm(title)
    reason=[]
    evidence=[]
    def check(ok,field):
        (evidence if ok else reason).append(field)

    parsed=extract(title,card.get("domain"))
    check(not parsed["domain"] or set(parsed["domain"])=={card.get("domain")},"sport or game")
    check(not EXCLUDE.search(t) and not re.search(r"\b(?:lot of|with bonus|includes|combo|not|vs)\b",t),"single physical card")
    check(any(contains(t,a) for a in card.get("aliases",[]) + [card.get("subject")]),"subject")
    check(parsed["year"]==[card.get("year")],"year")
    season=re.search(r"\b(19\d{2}|20\d{2})[-/](\d{2})\b", title)
    if season:
        check(card.get("season")==season[1]+"-"+season[2],"season")
    number=card.get("number")
    check(number_in(title,number,True) and all(numkey(v)==numkey(number) for v in parsed["number"]),"card number")
    product=card.get("product")
    game=card.get("domain")
    if game in GAMES:
        check(bool(card.get("set")) and contains(t,card["set"]),"expansion")
    elif product=="Topps Baseball":
        check(contains(t,"Topps") and not parsed["product"],"product")
    else:
        check(bool(product) and contains(t,product) and not set(parsed["product"])-{product},"product")
        if product in ("Chrome","Series 1","Series 2","Inception") or game=="Entertainment":
            check(contains(t,card.get("brand")),"brand")
        if game=="Entertainment":
            check(contains(t,card.get("set")),"set")
    known={"Topps","Upper Deck","Panini","Leaf","Fleer","Bandai","Konami","Donruss","Bowman"}
    check(not (known & set(parsed["manufacturer"])-{card.get("manufacturer"),card.get("brand")}),"manufacturer")
    for key in ("tier","insert","language","edition","rarity","autograph","memorabilia","channel","artwork"):
        value=card.get(key)
        observed=set(parsed[key])
        if key=="artwork" and value and contains(t,value):
            observed.add(value)
        if key=="autograph" and value=="Autograph" and observed:
            observed={"Autograph"}
        if key=="language" and not observed and value=="English" and game not in GAMES:
            # English is the default sales language for the US sports search. No such assumption for TCGs.
            continue
        if value or observed:
            check(observed==set(seq(value)),key)
    expected=card.get("parallel")
    observed=parsed["parallel"]
    check((not observed or observed==["Base"]) if expected in (None,"Base") else observed==[expected],"parallel")
    for key in ("color","pattern","finish","construction"):
        got=set(parsed[key])
        target=set(seq(card.get(key)))
        if game in GAMES and key=="finish" and target and (got or not card.get("rarity") or game=="Magic: The Gathering"):
            check(got==target,key)
        elif key=="finish":
            check(not got-target-{"Chrome" if "chrome" in norm(product) else ""},key)
        elif key=="construction":
            check(not got-target-set(seq(card.get("memorabilia")))-set(seq(card.get("autograph"))),key)
        else:
            check(not got-target,key)
    if card.get("first_bowman") or "First Bowman" in parsed["variation"]:
        check(bool(card.get("first_bowman"))==("First Bowman" in parsed["variation"]),"first Bowman")
    for flag in ("Image Variation","Photo Variation","Error","Corrected Error","Short Print","Super Short Print","Ultra Short Print","Redemption"):
        if flag in parsed["variation"] or flag in seq(card.get("variation")):
            check((flag in parsed["variation"])==(flag in seq(card.get("variation"))),flag)
    run=card.get("print_run")
    denominators={r[1] for r in parsed["serial"]}
    check(not parsed["invalid_serial"] and denominators==({run} if run else set()),"print run")
    # A second grader or an unrecognized player/variant invalidates an exact comp.
    check(len(parsed["serial"]) <= 1, "multiple serial numbers")
    check(not re.search(r"\b(?:x\s*\d+|\d+\s*x|\d+\s+cards)\b",t), "quantity")
    if card.get("rookie") is False:
        check(not re.search(r"\b(?:rc|rookie)\b",t), "rookie")
    if card.get("serial_number") is not None:
        check(parsed["serial"] == [[card["serial_number"],run]], "serial number")
    allowed = set()
    for key in ("subject","aliases","manufacturer","brand","product","set","team","subset","tier","insert",
                "edition","artwork","rarity","parallel","finish","color","pattern","language","number",
                "autograph","memorabilia","variation","construction","channel","domain","season"):
        for token in seq(card.get(key)):
            allowed.update(norm(token).split())
    allowed.update("the a an card cards baseball basketball football hockey soccer rookie rc auto signed rpa refractor gem mint mt nm pristine graded raw ungraded first 1st edition series chrome".split())
    allowed.update(g.lower() for g in GRADERS)
    if "chrome" not in norm(product):
        allowed.discard("chrome")
    if "refractor" not in norm(expected) and "wave" not in norm(expected):
        allowed.discard("refractor")
    for field in ("product","parallel","edition","insert","rarity","language","autograph","memorabilia","tier","artwork","set","manufacturer"):
        for alias in ALIASES.get(card.get(field), ()) if isinstance(card.get(field),str) else ():
            allowed.update(norm(alias).split())
    check(not {w for w in t.split() if not w.isdigit() and w not in allowed}, "unrecognized description")
    normalized = re.sub(r"\b(?:beckett grading services|beckett)\b","bgs",title,flags=re.I)
    grades=GRADE.findall(normalized)
    if company=="raw":
        check(not grades and not re.search(r"\b(?:"+"|".join(g.lower() for g in GRADERS)+r"|graded|slabbed|beckett)\b",t),"raw")
    else:
        check(valid_recorded_grade(company, grade) and len(re.findall(r"\b(?:"+"|".join(GRADERS)+r")\b",normalized,re.I))==1 and len(grades)==1 and grades[0][0].upper()==company and float(grades[0][1])==grade
              and not re.search(r"\b(?:raw|ungraded|auto grade|auto only|authentic only)\b",t),"grading company and grade")
    return {"accepted":not reason,"match_score":round(100*len(evidence)/(len(reason)+len(evidence))),
            "matched":evidence,"conflicts":reason,"calibrated":False}


class MarketProvider(Protocol):
    def search(self, term: str) -> dict: ...


class TCGplayerOffers:
    """Adapter for an operator-provided authorized normalized offer feed, never sold prices."""
    source = "TCGplayer"

    def __init__(self, client):
        self.client = client

    def search(self, term):
        from urllib.parse import urlsplit
        from itertools import islice
        rows = []
        for item in islice(self.client.offers(term, timeout=5), 50):
            try:
                url = urlsplit(item["url"])
                price = float(item["price"])
                if (url.scheme == "https" and url.hostname in {"www.tcgplayer.com","tcgplayer.com"}
                        and not url.username and not url.password and item["currency"] == "USD"
                        and math.isfinite(price) and price > 0 and item["status"] == "active"):
                    rows.append(dict(title=str(item["title"])[:200], asking_price=price, url=item["url"]))
            except (ValueError, TypeError, KeyError):
                continue
        return {"status":"evaluated","listings":rows}


class EbayBrowse:
    source = "eBay Browse"
    def search(self, term):
        return market_browse.active_listings(term)


def listings(card, company="raw", grade=None, provider: MarketProvider | None = None):
    provider = provider or EbayBrowse()
    term=query(card,company,grade)
    result={"status":"confirmation_required","kind":"active_asking_price","listings":[],"rejections":{},
            "query":term,"note":NOTE,"market_confidence":None,"valuation":None,"latency_ms":0,
            "accepted":0,"rejected":0}
    result.update(source=getattr(provider, "source", "external"), asking_range_usd=None,
                  valuation_confidence=None, verified_sales_count=None)
    if isinstance(provider, TCGplayerOffers):
        result["note"]="Active TCGplayer offers only. No completed sales or valuation."
    if not term:
        result["reason"]="Confirm subject, year, product, card number and grading condition first."
        return result
    start=time.perf_counter()
    try:
        response=provider.search(term)
    except (TimeoutError,OSError,ValueError):
        response={"status":"unavailable","reason":"The market provider could not complete this search."}
    result["latency_ms"]=round((time.perf_counter()-start)*1000,2)
    if not isinstance(response,dict) or response.get("status") not in ("evaluated","unavailable") or (
            response["status"]=="evaluated" and not isinstance(response.get("listings"),list)):
        return {**result, "status":"unavailable","reason":"Invalid provider response"}
    result["status"]=response["status"]
    if response["status"]!="evaluated":
        result["reason"]=response.get("reason","Market provider unavailable.")
        return result
    result["observed_at"] = response.get("observed_at")
    dropped=Counter()
    seen=set()
    for listing in response["listings"]:
        amount = listing.get("asking_price") if isinstance(listing,dict) else None
        if (type(amount) not in (int,float) or not 0 < amount < math.inf
                or not isinstance(listing.get("title"),str)
                or not isinstance(listing.get("url"),str) or not listing["url"].startswith("https://")):
            dropped["invalid offer"] += 1
            result["rejected"] += 1
            continue
        match=match_title(card,listing["title"],company,grade)
        if match["accepted"]:
            key = listing["url"].split("#",1)[0]
            if isinstance(provider, EbayBrowse):
                key = key.split("?",1)[0]
            if key in seen:
                dropped["duplicate offer"] += 1
                result["rejected"] += 1
                continue
            seen.add(key)
            result["listings"].append({**listing,**match})
        else:
            dropped.update(match["conflicts"])
            result["rejected"]+=1
    result["rejections"]=dict(dropped)
    result["accepted"]=len(result["listings"])
    prices = [row["asking_price"] for row in result["listings"]]
    if prices:
        result["asking_median_usd"] = round(median(prices),2)
        if len(prices) >= 5:
            low, _, high = quantiles(prices, method="inclusive")
            fence = 1.5 * (high - low)
            for row in result["listings"]:
                row["outlier"] = not low - fence <= row["asking_price"] <= high + fence
        result["asking_range_usd"] = [min(prices), max(prices)]
    return result
