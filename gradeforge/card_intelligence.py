"""Local OCR and reference inspection. Photos never leave this process and its local OCR worker."""
from __future__ import annotations
import re
import os
import threading
from functools import lru_cache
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
    numbers=list(dict.fromkeys(re.findall(r"(?:#[ \t]*|\bNo(?:\.[ \t]*|[ \t]+|(?=\d)))([A-Z0-9-]{1,12})(?![A-Z0-9-])|\b([0-9]{1,4}/[0-9]{1,4})\b",text,re.I)))
    # Product tokens are OCR observations, not verified checklist matches.
    products = [name for name in ("Mosaic", "Prizm", "Optic", "Select", "Chrome", "Finest", "Inception")
                if re.search(r"\b" + re.escape(name) + r"\b", text, re.I)]
    manufacturers = [name for name in ("Panini", "Topps", "Bowman", "Upper Deck", "Donruss")
                     if re.search(r"\b" + re.escape(name) + r"\b", text, re.I)]
    return {"possible_products": products, "possible_manufacturers": manufacturers,
            "recognized_lines":lines[:25],"possible_years":years[:12],
            "possible_card_numbers":[a or b for a,b in numbers][:12],
            "note":"OCR suggestions only. Confirm player, set, year, number and parallel manually."}

_ocr_slots = threading.BoundedSemaphore(2)


@lru_cache(maxsize=1)
def languages():
    try:
        proc = subprocess.run(["tesseract", "--list-langs"], capture_output=True, timeout=3, check=True)
        available = set(proc.stdout.decode("utf-8", "replace").split())
        return "+".join(lang for lang in ("eng", "jpn", "fra", "deu", "spa", "ita", "por", "kor", "chi_sim") if lang in available)
    except (OSError, subprocess.SubprocessError):
        return ""


def read_rect(rect, mask=None):
    """Read an existing card crop. Bound CPU and latency independently of grade calculation."""
    if not shutil.which("tesseract") or not languages():
        return {"status":"unavailable","reason":"Local OCR runtime not installed"}
    gray=cv2.cvtColor(rect,cv2.COLOR_BGR2GRAY)
    if mask is not None:
        gray[mask==0]=255
    if gray.shape[1] > 900:
        gray=cv2.resize(gray,(900,round(gray.shape[0]*900/gray.shape[1])),interpolation=cv2.INTER_AREA)
    ok,encoded=cv2.imencode(".png",gray,[cv2.IMWRITE_PNG_COMPRESSION,1])
    if not ok or not _ocr_slots.acquire(timeout=1):
        return {"status":"unavailable","reason":"Local OCR busy. Confirm the details manually."}
    try:
        proc=subprocess.run(["tesseract","stdin","stdout","--psm","11","-l",languages()],
                            input=encoded.tobytes(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            env={"PATH":os.environ.get("PATH",""),"OMP_THREAD_LIMIT":"1"},timeout=6,check=True)
    except (OSError,subprocess.SubprocessError):
        return {"status":"unavailable","reason":"OCR did not complete. Try a clearer image."}
    finally:
        _ocr_slots.release()
    text=proc.stdout.decode("utf-8",errors="replace")[:6000]
    return {"status":"evaluated",**text_candidates(text)}


def read_identity_regions(rect, mask=None, *, reader=None):
    """Use the calling pipeline's OCR provider for both passes."""
    read = reader or read_rect
    def recognize(image, valid):
        return read(image) if reader is not None and valid is None else read(image, valid)

    result = recognize(rect, mask)
    if result.get("status") != "evaluated":
        return result
    parsed = text_candidates("\n".join(result.get("recognized_lines", [])))
    # A sparse full-card OCR pass may miss a small nameplate. Retry a
    # bounded lower-card region only when no product or number was read.
    if any(result.get(k) or parsed[k] for k in ("possible_products", "possible_card_numbers")):
        return result
    start = rect.shape[0] * 2 // 3
    lower = recognize(rect[start:], mask[start:] if mask is not None else None)
    if lower.get("status") != "evaluated":
        return result
    # Reserve room for recovered text even if the full-card pass hit
    # the line limit. Preserve full-card metadata across the merge.
    lines = list(dict.fromkeys(result.get("recognized_lines", []) + lower.get("recognized_lines", [])))
    merged = text_candidates("\n".join(lines))
    if len(lines) > 25:
        merged["recognized_lines"] = lines[:15] + lines[-10:]
    return {**result, **merged, "ocr_regions": ["full_card", "lower_third"]}


def identify_card(data):
    return read_identity_regions(*_card(data, 900))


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
