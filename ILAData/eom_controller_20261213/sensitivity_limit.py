"""What does the fitted right-half-plane zero alone forbid?

For a stable sensitivity S(z)=1, the Poisson average of ln|S| is at
least zero. Work in Hz rather than rad/s. Positive and negative frequencies
have the same sensitivity magnitude. Assume a GLOBAL maximum |S| of 2.
The RMS lower bound allows an impossible independent knob at every PSD bin
and maximum peaking outside the cost interval. It is intentionally optimistic.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import brentq
HERE=Path(__file__).resolve().parent
source=HERE.parent/'eom_inverse_20261211'/'noise_optimized'
x,y=pd.read_csv(source/'mechanical_zeros.csv').query('real_s_over_2pi_kHz > 0').to_numpy()[0]*1e3
def weight(a,b):
    return (np.arctan((b-y)/x)-np.arctan((a-y)/x)+np.arctan((b+y)/x)-np.arctan((a+y)/x))/np.pi

def optimistic_floor(data,field,stop):
    f=data.frequency_hz.to_numpy()
    df=np.median(np.diff(f))
    m=(f>=30e3)&(f<580e3)
    v=data[field].to_numpy()[m]*df
    f=f[m]
    w=weight(f-df/2,f+df/2)
    # The optional return cap implies 0.8 <= |S| <= 4/3 inside the stopband.
    active=(f>=205e3)&(f<=225e3)&stop
    lo=np.where(active,.8,1e-18)
    hi=np.where(active,4/3,2.)
    def S(lam):
        return np.clip(np.sqrt(lam*w/v),lo,hi)
    def mean_log(lam):
        return w@np.log(S(lam))+(1-w.sum())*np.log(2.)
    lam=brentq(mean_log,0,10,xtol=1e-16)
    return np.sqrt(v@(S(lam)**2))

if __name__=='__main__':
    assert abs(weight(0,np.inf)-1)<1e-12
    for a,b in [(30,300),(0,300),(205,225),(0,200),(250,400)]:
        w=weight(a*1e3,b*1e3)
        print(a,b,'weight',w,'uniform rejection limit (dB)',20*np.log10(2)*(1-w)/w)
    data=pd.read_csv(source/'measured_phase_psd.csv')
    for field in ['slow_train','slow_holdout']:
        for limit in [False,True]:
            print(field,'stop',limit,'30–580 kHz optimistic floor (rad)',optimistic_floor(data,field,limit))
