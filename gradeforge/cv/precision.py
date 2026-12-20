"""Diagnostic measurements. Never translate optical responses to damage severity."""
import cv2
import numpy as np

VERSION = "2.0.1"
# Units, lower/upper bounds and operational definitions. None denotes an open limit.
TEXTURE = {
    "pair_contrast": ("levels²",0,225,"Mean squared difference at one pixel in 16-level co-occurrence matrix"),
    "pair_homogeneity": ("ratio",0,1,"Inverse squared difference moment, horizontal and vertical neighbours"),
    "pair_energy": ("ratio",0,1,"Sum of squared co-occurrence probabilities"),
    "pair_entropy": ("bits",0,8,"Joint entropy of adjacent luminance bins"),
    "pair_correlation": ("correlation",-1,1,"Pearson correlation of adjacent luminance bins"),
    "tensor_coherence": ("ratio",0,1,"Energy-weighted Scharr structure tensor anisotropy"),
    "tensor_junction_fraction": ("fraction",0,1,"High-energy neighbourhoods with two comparable gradient axes"),
    "ridge_response_p95": ("luminance/px²",0,None,"95th percentile absolute dominant Hessian eigenvalue"),
    "dog_mad": ("luminance",0,None,"Median absolute deviation of difference of Gaussians at 0.8 and 2 pixels"),
    "haar_detail_mad": ("luminance",0,None,"Median absolute deviation of diagonal Haar detail"),
    "haar_directionality": ("ratio",-1,1,"Horizontal versus vertical Haar detail energy balance"),
    "scale_energy_balance": ("ratio",0,1,"Fine Laplacian pyramid energy as share of fine and medium energy"),
    "red_green_edge_shift": ("sample px",-2,2,"Peak signed horizontal derivative correlation offset, red against green"),
    "blue_green_edge_shift": ("sample px",-2,2,"Peak signed horizontal derivative correlation offset, blue against green"),
}
GEOMETRY = {
    **{"border_"+k:("canvas px",0,None,"Measured "+k+" printed border width") for k in ("left","right","top","bottom")},
    "boundary_mad":("canvas px",0,None,"Median absolute deviation of border intercepts"),
    "opposite_width_ratio":("ratio",0,1,"Shorter over longer top and bottom projected edge"),
    "opposite_height_ratio":("ratio",0,1,"Shorter over longer left and right projected edge"),
    "max_angle_error":("degrees",0,90,"Largest absolute deviation from perpendicular in input projection"),
    "card_frame_fraction":("fraction",0,1,"Detected quadrilateral area divided by decoded image area"),
    "top_edge_angle":("degrees",-180,180,"Signed direction of top edge in decoded image coordinates"),
}
EXTRA = {**TEXTURE, **GEOMETRY}


def geometry(det, cen, source_size):
    values = {}
    if cen and cen.get("measurable"):
        for key in ("left","right","top","bottom"):
            values["border_"+key] = cen.get(key+"_px")
        values["boundary_mad"] = cen.get("boundary_mad_px")
    if not source_size or getattr(det, "quad", None) is None:
        return values
    q = np.asarray(det.quad, np.float32).reshape(4,2)
    edges = np.roll(q,-1,axis=0)-q
    lengths = np.linalg.norm(edges,axis=1)
    if lengths.min()<1:
        return values
    directions = edges/lengths[:,None]
    cosine = np.sum(directions*np.roll(directions,1,axis=0),axis=1)
    values.update(opposite_width_ratio=lengths[::2].min()/lengths[::2].max(),
                  opposite_height_ratio=lengths[1::2].min()/lengths[1::2].max(),
                  max_angle_error=np.degrees(np.arcsin(np.clip(abs(cosine).max(),0,1))),
                  top_edge_angle=np.degrees(np.arctan2(edges[0,1],edges[0,0])),
                  card_frame_fraction=cv2.contourArea(q)/np.prod(source_size))
    return values


