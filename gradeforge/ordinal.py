"""Offline locked-label evaluation. Experimental empirical ordinal baseline only."""
import math
import hashlib
import json
from collections import Counter
import numpy as np
from .evaluation import _prop

GRADES=tuple([i/2 for i in range(2,19)]+[10.])
VERSION="ordinal-frequency-v2"


def agreement(actual, predicted):
    if len(actual)!=len(predicted) or not actual:
        raise ValueError("Expected complete pairs")
    n=len(actual)
    a,p=np.asarray(actual,float),np.asarray(predicted,float)
    ten=p==10
    aa=a==10
    diff=(a-p)**2
    expected=np.var(a)+np.var(p)+(np.mean(a)-np.mean(p))**2
    return dict(pairs=n,rmse=float(np.sqrt(diff.mean())),
        quadratic_kappa=float(1-diff.mean()/expected) if expected else None,
        ten_precision=_prop((ten&aa).sum(),ten.sum()),
        ten_recall=_prop((ten&aa).sum(),aa.sum()),
        false_among_predicted_tens=_prop((ten&~aa).sum(),ten.sum()),
        ten_false_positive_rate=_prop((ten&~aa).sum(),(~aa).sum()),
        confusion=[dict(actual=x,predicted=y,count=c) for (x,y),c in sorted(Counter(zip(actual,predicted)).items())])


def calibration(actual, probabilities):
    p=np.asarray(probabilities,float)
    if (not actual or p.shape!=(len(actual),len(GRADES)) or not np.isfinite(p).all()
            or np.any(p<0) or np.any(p>1) or not np.allclose(p.sum(axis=1),1,atol=1e-8,rtol=0)):
        raise ValueError("Invalid distributions")
    idx=np.array([GRADES.index(g) for g in actual])
    truth=np.eye(len(GRADES))[idx]
    hit=idx==p.argmax(axis=1)
    strength=p.max(axis=1)
    bins=[]
    ece=0.
    for b in range(10):
        take=np.minimum(9,(strength*10).astype(int))==b
        if take.any():
            confidence=float(strength[take].mean())
            acc=float(hit[take].mean())
            bins.append(dict(lower=b/10,n=int(take.sum()),confidence=confidence,exact=acc))
            ece+=take.mean()*abs(confidence-acc)
    cdf=p.cumsum(axis=1)
    lo=(cdf>=.05).argmax(axis=1)
    hi=(cdf>=.95).argmax(axis=1)
    return dict(n=len(idx),brier=float(np.mean(np.sum((truth-p)**2,axis=1))),
                nll_clipped_1e_15=float(-np.log(np.maximum(p[np.arange(len(idx)),idx],1e-15)).mean()),
                top_label_ece=float(ece),reliability=bins,
                central_90_coverage=_prop(((idx>=lo)&(idx<=hi)).sum(),len(idx)),
                mean_interval_width=float(np.mean(np.array(GRADES)[hi]-np.array(GRADES)[lo])))


def _interval_audit(cal, test):
    """Split conformal interval for frozen predictions, independent of fitted smoothing."""
    errors = sorted(abs(GRADES[i] - actual) for i, actual in cal)
    rank = math.ceil((len(errors)+1)*.9)
    radius = errors[rank-1]
    covered, widths = 0, []
    for i, actual in test:
        allowed = [g for g in GRADES if abs(g-GRADES[i]) <= radius]
        covered += actual in allowed
        widths.append(allowed[-1]-allowed[0])
    return dict(calibration_size=len(cal), target=.9, radius=radius,
                coverage=_prop(covered, len(test)), mean_width=float(np.mean(widths)))


def _shift(train, test, field):
    """Total variation of categorical input distributions, without exposing labels."""
    left, right = (Counter(row.get(field) for row in split) for split in (train, test))
    if set(left) == set(right) == {None}:
        return None
    variation = sum(abs(left[k]/len(train)-right[k]/len(test)) for k in left.keys() | right.keys())/2
    return dict(total_variation=variation, unseen_in_training=sum(right[k] for k in right.keys()-left.keys()),
                train=len(train), test=len(test))


def evaluate(rows):
    """Train empirical P(grade | frozen prediction), select smoothing on calibration only."""
    from .outcome_audit import audit
    rows=list(rows)
    audit(rows)  # Reject duplicate physical cards, reused photographs and invalid labels.
    parts={k:[] for k in ("train","calibration","test")}
    for r in rows:
        if (r["grader"]!="PSA" or r.get("consent") is not True or r.get("card_match_verified") is not True
                or type(r["actual"]) not in (int,float)
                or (r["predicted"] is not None and type(r["predicted"]) not in (int,float))
                or r.get("synthetic") or r.get("professionally_verified") is not True
                or r.get("frozen_before_submission") is not True or r["actual"] not in GRADES
                or r["predicted"] not in (*GRADES,None)):
            raise ValueError("Requires authorized frozen PSA pairs")
        parts[r["partition"]].append(r)
    # A release change can alter the meaning of a frozen prediction.
    for field in ("model_version", "engine_version", "standards_version"):
        if len({row.get(field) for row in rows}) > 1:
            raise ValueError("Separate model and standards cohorts before calibration")
    counts=np.zeros((len(GRADES),len(GRADES)))
    for r in parts["train"]:
        if r["predicted"] is not None:
            counts[GRADES.index(r["predicted"]),GRADES.index(r["actual"])]+=1
    def sample(name):
        return [(GRADES.index(r["predicted"]),r["actual"]) for r in parts[name]
                if r["predicted"] is not None and counts[GRADES.index(r["predicted"])].sum()>=20]
    cal,test=sample("calibration"),sample("test")
    sizes={k:len(v) for k,v in parts.items()}
    if min(len(cal),len(test))<20:
        return dict(status="insufficient_evidence",sizes=sizes)
    prior=(counts.sum(0)+1)/(counts.sum()+len(GRADES))
    def fit(alpha):
        return (counts+alpha*prior)/(counts.sum(1,keepdims=True)+alpha)
    def loss(alpha):
        model=fit(alpha)
        return -sum(math.log(model[i,GRADES.index(y)]) for i,y in cal)
    alpha=min((1,5,20,100),key=loss)
    model=fit(alpha)
    y=[g for _,g in test]
    p=np.array([model[i] for i,_ in test])
    baseline=calibration(y,[prior]*len(y))
    # Only pooled summaries leave this evaluation. No card, certificate or image IDs.
    digest = hashlib.sha256()
    for row in sorted(rows, key=lambda r:r["physical_card"]):
        digest.update(json.dumps(row,sort_keys=True,allow_nan=False,separators=(",",":")).encode())
    drift = {field: value for field in ("manufacturer","material","finish","era","quality","predicted")
             if (value := _shift(parts["train"], parts["test"], field)) is not None}
    return dict(status="offline_experimental",version=VERSION,sizes=sizes,alpha=alpha,
        snapshot_sha256=digest.hexdigest(),input_shift=drift,
        frozen_intervals=_interval_audit(cal,test),
        frozen_agreement=agreement(y,[GRADES[i] for i,_ in test]),
        held_out_abstentions=sum(r["predicted"] is None for r in parts["test"]),
        unsupported_bins=sum(r["predicted"] is not None for r in parts["test"])-len(y),
        coverage=len(y)/sizes["test"],baseline=baseline,calibration=calibration(y,p),
        agreement=agreement(y,[GRADES[i] for i in p.argmax(axis=1)]),promoted=False)

if __name__ == "__main__":
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    print(json.dumps(evaluate(json.loads(parser.parse_args().file.read_text())), indent=2, allow_nan=False))
