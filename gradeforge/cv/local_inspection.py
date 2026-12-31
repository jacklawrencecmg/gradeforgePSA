"""Independent image-local candidate localization, without pretending printed
artwork or reflections are damage. All coordinates refer to the inspected image.
Only verified regions contribute to card measurements. Unmatched corner
observations stay separate and never change grade ceilings.
"""
from __future__ import annotations
import base64
import cv2
import numpy as np

LOCAL_CHECKS = ("local_bright_candidate_count", "local_dark_candidate_count",
                "local_linear_candidate_count", "local_candidate_coverage")


def inspect_local(image, mask):
    if image is None or mask is None or image.shape[:2] != mask.shape:
        return None
    h,w = mask.shape
    scale = min(1., 1024/max(h,w))
    size = (max(1,round(w*scale)),max(1,round(h*scale)))
    if min(size)<64:
        return None
    gray = cv2.cvtColor(cv2.resize(image,size,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
    valid = cv2.resize((mask>0).astype(np.uint8),size,interpolation=cv2.INTER_NEAREST)
    # Never mistake a crop boundary or mask boundary for a card defect.
    valid = cv2.erode(valid,np.ones((17,17),np.uint8),borderType=cv2.BORDER_CONSTANT,borderValue=0)>0
    valid &= (gray>8)&(gray<247)
    valid_count = cv2.countNonZero(valid.astype(np.uint8))
    if valid_count < 400:
        return None
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9))
    responses = {"bright":cv2.morphologyEx(gray,cv2.MORPH_TOPHAT,kernel),
                 "dark":cv2.morphologyEx(gray,cv2.MORPH_BLACKHAT,kernel)}
    candidates=[]
    counts={"bright":0,"dark":0,"linear":0}
    combined=np.zeros(gray.shape,np.float32)
    binary=np.zeros(gray.shape,bool)
    for kind,response in responses.items():
        vals=response[valid].astype(float)
        median=float(np.median(vals))
        mad=float(np.median(np.abs(vals-median)))
        threshold=max(18.,median+6*max(1.,1.4826*mad))
        active=(response>=threshold)&valid
        combined=np.maximum(combined,np.where(active,np.minimum(response.astype(np.float32)/max(threshold,1)/3,1),0))
        binary |= active
        n,labels,stats,_=cv2.connectedComponentsWithStats(active.astype(np.uint8),connectivity=8)
        for k in range(1,n):
            x,y,bw,bh,area=map(int,stats[k])
            if area<5 or area>valid_count*.15:
                continue
            counts[kind]+=1
            linear=max(bw,bh)/max(1,min(bw,bh))>=4 and max(bw,bh)>=12
            counts["linear"]+=int(linear)
            candidates.append({"kind":kind,"linear_shape":bool(linear),
                "box_normalized":[round(x/size[0],5),round(y/size[1],5),round(bw/size[0],5),round(bh/size[1],5)],
                "response":round(float(response[y:y+bh,x:x+bw][labels[y:y+bh,x:x+bw]==k].max())/255,4)})
    # Downsample the response and mask to a compact fixed-size report grid.
    grid=16
    heat=cv2.resize(combined,(grid,grid),interpolation=cv2.INTER_AREA)
    coverage=cv2.resize(valid.astype(np.float32),(grid,grid),interpolation=cv2.INTER_AREA)
    cells=[[None if coverage[y,x]<.25 else round(float(heat[y,x]),4)
            for x in range(grid)] for y in range(grid)]
    # Same coordinate space as the grid; omit pixels outside the verified card region.
    preview_scale = min(1., 320 / max(h,w))
    preview_size = (max(1,round(w*preview_scale)),max(1,round(h*preview_scale)))
    preview = cv2.resize(image,preview_size,interpolation=cv2.INTER_AREA)
    preview_mask = cv2.resize((mask>0).astype(np.uint8),preview_size,interpolation=cv2.INTER_NEAREST)>0
    preview[~preview_mask] = 235
    ok, encoded = cv2.imencode(".jpg",preview,[cv2.IMWRITE_JPEG_QUALITY,72])
    preview_b64 = base64.b64encode(encoded.tobytes()).decode("ascii") if ok else None
    candidates.sort(key=lambda x:x["response"],reverse=True)
    return {"measurements":{"local_bright_candidate_count":counts["bright"],
                            "local_dark_candidate_count":counts["dark"],
                            "local_linear_candidate_count":counts["linear"],
                            "local_candidate_coverage":float(binary[valid].mean())},
            "candidates":candidates[:40],"candidate_count":len(candidates),
            "heatmap":cells,"preview_jpeg_base64":preview_b64,"preview_size":list(preview_size),"coordinate_space":"inspected_image_normalized",
            "note":"Independent optical candidate signals, not confirmed damage. Artwork, dust, lighting and compression can produce similar responses."}


