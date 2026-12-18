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

def _request(method, url, **kwargs):
    # One bounded retry for transport failure or a transient gateway error.
    # A provider rate-limit response is never retried automatically.
    for attempt in (0,1):
        try:
            response=method(url,allow_redirects=False,timeout=(3,5),**kwargs)
        except (requests.Timeout,requests.ConnectionError):
            if attempt:
                raise
        else:
            if 300 <= response.status_code < 400:
                raise requests.RequestException("Unexpected redirect")
            if response.status_code not in (502,503,504) or attempt:
                return response
        time.sleep(.25)


def active_listings(query):
    global _token,_expiry,_last_call
    client=os.getenv("EBAY_API_KEY","")
    secret=os.getenv("EBAY_API_SECRET","")
    if os.getenv("GRADEFORGE_EBAY_BROWSE","").lower()!="true" or not(client and secret):
        return {"status":"unavailable","reason":"Optional eBay Browse integration is not configured"}
    query=query.strip()[:180]
    if len(query)<3:
        raise ValueError("Enter confirmed card details")
    if not _lock.acquire(timeout=.35):
        return {"status":"unavailable","reason":"Market search busy. Try again shortly."}
    try:
        now=time.monotonic()
        cached=_cache.get(query.casefold())
        if cached and now-cached[0]<600:
            return cached[1]
        if now-_last_call<2:
            return {"status":"unavailable","reason":"Market query rate limit; retry shortly"}
        _last_call=now
        try:
            if _token is None or now>=_expiry:
                r=_request(requests.post,"https://api.ebay.com/identity/v1/oauth2/token",
                    auth=(client,secret),data={"grant_type":"client_credentials","scope":"https://api.ebay.com/oauth/api_scope"})
                r.raise_for_status()
                token=r.json()
                _token=token["access_token"]
                _expiry=now+max(0,int(token.get("expires_in",0))-60)
            r=_request(requests.get,"https://api.ebay.com/buy/browse/v1/item_summary/search",
                headers={"Authorization":"Bearer "+_token,"X-EBAY-C-MARKETPLACE-ID":"EBAY_US"},
                params={"q":query,"limit":20,"filter":"buyingOptions:{FIXED_PRICE}"})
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
                    if price["currency"]!="USD" or not math.isfinite(amount) or amount<0 or p.username or p.password or p.scheme!="https" or not(p.hostname=="ebay.com" or (p.hostname or "").endswith(".ebay.com")):
                        continue
                    title=str(item.get("title",""))[:200]
                    if any(value and len(value)>=6 and (value in title or value in url) for value in (client,secret,_token)):
                        continue
                    rows.append({"title":title,"asking_price":amount,"url":url})
                except (KeyError,TypeError,ValueError):
                    continue
            out={"status":"evaluated","observed_at":int(time.time()),"listings":rows,"note":"Active asking prices only, not completed sales. Confirm exact set, parallel, grade, condition and shipping; no valuation is inferred."}
            if len(_cache)>=100:
                _cache.pop(next(iter(_cache)))
            _cache[query.casefold()]=(now,out)
            return out
        except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError,OverflowError):
            return {"status":"unavailable","reason":"eBay Browse request failed or API access is not approved"}
    finally:
        _lock.release()
