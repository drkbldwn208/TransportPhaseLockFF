"""Compare signed and exclusively minimum-phase zeros using physical conjugate pairs."""
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from fit_modes import OUT, read_records, averages, fit, rms

d=read_records(); near=d[d.f.between(192,251)]; train=averages(near[near['repeat']<4]); test=averages(near[near['repeat']==4])
f=train.index.to_numpy(); h=train.to_numpy()
p,z,_,_=fit(f,h,[207.9,209.75,213,219.4,225.6,238.6])
z=z[(z.real>195)&(z.real<246)]
seeds_p, seeds_z=p.real,z.real
def response(freq,params):
    pars=params[:-2].reshape(-1,4)
    # Full real transfer-function factors evaluated at s=i2πf. Frequencies
    # are in kHz, so 2π cancels in each ratio. Smooth log-amplitude and phase
    # slopes represent the circuit over these 59 kHz.
    s=1j*freq[:,None]
    numerator=(s+pars[:,3]/2)**2+pars[:,2]**2
    denominator=(s+pars[:,1]/2)**2+pars[:,0]**2
    return np.prod(numerator/denominator,axis=1)*np.exp(complex(*params[-2:])*(freq-220)/59)
result=[]
for description,sign in [('signed',np.sign(z.imag)),('all_minimum_phase',np.ones(len(z)))]:
    initial=np.r_[np.column_stack([seeds_p,2*p.imag,seeds_z,2*abs(z.imag)*sign]).ravel(),0.,0.]
    plow=np.column_stack([seeds_p-3,np.full(len(p),.04),seeds_z-5,np.where(sign>0,.01,-40.)])
    phi=np.column_stack([seeds_p+3,np.full(len(p),20.),seeds_z+5,np.where(sign>0,40.,-.01)])
    bounds=(np.r_[plow.ravel(),-.8,-1],np.r_[phi.ravel(),.8,1])
    weight=np.sqrt(np.clip(np.gradient(f)/np.median(np.diff(f)),.25,4))
    def solve(x):
        model=response(f,x)
        gain=np.vdot(model*weight,h*weight)/np.vdot(model*weight,model*weight)
        return gain, (gain*model-h)*weight
    def residual(x):
        g,e=solve(x)
        return np.r_[e.real,e.imag]
    sol=least_squares(residual,initial,bounds=bounds,max_nfev=1500)
    gain,_=solve(sol.x)
    e=test.to_numpy()-gain*response(test.index.to_numpy(),sol.x)
    for row in sol.x[:-2].reshape(-1,4):
        result.append(dict(model=description,pole_kHz=row[0],pole_width_kHz=row[1],zero_kHz=row[2],signed_zero_width_kHz=row[3],train_rms_MHz_per_V=rms(h-gain*response(f,sol.x)),heldout4_rms_MHz_per_V=rms(e)))
    print(description,'held out',rms(e),'roots',sol.x[:-2].reshape(-1,4).round(2))
pd.DataFrame(result).to_csv(OUT/'cluster_zero_sign_test.csv',index=False)
