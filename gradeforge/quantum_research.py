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
