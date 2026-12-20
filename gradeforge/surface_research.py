"""Experimental calibrated four-light photometric stereo.
Relative integrated slopes only; not metric depth, grade or confirmed damage.
"""
from __future__ import annotations
import cv2
import numpy as np
from .card_intelligence import _card
from .cv.register import register_ecc

# Equal-intensity directional illumination, 45 degrees from surface normal.
# Input order: from image right, left, bottom, top.
LIGHTS=np.array([[1,0,1],[-1,0,1],[0,1,1],[0,-1,1]],float)/np.sqrt(2)

def solve_surface(images, valid):
    data=np.asarray(images,float)
    valid=np.asarray(valid,bool)
    if data.ndim!=3 or data.shape[0]!=4 or data.shape[1:]!=valid.shape:
        raise ValueError("Four equally sized calibrated light images required")
    valid=valid & np.isfinite(data).all(axis=0) & (data>.01).all(axis=0) & (data<.98).all(axis=0)
    if valid.mean()<.75:
        return {"status":"unavailable","reason":"Insufficient common well-exposed surface"}
    g=np.einsum("ij,jhw->ihw",np.linalg.pinv(LIGHTS),data)
    n=np.linalg.norm(g,axis=0)
    pred=np.einsum("ij,jhw->ihw",LIGHTS,g)
    err=np.sqrt(np.mean((data-pred)**2,axis=0))/np.maximum(data.mean(axis=0),1e-6)
    valid &= (n>1e-4)&(g[2]>.1*n)&(err<.12)
    if valid.mean()<.75:
        return {"status":"unavailable","reason":"Lighting/model disagreement; glossy cards or uncontrolled lighting cannot support reconstruction"}
    p=np.where(valid,-g[0]/np.maximum(g[2],1e-6),0)
    q=np.where(valid,-g[1]/np.maximum(g[2],1e-6),0)
    # Remove tilt; Fourier integration has periodic boundary assumptions.
    p=np.where(valid,p-np.median(p[valid]),0)
    q=np.where(valid,q-np.median(q[valid]),0)
    ky=2*np.pi*np.fft.fftfreq(p.shape[0])[:,None]
    kx=2*np.pi*np.fft.fftfreq(p.shape[1])[None,:]
    denom=kx*kx+ky*ky
    denom[0,0]=1.
    z=np.fft.ifft2((-1j*kx*np.fft.fft2(p)-1j*ky*np.fft.fft2(q))/denom).real
    z-=np.median(z[valid])
    scale=float(np.percentile(np.abs(z[valid]),98))
    if scale<1e-8:
        z[:]=0
    else:
        z=np.clip(z/scale,-1,1)
    # Do not differentiate across holes or unobserved boundaries.
    interior=cv2.erode(valid.astype(np.uint8),np.ones((3,3),np.uint8),
                       borderType=cv2.BORDER_CONSTANT,borderValue=0)>0
    curvature=(np.gradient(p,axis=1)+np.gradient(q,axis=0))/2
    def grid(field,mask):
        return np.where(mask,np.round(field,5).astype(object),None).tolist()
    maps={"curvature":grid(curvature,interior),"diffuse_response":grid(n,valid),
          "fit_residual":grid(err,valid),
          "normals":[grid(component/np.maximum(n,1e-8),valid) for component in g]}
    return {"status":"evaluated","maps":maps,"height":[[round(float(z[y,x]),4) if valid[y,x] else None for x in range(z.shape[1])] for y in range(z.shape[0])],
            "coverage":float(valid.mean()),"relative_residual":float(np.median(err[valid])),
            "note":"Normalized relative relief under calibrated diffuse lighting assumptions. Not physical depth, confirmed damage or a grading result."}

def reconstruct(photos):
    if len(photos)!=4:
        raise ValueError("Four directional-light photographs required")
    if len(set(photos))!=4:
        return {"status":"unavailable","reason":"Use four distinct exposures with different lighting directions."}
    frames=[_card(b,640) for b in photos]
    base,mask=frames[0]
    valid=mask>0
    aligned=[base]
    h,w=mask.shape
    for img,m in frames[1:]:
        r=register_ecc(base,img,mask,m)
        if not r.get("ok"):
            return {"status":"unavailable","reason":"Lighting views did not align reliably"}
        support=cv2.warpAffine(m,r["warp3"][:2],(w,h),flags=cv2.INTER_NEAREST|cv2.WARP_INVERSE_MAP)
        valid &= (support>0)&(r["valid"]>0)
        aligned.append(r["aligned"])
    size=(48,64)
    mask_small=cv2.resize(valid.astype(np.float32),size,interpolation=cv2.INTER_AREA)>.999
    def linear(image):
        x=cv2.cvtColor(cv2.resize(image,size,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY).astype(float)/255
        return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
    return solve_surface([linear(x) for x in aligned],mask_small)
