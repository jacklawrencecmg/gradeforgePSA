"""Conservative front-only gate for the free centering calculator.

This is an OCR/portrait heuristic, not a trained side classifier. Unknown or
unavailable results must never unlock the calculator.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata

import cv2

from .card_intelligence import _image
from .cv.detect import detect_card, rectify, CARD_W_MM
from .cv.quality import assess_quality, MIN_PX_ANY
from .cv.surface import glare_report

BACK_MARKERS = re.compile(
    r"\b(?:career (?:stats|statistics|totals|highlights)|season (?:stats|statistics|totals)|"
    r"major league (?:record|totals)|year by year|statistical record|deckmaster|"
    r"not for individual sale|officially licensed product|collect all|"
    r"printed in (?:usa|u\.s\.a\.|japan|canada|china)|manufactured by|"
    r"the trading card company|for more information visit)\b", re.I
)
BIO_MARKERS = re.compile(r"\b(?:height|weight|born|birthplace|hometown|drafted|college|bats|throws)\b", re.I)
FRONT_MARKERS = re.compile(
    r"\b(?:hp\s*\d{2,3}|\d{2,3}\s*hp|atk\s*[/:]?\s*\d+|def\s*[/:]?\s*\d+|"
    r"rated rookie|rookie card|rookie ticket|on card autograph|certified autograph issue|"
    r"basic pokemon|stage [12]|planeswalker|legendary creature)\b", re.I
)
SPORTS_STAT_HEADERS = re.compile(r"\b(?:avg|rbi|era|whip|ops|obp|fg%|ft%|ppg|apg|rpg|ypc|yds|tds|g\s+p\s+a|w\s+l\s+era)\b", re.I)


def classify_card_side(text: str, portrait: bool = False) -> dict:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    lines = [line.strip() for line in normalized.splitlines() if line.strip()]
    words = re.findall(r"[a-z0-9]+", normalized)
    number_rows = sum(len(re.findall(r"\b\d+(?:\.\d+)?\b", line)) >= 4 for line in lines)
    biological = len(set(BIO_MARKERS.findall(normalized)))
    stats = len(set(SPORTS_STAT_HEADERS.findall(normalized)))
    explicit_front = bool(FRONT_MARKERS.search(normalized))
    # Back evidence overrides even front-style words or a player portrait.
    if (BACK_MARKERS.search(normalized) or biological >= 2 or stats >= 3
            or number_rows >= 2 or ("pokemon" in normalized and not explicit_front
                                   and (normalized.count("pokemon") >= 2 or len(words) <= 4))):
        return {"side": "back", "reason": "This looks like a card back. Upload a clear photo of the front only."}
    copyright_or_number = bool(re.search(r'\b(?:copyright|all rights reserved|card no\.?|card number|licen[cs]ed)\b', normalized))
    if explicit_front or (portrait and 1 <= len(words) <= 22 and number_rows == 0 and biological == 0 and not copyright_or_number):
        return {"side": "front", "reason": "Front-side cues detected. Check the card edges to measure centering."}
    return {"side": "unknown", "reason": "The front could not be verified. Retake a clear, upright photo showing the front artwork."}


def inspect_centering_front(data: bytes) -> dict:
    if not shutil.which("tesseract"):
        return {"side": "unknown", "reason": "Automatic side verification is unavailable. Try again later."}
    original = _image(data)
    det = detect_card(original)
    if not det.ok:
        raise ValueError("Entire card not located")
    image, mask = rectify(original, det, 900)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray[mask == 0] = 255
    ok, encoded = cv2.imencode(".png", gray)
    if not ok:
        raise ValueError("Could not prepare card photo")
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "11", "-l", "eng"],
            input=encoded.tobytes(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=12,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        return {"side": "unknown", "reason": "Side verification did not complete. Retake the photo or try again."}
    text = result.stdout.decode("utf-8", errors="replace")[:6000]
    portrait = False
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if not cascade.empty():
            faces = cascade.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=6, minSize=(45, 45))
            portrait = len(faces) > 0
    except (cv2.error, AttributeError):
        pass
    result = classify_card_side(text, portrait)
    if result["side"] != "front":
        return result
    # Manual guides provide the printed border. Only require full-card
    # geometry and visibility here, never multi-light or macro evidence.
    glare = glare_report(image, mask, None, image.shape[1] / CARD_W_MM)
    quality = assess_quality(det, image, mask, {}, glare)
    reason = centering_limitation(det, original.shape, quality, glare)
    return dict(side="front", accepted=not reason, reason=reason or result["reason"])


def centering_limitation(det, shape, quality, glare):
    h, w = shape[:2]
    if any(x <= 1 or y <= 1 or x >= w-2 or y >= h-2 for x, y in det.quad):
        return "Include all four corners with a little space around the card."
    if det.card_width_px < MIN_PX_ANY:
        return "Move closer for more detail while keeping all four edges visible."
    if quality["perspective_skew"] > .08:
        return "Keep the camera directly above the flat card."
    if glare["clipped_fraction"] > .04:
        return "Move the light to reduce glare on the card."
    if quality["sharpness_var"] < 20:
        return "Hold steady and refocus on the printed borders."
    return ""
