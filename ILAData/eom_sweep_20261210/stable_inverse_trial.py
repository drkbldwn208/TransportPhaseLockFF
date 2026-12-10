"""Directly fit a stable three-section correction on the existing cluster sweep."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from threadpoolctl import threadpool_limits

out=Path(__file__).resolve().parent
sys.path.insert(0,str(out.parents[1]/'red_pitaya_eom_iir'))
import design
d=pd.read_csv(out/'optical_response.csv')
f=d.frequency_hz.round().to_numpy()/1000
h=(d.fm_real_MHz_per_V+1j*d.fm_imag_MHz_per_V).to_numpy()
keep=np.rint(f*1000).astype(int)%5000==0
for a,b in [(65,95),(155,255),(285,315),(525,565)]:
    keep &= (f<a)|(f>b)
def trend(x,y,scale):
    a,b=least_squares(lambda p:(p[0]+p[1]*x[keep]-y[keep])/scale,
                      [np.median(y[keep]),0],loss='soft_l1').x
    return a+b*x
target=10**(trend(np.log10(f/200),20*np.log10(abs(h)),1)/20)*np.exp(1j*np.deg2rad(trend(f-200,np.angle(h,deg=True),6)))
# Keep the four previously proposed non-cluster sections fixed.
other=[(297875,1174,296370,3000),(173218,1730,167627,7150),
       (81040,5360,79320,4530),(89820,2500,90530,4520)]
old=np.array([[207.828,1.51,208.526,2.4],[209.749,1.629,210.756,3.6],[213.003,2.923,213.003,6.5]])
def ideal(x,pars):
    result=np.ones(len(x),complex)
    for z,wz,p,wp in pars:
        def factor(k,w): return ((w/2+1j*x)**2+k*k)/(k*k+(w/2)**2)
        result*=factor(z,wz)/factor(p,wp)
    return result
plant=h*ideal(f,np.array(other)/1000)*np.exp(-2j*np.pi*1000*f*8e-9)/target
band=(f>=200)&(f<=218)
hold=(np.floor((f-200)/.5+1e-6).astype(int)%2)==1
train=band&~hold
g=np.linspace(185,245,1001)
go=ideal(g,np.array(other)/1000)
def residual(x):
    pars=x.reshape(-1,4)
    r=plant[train]*ideal(f[train],pars)-1
    eq=ideal(g,pars)*go
    return np.r_[r.real,r.imag,4*np.maximum(0,abs(eq)-1.95),.5*(ideal(np.array([180.,240.,260.]),pars)-1).view(float)]
with threadpool_limits(limits=1):
    result=least_squares(residual,old.ravel(),bounds=(np.tile([195,.4,195,.4],3),np.tile([235,35,245,45],3)),max_nfev=250)
for label,sections in [('previous',old),('direct',result.x.reshape(-1,4))]:
    design.SECTIONS=other+[tuple(row*1000) for row in sections]
    eq=design.response(f*1000)
    r=h/target*eq*np.exp(-2j*np.pi*1000*f*8e-9)
    print(label,'positions kHz',sections.round(2), 'peak boost dB',20*np.log10(max(abs(design.response(np.linspace(1,1e6,100001))))))
    for lo,hi in [(200,218),(205,215),(215,218),(220,232)]:
        i=(f>=lo)&(f<=hi)&(hold if hi<=218 else True)
        print(lo,hi,'RMS deg/dB',np.sqrt(np.mean(np.angle(r[i],deg=True)**2)),np.sqrt(np.mean((20*np.log10(abs(r[i])))**2)))
    _,words,_=design.design();a,b,c,e=words.T/2**17
    print('state bound',max((abs(c+1j*e)*8192+.5*np.sqrt(2)/512)/(1-abs(a+1j*b))))
    for x in [213,215,218,220,225,230]:
        j=np.argmin(abs(x-f)); print(x, np.angle(r[j],deg=True),20*np.log10(abs(r[j])))
