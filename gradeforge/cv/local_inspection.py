"""Independent image-local candidate localization, without pretending printed
artwork or reflections are damage. All coordinates refer to the inspected image.
Only verified card regions are searched. Results do not change grade ceilings.
"""
from __future__ import annotations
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
    if valid.sum()<400:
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
            if area<5 or area>valid.sum()*.15:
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
    candidates.sort(key=lambda x:x["response"],reverse=True)
    return {"measurements":{"local_bright_candidate_count":counts["bright"],
                            "local_dark_candidate_count":counts["dark"],
                            "local_linear_candidate_count":counts["linear"],
                            "local_candidate_coverage":float(binary[valid].mean())},
            "candidates":candidates[:40],"candidate_count":len(candidates),
            "heatmap":cells,"coordinate_space":"inspected_image_normalized",
            "note":"Independent optical candidate signals, not confirmed damage. Artwork, dust, lighting and compression can produce similar responses."}
