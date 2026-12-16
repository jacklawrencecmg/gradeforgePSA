"""Opt-in card identity and reference inspection. No external photo transmission,
no claim of verified identity, and no effect on grade ceilings.
"""
from __future__ import annotations
import re
import shutil
import subprocess
import cv2
import numpy as np
from .cv.detect import decode_image, detect_card, rectify
from .cv.register import register_ecc
from .cv.optical import compare_registered

def _image(data):
    img=decode_image(data)
    if img is None:
        raise ValueError("Image could not be decoded")
    return img

def _card(data,width=640):
    img=_image(data)
    det=detect_card(img)
    if not det.ok:
        raise ValueError("Entire card not located; retake square-on")
    return rectify(img,det,width)

def text_candidates(text):
    lines=[re.sub(r"\s+"," ",line).strip()[:120] for line in text.splitlines() if line.strip()]
    years=sorted(set(re.findall(r"\b(?:19[0-9]{2}|20[0-9]{2})\b",text)))
    numbers=list(dict.fromkeys(re.findall(r"(?:#|\bNo\.?\s*)([A-Z0-9-]{1,12})(?![A-Z0-9-])|\b([0-9]{1,4}/[0-9]{1,4})\b",text,re.I)))
    return {"recognized_lines":lines[:25],"possible_years":years[:12],
            "possible_card_numbers":[a or b for a,b in numbers][:12],
            "note":"OCR suggestions only. Confirm player, set, year, number and parallel manually."}

def identify_card(data):
    if not shutil.which("tesseract"):
        return {"status":"unavailable","reason":"Local OCR runtime not installed"}
    rect,mask=_card(data,900)
    gray=cv2.cvtColor(rect,cv2.COLOR_BGR2GRAY)
    gray[mask==0]=255
    ok,encoded=cv2.imencode(".png",gray)
    if not ok:
        raise ValueError("Could not prepare card for OCR")
    try:
        proc=subprocess.run(["tesseract","stdin","stdout","--psm","11","-l","eng"],
                            input=encoded.tobytes(),stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,timeout=12,check=True)
    except (subprocess.TimeoutExpired,subprocess.CalledProcessError):
        return {"status":"unavailable","reason":"OCR did not complete; try a clearer image"}
    text=proc.stdout.decode("utf-8",errors="replace")[:6000]
    return {"status":"evaluated",**text_candidates(text)}

def compare_cards(first,second):
    a,ma=_card(first)
    b,mb=_card(second)
    if a.shape!=b.shape:
        raise ValueError("Card shapes differ")
    r=register_ecc(a,b,ma)
    if not r.get("ok"):
        return {"status":"unavailable","reason":r.get("reason","Registration failed")}
    h,w=ma.shape
    bm=cv2.warpAffine(mb,r["warp3"][:2],(w,h),flags=cv2.INTER_NEAREST|cv2.WARP_INVERSE_MAP)
    valid=(ma>0)&(bm>0)&(r["valid"]>0)
    values=compare_registered(a,r["aligned"],valid)
    return {"status":"evaluated","registration_cc":float(r["cc"]),
            "overlap_fraction":float(valid.mean()),"metrics":values,
            "note":"Compare like-for-like designs and finishes. Similarity is not verified identity, authenticity, grade or proof of damage."}
