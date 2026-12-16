"""Optional eBay Browse asking-price candidates. Never treat active listings as sales."""
from __future__ import annotations
import math
import os
import threading
import time
from urllib.parse import urlparse
import requests

_lock=threading.Lock()
_token=None
_expiry=0.
_cache={}
_last_call=0.

def active_listings(query):
    global _token,_expiry,_last_call
    client=os.getenv("EBAY_API_KEY","")
    secret=os.getenv("EBAY_API_SECRET","")
    if os.getenv("GRADEFORGE_EBAY_BROWSE","").lower()!="true" or not(client and secret):
        return {"status":"unavailable","reason":"Optional eBay Browse integration is not configured"}
    query=query.strip()[:180]
    if len(query)<3:
        raise ValueError("Enter confirmed card details")
    with _lock:
        now=time.monotonic()
        cached=_cache.get(query.casefold())
        if cached and now-cached[0]<600:
            return cached[1]
        if now-_last_call<2:
            return {"status":"unavailable","reason":"Market query rate limit; retry shortly"}
        _last_call=now
        try:
            if _token is None or now>=_expiry:
                r=requests.post("https://api.ebay.com/identity/v1/oauth2/token",
                    auth=(client,secret),data={"grant_type":"client_credentials","scope":"https://api.ebay.com/oauth/api_scope"},timeout=8)
                r.raise_for_status()
                token=r.json()
                _token=token["access_token"]
                _expiry=now+max(0,int(token.get("expires_in",0))-60)
            r=requests.get("https://api.ebay.com/buy/browse/v1/item_summary/search",
                headers={"Authorization":"Bearer "+_token,"X-EBAY-C-MARKETPLACE-ID":"EBAY_US"},
                params={"q":query,"limit":20,"filter":"buyingOptions:{FIXED_PRICE}"},timeout=8)
            if r.status_code==401:
                _token=None
            r.raise_for_status()
            rows=[]
            for item in r.json().get("itemSummaries",[]):
                try:
                    price=item["price"]
                    amount=float(price["value"])
                    url=item.get("itemWebUrl","")
                    p=urlparse(url)
                    if price["currency"]!="USD" or not math.isfinite(amount) or amount<0 or p.scheme!="https" or not(p.hostname=="ebay.com" or (p.hostname or "").endswith(".ebay.com")):
                        continue
                    rows.append({"title":str(item.get("title",""))[:200],"asking_price":amount,"url":url})
                except (KeyError,TypeError,ValueError):
                    continue
            out={"status":"evaluated","listings":rows,"note":"Active asking prices only, not completed sales. Confirm exact set, parallel, grade, condition and shipping; no valuation is inferred."}
            if len(_cache)>=100:
                _cache.pop(next(iter(_cache)))
            _cache[query.casefold()]=(now,out)
            return out
        except (requests.RequestException,ValueError,KeyError,TypeError):
            return {"status":"unavailable","reason":"eBay Browse request failed or API access is not approved"}