def _matched_edges(image, transform, slot, canvas_shape):
    """Follow fragmented edges close to a verified tip in a 7 mm window.

    The transform only locates the search area. Both edge positions must be
    supported by real colour transitions, with background on the outside.
    Measure the angle back in the photograph, not in rectified coordinates.
    """
    h, w = canvas_shape[:2]
    origin = np.array([w - 1 if slot[-1] == "r" else 0, h - 1 if slot[-2] == "b" else 0])
    # Mirror each corner to the top left, with 48 px of exterior margin.
    sx, sy = np.where(origin, -1., 1.) * (220 * 63.5 / (6 * w))
    warp = np.array([[sx, 0, 48 - sx*origin[0]], [0, sy, 48 - sy*origin[1]], [0, 0, 1]]) @ transform
    patch = cv2.warpPerspective(image, warp, (256, 256))
    valid = cv2.warpPerspective(np.full(image.shape[:2], 255, np.uint8), warp, (256, 256))
    patch = cv2.GaussianBlur(patch, (5, 5), .9).astype(np.float32)
    lines = []
    for pixels, mask in ((patch, valid), (patch.swapaxes(0, 1), valid.T)):
        # Scan both sides of the expected boundary. Skip the tip itself.
        strength = np.linalg.norm(pixels[70:242, 10:92] - pixels[70:242, 4:86], axis=2)
        strength[(mask[70:242, 4:86] < 255) | (mask[70:242, 10:92] < 255)] = 0
        x, y = strength.argmax(axis=1) + 7, np.arange(70, 242)
        strong = strength.max(axis=1) > 18
        if strong.mean() < .75:
            return None
        pts = np.float32(np.column_stack((x[strong], y[strong])))
        vx, vy, cx, cy = cv2.fitLine(pts, cv2.DIST_HUBER, 0, .01, .01).ravel()
        if abs(vy) < .98:
            return None
        slope = vx / vy
        offset = cx - cy * slope
        if abs(offset + 48*slope - 48) > 30 or np.mean(strong & (abs(x - slope*y - offset) < 3)) < .75:
            return None
        lines.append((slope, offset))
    (a, c), (b, d) = lines
    tx, ty = np.linalg.solve([[1, -a], [-b, 1]], [c, d])
    if not (0 <= round(ty) < 256 and 0 <= round(tx) < 256) or valid[round(ty), round(tx)] != 255:
        return None
    points = np.float32([[[tx, ty], [210*a + c, 210], [210, 210*b + d]]])
    tip, x, y = cv2.perspectiveTransform(points, np.linalg.inv(warp))[0]
    rays = np.array([x - tip, y - tip])
    lengths = np.linalg.norm(rays, axis=1)
    if min(lengths) < 40:
        return None
    cosine = (rays[0] @ rays[1]) / lengths.prod()
    if not abs(cosine) <= .20:
        return None
    return {"tip_normalized": (tip / image.shape[1::-1]).round(4).tolist(),
            "image_angle_deg": round(float(np.degrees(np.arccos(cosine))), 1), "location_verified": True}


