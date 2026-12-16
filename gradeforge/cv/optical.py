"""Bounded, deterministic optical diagnostics. These are image statistics, not
validated defect probabilities. Registration comparisons are not grade penalties.
"""
from __future__ import annotations

import cv2
import numpy as np

OPTICAL_CHECKS = (
    "gabor_orientation_0",
    "gabor_orientation_45",
    "gabor_orientation_90",
    "gabor_orientation_135",
    "gabor_anisotropy",
    "frequency_low_fraction",
    "frequency_mid_fraction",
    "frequency_high_fraction",
    "texture_lbp_entropy",
    "texture_lbp_uniform_fraction",
    "registered_ssim",
    "registered_gradient_agreement",
)


def optical_metrics(gray, valid):
    """Use only fully supported neighborhoods; bound filter and FFT cost."""
    gray = np.asarray(gray, dtype=np.float32) / 255.0
    valid = np.asarray(valid, dtype=bool)
    if min(gray.shape) < 25 or valid.sum() < 625:
        return {}
    support = cv2.erode(valid.astype(np.uint8), np.ones((17, 17), np.uint8),
                        borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    if support.sum() < 100:
        return {}
    filled = np.where(valid, gray, float(np.mean(gray[valid]))).astype(np.float32)
    out = {}
    responses = []
    for angle in (0, 45, 90, 135):
        kernel = cv2.getGaborKernel((15, 15), 3.0, np.deg2rad(angle), 6.0, .6, 0,
                                    ktype=cv2.CV_32F)
        kernel -= kernel.mean()
        kernel /= max(float(np.abs(kernel).sum()), 1e-8)
        response = cv2.filter2D(filled, cv2.CV_32F, kernel)
        value = float(np.abs(response[support]).mean())
        responses.append(value)
        out[f"gabor_orientation_{angle}"] = value
    out["gabor_anisotropy"] = (max(responses) - min(responses)) / max(max(responses), 1e-8)

    # FFT only for substantially complete views; masks can create artificial spectral edges.
    if valid.mean() >= .95:
        window = np.outer(np.hanning(gray.shape[0]), np.hanning(gray.shape[1]))
        spectrum = np.abs(np.fft.rfft2((filled - filled[valid].mean()) * window)) ** 2
        fy = np.fft.fftfreq(gray.shape[0])[:, None]
        fx = np.fft.rfftfreq(gray.shape[1])[None, :]
        freq = np.hypot(fx, fy)
        spectrum[0, 0] = 0
        # Account for omitted conjugate frequencies in rfft2.
        weights = np.full(spectrum.shape[1], 2.)
        weights[0] = 1.
        if gray.shape[1] % 2 == 0:
            weights[-1] = 1.
        spectrum *= weights
        total = spectrum.sum()
        if total > 1e-10:
            out.update(frequency_low_fraction=float(spectrum[freq < .1].sum()/total),
                       frequency_mid_fraction=float(spectrum[(freq >= .1) & (freq < .25)].sum()/total),
                       frequency_high_fraction=float(spectrum[freq >= .25].sum()/total))

    center = filled[1:-1, 1:-1]
    offsets = ((-1,-1),(-1,0),(-1,1),(0,1),(1,1),(1,0),(1,-1),(0,-1))
    bits = np.stack([filled[1+dy:gray.shape[0]-1+dy, 1+dx:gray.shape[1]-1+dx] >= center
                     for dy, dx in offsets], axis=0)
    local_valid = support[1:-1, 1:-1]
    codes = sum(bits[i].astype(np.uint16) << i for i in range(8))[local_valid]
    hist = np.bincount(codes, minlength=256).astype(float)
    prob = hist[hist > 0] / hist.sum()
    out["texture_lbp_entropy"] = float(-(prob * np.log2(prob)).sum())
    transitions = np.count_nonzero(bits != np.roll(bits, 1, axis=0), axis=0)
    out["texture_lbp_uniform_fraction"] = float((transitions[local_valid] <= 2).mean())
    return out


def compare_registered(reference, aligned, valid):
    """Compare already aligned BGR images on their common valid region."""
    if reference.shape != aligned.shape or valid.shape != reference.shape[:2]:
        return {}
    h,w = valid.shape
    scale = min(1., 640. / max(h,w))
    size = (max(1,round(w*scale)), max(1,round(h*scale)))
    if min(size) < 11:
        return {}
    def gray(image):
        return cv2.cvtColor(cv2.resize(image,size,interpolation=cv2.INTER_AREA),
                            cv2.COLOR_BGR2GRAY).astype(np.float32)/255.
    a,b = gray(reference),gray(aligned)
    support = cv2.resize(valid.astype(np.uint8),size,interpolation=cv2.INTER_NEAREST)
    support = cv2.erode(support,np.ones((11,11),np.uint8),
                        borderType=cv2.BORDER_CONSTANT,borderValue=0)>0
    support &= (a > .02) & (a < .98) & (b > .02) & (b < .98)
    if support.sum() < 100:
        return {}
    blur = lambda x: cv2.GaussianBlur(x,(11,11),1.5)
    ma,mb=blur(a),blur(b)
    va,vb=np.maximum(blur(a*a)-ma*ma,0),np.maximum(blur(b*b)-mb*mb,0)
    cov=blur(a*b)-ma*mb
    ssim=((2*ma*mb+.01**2)*(2*cov+.03**2))/((ma*ma+mb*mb+.01**2)*(va+vb+.03**2))
    out={"registered_ssim":float(np.clip(ssim[support].mean(),-1,1))}
    def gradient(x):
        return np.hypot(cv2.Sobel(x,cv2.CV_32F,1,0),cv2.Sobel(x,cv2.CV_32F,0,1))[support]
    ga,gb=gradient(a),gradient(b)
    if ga.std()>1e-6 and gb.std()>1e-6:
        out["registered_gradient_agreement"]=float(np.clip(np.corrcoef(ga,gb)[0,1],-1,1))
    return out