def texture(sample, valid):
    """Only use fully supported, unclipped neighbourhoods at a bounded scale."""
    h,w=valid.shape
    if min(h,w)<32:
        return {}
    # Exclude clipped inputs before area averaging can hide glare.
    native = cv2.cvtColor(sample,cv2.COLOR_BGR2GRAY)
    valid = valid & (native>4) & (native<251)
    if max(h,w)>384:
        size=(round(w*384/max(w,h)),round(h*384/max(w,h)))
        sample=cv2.resize(sample,size,interpolation=cv2.INTER_AREA)
        valid=cv2.resize(valid.astype(np.float32),size,interpolation=cv2.INTER_AREA)>.9999
    gray=cv2.cvtColor(sample,cv2.COLOR_BGR2GRAY) if max(h,w)>384 else native
    mask=cv2.erode(valid.astype('uint8'),np.ones((15,15),'uint8'),
                   borderType=cv2.BORDER_CONSTANT,borderValue=0)>0
    if mask.sum()<256:
        return {}
    x=gray.astype(np.float32)
    bins=gray//16
    pairs=sum(np.bincount((16*bins[mask]+np.roll(bins,-1,axis)[mask]),minlength=256) for axis in (0,1))
    p=pairs.reshape(16,16)/pairs.sum()
    i,j=np.indices(p.shape)
    d=(i-j)**2
    a,b=i-(p*i).sum(),j-(p*j).sum()
    std=np.sqrt((p*a*a).sum()*(p*b*b).sum())
    out=dict(pair_contrast=(p*d).sum(),pair_homogeneity=(p/(1+d)).sum(),
             pair_energy=(p*p).sum(),pair_entropy=-(p[p>0]*np.log2(p[p>0])).sum())
    if std>0:
        out["pair_correlation"]=np.clip((p*a*b).sum()/std,-1,1)
    dx=cv2.Scharr(x,-1,1,0,scale=1/32)
    dy=cv2.Scharr(x,-1,0,1,scale=1/32)
    xx,yy,xy=(cv2.blur(v,(5,5))[mask] for v in (dx*dx,dy*dy,dx*dy))
    energy=xx+yy
    anis=np.hypot(xx-yy,2*xy)
    if energy.sum()>0:
        out["tensor_coherence"]=min(1.,anis.sum()/energy.sum())
        out["tensor_junction_fraction"]=((energy>np.percentile(energy,90)) & (anis<.5*energy)).mean()
    fine=cv2.GaussianBlur(x,(7,7),.8)
    mid=cv2.GaussianBlur(x,(13,13),2)
    xx,yy,xy=(cv2.Sobel(fine,-1,a,b,scale=.25)[mask] for a,b in ((2,0),(0,2),(1,1)))
    out["ridge_response_p95"]=np.percentile((abs(xx+yy)+np.hypot(xx-yy,2*xy))/2,95)
    def mad(v):
        return np.median(abs(v-np.median(v)))
    out["dog_mad"]=mad((fine-mid)[mask])
    a,b,c,d=(v[mask] for v in (x,np.roll(x,-1,0),np.roll(x,-1,1),np.roll(x,(-1,-1),(0,1))))
    out["haar_detail_mad"]=mad((a-b-c+d)/2)
    h,v=np.mean((a+b-c-d)**2),np.mean((a+c-b-d)**2)
    if h+v:
        out["haar_directionality"]=(h-v)/(h+v)
    def residual(u):
        return u-cv2.pyrUp(cv2.pyrDown(u),dstsize=u.shape[::-1])
    small=cv2.pyrDown(x)
    lowmask=cv2.erode(mask.astype('uint8'),np.ones((9,9),'uint8'))[::2,::2]>0
    if lowmask.any():
        high=np.mean(residual(x)[mask]**2)
        low=np.mean(residual(small)[lowmask]**2)
        if high+low:
            out["scale_energy_balance"]=high/(high+low)
    gradients=cv2.Sobel(sample,cv2.CV_32F,1,0)
    green=gradients[:,:,1][mask]
    for idx,key in ((0,"blue"),(2,"red")):
        scores=[]
        for shift in range(-2,3):
            channel=np.roll(gradients[:,:,idx],-shift,axis=1)[mask]
            den=np.linalg.norm(channel)*np.linalg.norm(green)
            scores.append(float((green*channel).sum()/den) if den else 0.)
        if max(scores)>.65 and max(scores)-sorted(scores)[-2]>.03:
            out[key+"_green_edge_shift"]=int(np.argmax(scores))-2
    return out


def measure(row, specs, fn, *args):
    """Isolate diagnostic errors from the established evidence and score paths."""
    from time import perf_counter
    start=perf_counter()
    checks=row.setdefault("diagnostics",{})
    try:
        values=fn(*args)
        for name,(_,lo,hi,_) in specs.items():
            v=values.get(name)
            if v is None:
                checks[name]={"status":"insufficient_evidence"}
            elif not np.isfinite(v) or v<lo or (hi is not None and v>hi):
                checks[name]={"status":"failed","reason":"outside range"}
            else:
                checks[name]={"status":"measured","value":round(float(v),6)}
    except (ValueError,TypeError,ArithmeticError,cv2.error,IndexError) as exc:
        for name in specs:
            checks[name]={"status":"failed","reason":type(exc).__name__}
    row.setdefault("diagnostic_ms",{})[fn.__name__]=round(1000*(perf_counter()-start),2)