def inspect_corner_crop(image, transform=None, slot=None, canvas_shape=None):
    """Find two visible edge segments without assuming the upload label is correct.

    An image-space angle is useful even when an arc cannot be fitted to a
    sharp tip. It does not establish corner identity, damage or physical size.
    """
    h, w = image.shape[:2]
    if min(h, w) < 120:
        return None
    if transform is not None:
        detail = _matched_edges(image, transform, slot, canvas_shape)
        if detail:
            return detail
    scale = min(1., 850 / max(h, w))
    sample = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sh, sw = sample.shape[:2]
    lines = cv2.createLineSegmentDetector(cv2.LSD_REFINE_NONE).detect(
        cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY))[0]
    if lines is None:
        return None
    segments = lines.reshape(-1, 2, 2)
    lengths = np.linalg.norm(segments[:, 1] - segments[:, 0], axis=1)
    longest = np.argsort(-lengths)[:12]
    for pos, i in enumerate(longest):
        for j in longest[pos+1:]:
            if lengths[j] < .34 * min(sw, sh):
                break
            a, b = segments[i]
            c, d = segments[j]
            u, v = (b-a)/lengths[i], (d-c)/lengths[j]
            if abs(u @ v) > .20:
                continue
            tip = a + np.linalg.solve(np.column_stack((u, -v)), c-a)[0] * u
            xy = tip / [sw, sh]
            if not np.all((np.abs(xy-.5) > .18) & (np.abs(xy-.5) < .48)):
                continue
            # A cross inside a photo is not a corner. Both long line
            # segments must end near the intersection and extend inward.
            if max(min(np.linalg.norm(z-tip) for z in edge) for edge in ((a,b), (c,d))) > .09 * min(sw, sh):
                continue
            inward = np.array([sw/2, sh/2]) - tip
            if (a+b-2*tip) @ inward <= 0 or (c+d-2*tip) @ inward <= 0:
                continue
            if transform is not None:
                ch, cw = canvas_shape[:2]
                target = np.float32([0 if slot[-1] == "l" else cw, 0 if slot[-2] == "t" else ch])
                mapped = cv2.perspectiveTransform(np.float32([[xy * [w, h]]]), transform)[0, 0]
                if np.linalg.norm(mapped - target) > .025 * min(cw, ch):
                    continue
            # Retain only the inward-facing wedge. A local measurement is
            # never a substitute for matching this image to the primary.
            yy, xx = np.ogrid[:sh, :sw]
            region = np.ones((sh, sw), bool)
            for axis in (u, v):
                normal = np.array([-axis[1], axis[0]])
                signed = normal[0] * (xx-tip[0]) + normal[1] * (yy-tip[1])
                region &= signed * np.sign(normal @ inward) > 0
            first_ray = u * np.sign((a + b - 2*tip) @ u)
            second_ray = v * np.sign((c + d - 2*tip) @ v)
            angle = np.degrees(np.arccos(np.clip(first_ray @ second_ray, -1., 1.)))
            result = {"tip_normalized": xy.round(4).tolist(), "image_angle_deg": round(float(angle), 1),
                      "location_verified": transform is not None}
            if transform is None:
                local = inspect_local(sample, region.astype(np.uint8))
                if local:
                    local["note"] = ("Visible detail inside two apparent edges. Card identity and location are "
                                     "unverified. These image signals do not affect the grade.")
                    result["inspection"] = local
            return result
    return None


