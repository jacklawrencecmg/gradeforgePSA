"""Scientific diagnostics from held-out predictions, never invented evidence."""
import numpy as np

def scientific_metrics(p,y,baseline,rows):
    if p.shape!=(len(rows),10) or not np.isfinite(p).all() or np.any(p<0) or not np.allclose(p.sum(1),1):
        raise ValueError("Invalid ordinal distribution")
    q=np.cumsum(p,axis=1)[:,:-1]
    truth=y[:,None]<=np.arange(1,10)
    improvement=((np.cumsum(baseline)[:-1]-truth)**2-(q-truth)**2).mean(1)
    error=np.abs(p.argmax(1)+1-y)
    def lower(values,subset):
        groups={}
        for i in subset: groups.setdefault(rows[i]["group_key"],[]).append(i)
        if len(groups)<20:return None
        sums=np.array([values[ix].sum() for ix in groups.values()])
        sizes=np.array([len(ix) for ix in groups.values()])
        rng=np.random.default_rng(2026)
        draws=rng.integers(0,len(groups),size=(2000,len(groups)))
        return float(np.quantile(sums[draws].sum(1)/sizes[draws].sum(1),.025))
    def ece(ix):
        scores=[]
        for k in range(9):
            v=q[ix,k]; z=truth[ix,k]
            bins=np.minimum((v*10).astype(int),9)
            scores.append(sum(float(np.abs(v[bins==b].mean()-z[bins==b].mean()))*float((bins==b).mean())
                              for b in range(10) if (bins==b).any()))
        return max(scores)
    all_ix=np.arange(len(rows))
    missing=conflicts=label_conflicts=0
    for i,r in enumerate(rows):
        cap=(r.get("snapshot") or {}).get("grade_ceiling",{}).get("conservative")
        if type(cap) is not int or not 1<=cap<=10:
            missing+=1
            continue
        conflicts+=int(np.any(p[i,cap:]>0))
        label_conflicts+=int(y[i]>cap)
    pairs={}
    for i,r in enumerate(rows):
        pairs.setdefault((r.get("card_type"),r.get("finish")),[]).append(i)
    return dict(rps_improvement_lower95=lower(improvement,all_ix),
        exact_lower95=lower(error==0,all_ix),within_one_lower95=lower(error<=1,all_ix),
        max_threshold_ece=ece(all_ix),ceiling_missing=missing,ceiling_conflicts=conflicts,
        ceiling_label_conflicts=label_conflicts,joint_subgroups=[
            dict(card_type=k[0],finish=k[1],n=len(ix),within_one_lower95=lower(error<=1,ix),
                 max_threshold_ece=ece(np.array(ix))) for k,ix in pairs.items()])
