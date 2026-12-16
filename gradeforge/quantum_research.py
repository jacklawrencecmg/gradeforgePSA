"""Exact small statevector simulation for research, not a hardware or grade claim."""
from __future__ import annotations
import numpy as np

def feature_state(values):
    x=np.asarray(values,dtype=float)
    if x.shape!=(4,) or not np.isfinite(x).all() or np.any(np.abs(x)>1):
        raise ValueError("Four finite normalized inputs in [-1,1] required")
    state=np.zeros(16,complex)
    state[0]=1
    h=np.array([[1,1],[1,-1]],complex)/np.sqrt(2)
    def gate(matrix,q):
        nonlocal state
        factors=[matrix if i==q else np.eye(2) for i in range(4)]
        op=factors[0]
        for f in factors[1:]: op=np.kron(op,f)
        state=op@state
    for q in range(4):
        gate(h,q)
        gate(np.diag(np.exp(1j*np.array([-1,1])*np.pi*x[q]/2)),q)
    for q in range(3):
        for basis in range(16):
            z1=1-2*((basis>>(3-q))&1)
            z2=1-2*((basis>>(2-q))&1)
            state[basis]*=np.exp(-.5j*np.pi*x[q]*x[q+1]*z1*z2)
    return state

def quantum_kernel(a,b):
    return float(np.clip(abs(np.vdot(feature_state(a),feature_state(b)))**2,0,1))

def benchmark(train_x, train_y, test_x, test_y):
    """Fixed-parameter, held-out comparison. Scores are uncalibrated; no deployment decision."""
    tx, vx = np.asarray(train_x,float),np.asarray(test_x,float)
    ty, vy = np.asarray(train_y,float),np.asarray(test_y,float)
    for x,y,min_n in ((tx,ty,20),(vx,vy,10)):
        if x.ndim!=2 or x.shape[1]!=4 or y.shape!=(len(x),) or len(x)<min_n:
            raise ValueError("Need at least 20 train and 10 held-out labeled four-feature cards")
        if not np.isfinite(x).all() or np.any(np.abs(x)>1) or not np.isin(y,[0,1]).all() or min(y.sum(),len(y)-y.sum())<5:
            raise ValueError("Use normalized finite features and at least five outcomes per class in each partition")
    if len(tx)>500 or len(vx)>500:
        raise ValueError("Research benchmark bounded to 500 cards per partition")
    tr=np.stack([feature_state(x) for x in tx])
    te=np.stack([feature_state(x) for x in vx])
    q_train=np.abs(tr.conj()@tr.T)**2
    q_test=np.abs(te.conj()@tr.T)**2
    def rbf(a,b):
        return np.exp(-np.sum((a[:,None,:]-b[None,:,:])**2,axis=2))
    def score(k_train,k_test):
        weights=np.linalg.solve(k_train+.1*np.eye(len(ty)),ty-.5)
        p=np.clip(.5+k_test@weights,0,1)
        return {"brier_like_loss":float(np.mean((p-vy)**2)),
                "accuracy_at_fixed_half":float(np.mean((p>=.5)==vy))}
    return {"train_count":len(tx),"test_count":len(vx),
            "quantum_fidelity_kernel":score(q_train,q_test),
            "classical_rbf_kernel":score(rbf(tx,tx),rbf(vx,tx)),
            "scope":"Classical statevector simulation, fixed parameters, experimental uncalibrated scores; no claim of quantum advantage or production approval."}


def main():
    import argparse,csv,json
    p=argparse.ArgumentParser(description="Compare quantum fidelity and classical kernels on a frozen physical-card split.")
    p.add_argument("csv")
    args=p.parse_args()
    with open(args.csv,newline="",encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
    ids=[r["card_uid"].strip() for r in rows]
    if any(not uid for uid in ids) or len(set(ids))!=len(ids) or any(r["partition"] not in ("train","test") or r["verified_pre_submission"]!="true" for r in rows):
        raise ValueError("Require unique physical-card IDs, train/test partitions and verified pre-submission labels")
    def partition(name):
        subset=[r for r in rows if r["partition"]==name]
        grades=[int(r["psa_grade"]) for r in subset]
        if any(g<1 or g>10 for g in grades):
            raise ValueError("Invalid PSA grade")
        return [[float(r[f"x{i}"]) for i in range(4)] for r in subset],[int(g==10) for g in grades]
    x,y=partition("train")
    xv,yv=partition("test")
    print(json.dumps(benchmark(x,y,xv,yv),indent=2,allow_nan=False))

if __name__=="__main__":
    main()