def native_perimeter_signals(image, transform, slot, canvas_shape, *, full_view=False):
    """Sample original pixels along a registered perimeter, not a warped mask silhouette.
    Optical transitions are descriptive only; they do not establish missing stock.
    """
    if not slot or not slot.startswith(("corner_", "edge_")):
        return []
    h,w = canvas_shape[:2]
    H = np.asarray(transform, dtype=float)
    if H.shape != (3,3) or not np.isfinite(H).all() or np.linalg.matrix_rank(H)!=3:
        return []
    inv = np.linalg.inv(H)
    edges = {"top":(np.array([0.,0.]),np.array([1.,0.]),np.array([0.,1.]),w),
             "bottom":(np.array([0.,h-1.]),np.array([1.,0.]),np.array([0.,-1.]),w),
             "left":(np.array([0.,0.]),np.array([0.,1.]),np.array([1.,0.]),h),
             "right":(np.array([w-1.,0.]),np.array([0.,1.]),np.array([-1.,0.]),h)}
    names = [slot[5:]] if slot.startswith("edge_") else [
        "top" if slot[-2]=="t" else "bottom", "left" if slot[-1]=="l" else "right"]
    results = []
    for name in names:
        if name not in edges:
            continue
        origin,tangent,normal,length = edges[name]
        positions = np.linspace(.05*length,.95*length,180)
        if slot.startswith("corner_"):
            end = slot[-1]=="r" if name in ("top","bottom") else slot[-2]=="b"
            positions = positions[positions > .85*length] if end else positions[positions < .15*length]
        if full_view:
            # Map unit basis vectors back to source space. Never count
            # interpolation as additional sensor samples. Bound each strip
            # independently of full image size.
            anchors = origin + np.linspace(0,length-1,9)[:,None]*tangent
            grid = anchors[:,None,:] + np.array([[0.,0.],tangent,normal])
            projected = cv2.perspectiveTransform(grid,inv)
            density = np.linalg.norm(projected[:,1:]-projected[:,:1],axis=2)
            if not np.isfinite(density).all() or density.min() <= 0:
                continue
            spacing = 1 / density[:,0].min()
            count = min(4096, int((length-1)/spacing))
            if count < 12:
                continue
            positions = np.linspace(0,length-1,count)
            offsets = np.arange(-12,13,dtype=float)/density[:,1].min()
        else:
            offsets = np.arange(-12,13,dtype=float)*w/1000
        points = origin + positions[:,None,None]*tangent + offsets[None,:,None]*normal
        native = cv2.perspectiveTransform(points.reshape(1,-1,2),inv).reshape(points.shape)
        if not np.isfinite(native).all():
            continue
        valid = ((native[:,:,0]>=0)&(native[:,:,0]<=image.shape[1]-1)&
                 (native[:,:,1]>=0)&(native[:,:,1]<=image.shape[0]-1)).all(axis=1)
        xy = np.rint(native[valid]).astype(int)
        if valid.sum()<12 or np.ptp(positions[valid])<.04*w:
            continue
        pixels=image[xy[:,:,1],xy[:,:,0]].astype(float)
        # Reject clipped and low-contrast transitions. The predicted edge is
        # only a search prior, not an observed physical boundary.
        strength=np.linalg.norm(pixels[:,2:]-pixels[:,:-2],axis=2)
        peak=strength.argmax(axis=1)+1
        good=(strength.max(axis=1)>=25)&(peak>=4)&(peak<=20)
        if good.sum()<12 or good.mean()<.75:
            continue
        # Adjacent equal gradient maxima straddle the physical transition.
        weights=strength[good]
        peaks=peak[good]-1
        ids = peaks[:,None] + np.arange(-1,2)
        values = np.take_along_axis(weights,ids,axis=1)
        observed = (offsets[ids+1]*values).sum(axis=1)/values.sum(axis=1)
        t=positions[valid][good]
        if np.ptp(t)<.04*w:
            continue
        fit=np.polyval(np.polyfit(t,observed,1),t)
        if full_view:
            # Saturation or competing transitions may be foil or printed
            # artwork. Keep the remaining samples descriptive only.
            saturated = (pixels.max(axis=2) >= 253).any(axis=1)
            competing = np.where(abs(np.arange(23)-peak[:,None]+1)>3,strength,0).max(axis=1)
            keep = (~saturated & (competing < .7*strength.max(axis=1)))[good]
            if keep.sum() < 12:
                continue
            t,observed = t[keep],observed[keep]
            xy_observed = xy[good,peak[good]][keep]
            bins = []
            for i in range(10):
                use = np.minimum(9,(10*t/(length-1)).astype(int)) == i
                if use.sum() < 12 or np.ptp(t[use]) < .04*length:
                    bins.append(None)
                    continue
                line = np.polyval(np.polyfit(t[use],observed[use],1),t[use])
                bins.append(dict(samples=int(use.sum()),
                    transition_rms_card_px=round(float(np.sqrt(np.mean((observed[use]-line)**2))),4),
                    source_endpoints_px=xy_observed[use][[0,-1]].tolist()))
            if any(bins):
                results.append(dict(edge=name, deciles=bins,
                    minimum_source_px_per_canvas_px=float(density.min()),
                    classification="unvalidated_optical_transition",grade_effect=None))
            continue
        results.append(dict(edge=name, samples=int(good.sum()),
            sampled_fraction=float(good.sum()/len(positions)),
            transition_residual_rms_card_px=float(np.sqrt(np.mean((observed-fit)**2))),
            transition_positions_native_px=xy[good,peak[good]].tolist(),
            classification="unvalidated_optical_transition",grade_effect=None))
    return results


