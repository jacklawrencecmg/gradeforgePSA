"""Ordinal PSA 1–10 research model. Never authorizes production predictions itself."""
import hashlib
import json
import numpy as np
from . import gem_model as gm
from . import evaluation as ev

MIN_CLASS = 20
MIN_TRAIN = 300
MIN_EVAL = 200

def _check(partitions):
    seen = set()
    groups = set()
    for rows in partitions:
        ids = [r["card_uid"] for r in rows]
        gs = {r["group_key"] for r in rows}
        if len(set(ids)) != len(ids) or seen.intersection(ids) or groups.intersection(gs):
            raise ValueError("Overlapping card identities or groups")
        if any(not r["group_key"] or r.get("synthetic") is not False or
               type(r["psa_grade"]) is not int or not 1 <= r["psa_grade"] <= 10 for r in rows):
            raise ValueError("Real eligible integer-grade registry rows required")
        seen.update(ids)
        groups.update(gs)
        if min(sum(r["psa_grade"] == g for r in rows) for g in range(1,11)) < MIN_CLASS:
            raise ValueError("Insufficient examples of each grade")

def _distribution(model, x):
    q = np.column_stack([ev.apply_calibration(c, gm._predict_raw(x, np.array(model["mu"]),
        np.array(model["sd"]), np.array(w))) for w,c in zip(model["weights"],model["calibration"])])
    if not np.isfinite(q).all() or np.any(q < 0) or np.any(q > 1):
        raise ValueError("Invalid cumulative probabilities")
    # Monotonic projection of P(grade > k), preserving a valid distribution.
    q = np.minimum.accumulate(q, axis=1)
    return -np.diff(np.column_stack([np.ones(len(x)), q, np.zeros(len(x))]), axis=1)

def fit_candidate(train, calibration):
    """Caller must supply frozen eligible registry partitions. Research only."""
    _check((train, calibration))
    if len(train)<MIN_TRAIN or len(calibration)<MIN_EVAL:
        raise ValueError("Insufficient independent partition sizes")
    x,_,imp=gm.build_matrix(train)
    v,_,_=gm.build_matrix(calibration,imp)
    if not all(np.isfinite(a).all() for a in (x,v)):
        raise ValueError("Nonfinite features")
    y=np.array([r["psa_grade"] for r in train])
    z=np.array([r["psa_grade"] for r in calibration])
    mu=x.mean(0); sd=x.std(0)+1e-9
    weights=[]; calibrators=[]
    for k in range(1,10):
        _,_,w=gm._fit_std(x,(y>k).astype(float),3.0)
        weights.append(w.tolist())
        calibrators.append(ev.fit_platt(gm._predict_raw(v,mu,sd,w),(z>k).astype(float)))
    model=dict(feature_version=gm.FEATURE_VERSION, impute=imp,mu=mu.tolist(),sd=sd.tolist(),
               weights=weights,calibration=calibrators,validated=False,production_authorized=False)
    return model

def evaluate_candidate(model, train, calibration, test):
    _check((train, calibration, test))
    if len(test)<MIN_EVAL:
        raise ValueError("Insufficient held-out data")
    model = dict(model)
    t,_,_=gm.build_matrix(test,model["impute"])
    p=_distribution(model,t)
    y=np.array([r["psa_grade"] for r in train])
    actual=np.array([r["psa_grade"] for r in test])
    truth=np.eye(10)[actual-1]
    baseline=np.bincount(y,minlength=11)[1:]/len(y)
    rps=lambda a: float(np.mean(np.sum((np.cumsum(a,axis=1)[:,:-1]-np.cumsum(truth,axis=1)[:,:-1])**2,axis=1)/9))
    score=rps(p); base=rps(np.broadcast_to(baseline,p.shape))
    model["heldout"]=dict(n=len(test),ranked_probability_score=score,baseline_rps=base,
        mean_absolute_error=float(np.mean(np.abs(p.argmax(1)+1-actual))),
        exact_accuracy=float(np.mean(p.argmax(1)+1==actual)),
        per_grade=[dict(grade=g,n=int((actual==g).sum()),observed=float((actual==g).mean()),
                        predicted=float(p[:,g-1].mean())) for g in range(1,11)])
    pred=p.argmax(1)+1
    model["heldout"]["within_one_accuracy"]=float(np.mean(np.abs(pred-actual)<=1))
    model["heldout"]["cumulative_calibration_error"]=float(np.mean(np.abs(
        np.cumsum(p,axis=1).mean(0)[:-1]-np.cumsum(truth,axis=1).mean(0)[:-1])))
    model["heldout"]["subgroups"]={}
    for key in ("finish","card_type"):
        for value in sorted({str(r.get(key) or "unknown") for r in test}):
            ix=np.array([str(r.get(key) or "unknown")==value for r in test])
            model["heldout"]["subgroups"][key+":"+value]=dict(n=int(ix.sum()),
                within_one_accuracy=float(np.mean(np.abs(pred[ix]-actual[ix])<=1)))
    from .ordinal_statistics import scientific_metrics
    model["heldout"].update(scientific_metrics(p,actual,baseline,test))
    model["data_hash"]=hashlib.sha256(json.dumps([train,calibration,test],sort_keys=True,allow_nan=False).encode()).hexdigest()
    return model

def train_and_evaluate(train, calibration, test):
    return evaluate_candidate(fit_candidate(train, calibration), train, calibration, test)

def research_distribution(model, features, ceiling):
    """Return raw research distribution and separately constrained decision; never renormalize."""
    if type(ceiling) is not int or not 1<=ceiling<=10 or model.get("feature_version")!=gm.FEATURE_VERSION:
        raise ValueError("Invalid ceiling or feature version")
    x,_,_=gm.build_matrix([{"features":features}],model["impute"])
    p=_distribution(model,x)[0]
    return dict(probabilities={str(i+1):float(v) for i,v in enumerate(p)},
                mass_above_ceiling=float(p[ceiling:].sum()),grade=None,
                abstention_reason="ordinal_production_validation_required")