def validate_perimeter_registration(reference, image, transform, slot, validation):
    """Combine local artwork matches with observed outline transitions in both images.

    Outline evidence constrains the normal direction only; artwork must constrain
    along-edge placement. Never use the projected mask as an observed boundary.
    """
    if not validation.get("verified"):
        return dict(verified=False,reason="artwork_registration_unverified")
    h,w=reference.shape[:2]
    H=np.asarray(transform,float)
    if H.shape!=(3,3) or not np.isfinite(H).all() or np.linalg.matrix_rank(H)!=3:
        return dict(verified=False,reason="invalid_transform")
    edges={"top":([0,0],[1,0],[0,1],w),"bottom":([0,h-1],[1,0],[0,-1],w),
           "left":([0,0],[0,1],[1,0],h),"right":([w-1,0],[0,1],[-1,0],h)}
    corner=slot.startswith("corner_")
    names=([("top" if slot[-2]=="t" else "bottom"),
            ("left" if slot[-1]=="l" else "right")] if corner else [slot[5:]])
    if any(name not in edges for name in names):
        return dict(verified=False,reason="unknown_slot")
    errors=[]
    diagnostics=[]
    for name in names:
        origin,tangent,normal,length=edges[name]
        origin,tangent,normal=map(lambda v:np.asarray(v,float),(origin,tangent,normal))
        if corner:
            end=slot[-1]=="r" if name in ("top","bottom") else slot[-2]=="b"
            fractions=np.linspace(.72,.97,96) if end else np.linspace(.03,.28,96)
        else:
            fractions=np.linspace(.25,.75,128)
        centers=origin+fractions[:,None]*(length-1)*tangent
        # Reference is already rectified: its independently detected outline
        # supplies the canonical boundary, not a synthetic exterior margin.
        # Observe actual transitions in the native macro around that boundary.
        offsets=np.arange(-8.,9.)
        points=centers[:,None,:]+offsets[None,:,None]*normal
        native=cv2.perspectiveTransform(points.reshape(1,-1,2),np.linalg.inv(H))[0].reshape(points.shape)
        if not np.isfinite(native).all():
            return dict(verified=False,reason="invalid_projection")
        xy=np.rint(native).astype(int)
        valid=((xy[:,:,0]>=0)&(xy[:,:,0]<image.shape[1])&
               (xy[:,:,1]>=0)&(xy[:,:,1]<image.shape[0])).all(axis=1)
        if valid.sum()<12:
            return dict(verified=False,reason="outline_not_visible")
        # Bilinear sampling avoids quantization bias at high or low macro zoom.
        native_valid=native[valid].astype(np.float32)
        pixels=cv2.remap(image.astype(np.float32),native_valid[:,:,0],native_valid[:,:,1],cv2.INTER_LINEAR)
        strength=np.linalg.norm(pixels[:,2:]-pixels[:,:-2],axis=2)
        peak=strength.argmax(axis=1)+1
        good=(strength.max(axis=1)>=25)&(peak>=3)&(peak<=13)
        aperture=2
        if good.sum()<12 or good.mean()<.75:
            # A blurred step spreads contrast across several native samples.
            # Compare symmetric three-sample means separated by a two-sample
            # gap; retain the original absolute contrast and support gates.
            # The center of each comparison is still the measured boundary.
            left=(pixels[:,:-6]+pixels[:,1:-5]+pixels[:,2:-4])/3.
            right=(pixels[:,4:-2]+pixels[:,5:-1]+pixels[:,6:])/3.
            wide=np.linalg.norm(right-left,axis=2)
            wide_peak=wide.argmax(axis=1)+3
            wide_good=(wide.max(axis=1)>=25)&(wide_peak>=3)&(wide_peak<=13)
            # Require consistent signed color transition and exterior stability
            # to avoid promoting isolated texture peaks.
            delta=right[np.arange(len(right)),wide_peak-3]-left[np.arange(len(left)),wide_peak-3]
            direction=np.median(delta[wide_good],axis=0) if wide_good.any() else np.zeros(3)
            norm=np.linalg.norm(direction)
            if norm>0:
                wide_good &= (delta@direction >= .7*norm*np.linalg.norm(delta,axis=1))
            else:
                wide_good[:]=False
            exterior=pixels[:,:3]
            wide_good &= np.linalg.norm(exterior-exterior.mean(axis=1,keepdims=True),axis=2).max(axis=1)<=12.
            if wide_good.sum()<12 or wide_good.mean()<.75:
                return dict(verified=False,reason="weak_outline_transition",edge=name,
                            narrow_support=float(good.mean()),wide_support=float(wide_good.mean()),
                            narrow_peak_strength=strength.max(axis=1).tolist(),
                            wide_peak_strength=wide.max(axis=1).tolist())
            strength,peak,good=wide,wide_peak,wide_good
            aperture=6
        observed=[]
        for profile,k in zip(strength[good],peak[good]-aperture//2):
            ids=np.arange(max(0,k-1),min(len(profile),k+2))
            observed.append(float(np.average(offsets[ids+aperture//2],weights=profile[ids])))
        observed=np.asarray(observed)
        outline_error=float(np.percentile(np.abs(observed),95))
        midpoint=centers[valid][good].mean(axis=0)
        nearby=[p for p in validation.get("landmarks",[]) if
                np.linalg.norm(np.asarray(p["point"])-midpoint)<=.18*w]
        if len(nearby)<4:
            return dict(verified=False,reason="insufficient_local_artwork")
        pts=np.asarray([p["point"] for p in nearby],float)
        if np.ptp(pts@tangent)<.04*w or np.ptp(pts@normal)<.02*w:
            return dict(verified=False,reason="poor_local_artwork_spread")
        artwork_error=max(float(p["error_px"]) for p in nearby)
        error=max(outline_error,artwork_error)
        errors.append(error)
        diagnostics.append(dict(edge=name,outline_error_px=outline_error,
                                artwork_error_px=artwork_error,samples=int(good.sum()), aperture=aperture))
    return dict(verified=bool(max(errors)<=2.),local_error_px=max(errors),
                edges=diagnostics,method="outline_and_local_artwork",grade_effect=None)


def full_perimeter_observations(image, transform, canvas_shape, quality, glare, sha256):
    """Source-pixel strips from a detected full card, before cross-photo fusion.

    Deciles run left to right or top to bottom in this view. Adjacent terminal
    deciles cover a corner's flanks, not its apex or radius. Estimated sampling
    density uses nominal card dimensions and does not calibrate physical scale.
    """
    from .detect import CARD_W_MM
    from .quality import MIN_PX_FINE

    if (not quality["card_width_px"] >= MIN_PX_FINE or not quality["sharpness_var"] >= 20
            or not quality["perspective_skew"] <= .08 or glare["border_overexposed"]):
        return None
    edges = {}
    for name in ("top", "bottom", "left", "right"):
        signals = native_perimeter_signals(image,transform,"edge_"+name,canvas_shape,full_view=True)
        if signals:
            edge = signals[0]
            edge["estimated_min_source_px_per_mm"] = round(
                edge["minimum_source_px_per_canvas_px"]*(canvas_shape[1]-1)/CARD_W_MM, 2)
            edges[name] = edge
    if not edges:
        return None
    corners = {}
    for corner, horizontal, vertical in (("tl","top","left"),("tr","top","right"),
                                          ("bl","bottom","left"),("br","bottom","right")):
        flanks = [(horizontal, 9 if corner[1]=="r" else 0), (vertical, 9 if corner[0]=="b" else 0)]
        if all(edge in edges and edges[edge]["deciles"][index] for edge,index in flanks):
            corners[corner] = flanks
    return dict(edges=edges, corner_flanks=corners, sha256=sha256,
                scale_basis="nominal card width", grade_effect=None)
