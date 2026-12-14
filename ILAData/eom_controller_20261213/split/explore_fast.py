"""Optimistic second-actuator co-design. A commissioning study pending a measured ±15 V response above 235 kHz."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import csr_matrix
from isolation import read_sweep, HERE
prior = HERE.parents[1]/'eom_notch_20261213'
sys.path[:0]=[str(prior),str(prior/'alternate')]
from verify_extra_sections import design, build_sections, EXTRA
from validate import measured_plants, response
from fli9_near_threshold import optical_plant

poles_khz=[25,105,500,1450,2800]
cc=[(85,70),(160,48),(208,45),(234,50),(260,70),(285,52),(320,85),(360,120),(395,140),(485,180),(620,245),(865,370),(1200,550)]
FS=31.25e6
poles=[np.exp(-2*np.pi*f*1e3/FS) for f in poles_khz]+[np.exp(np.pi*(-bw+2j*fc)*1e3/FS) for fc,bw in cc]
delay_s=219.65e-9
def basis(f):
    z=np.exp(-2j*np.pi*f/FS)
    cols=[]
    for p in poles:
        h=(1-abs(p))/(1-p*z)
        if np.isreal(p):
            cols.append(h)
        else:
            hc=(1-abs(p))/(1-np.conj(p)*z)
            cols.extend([.5*(h+hc),.5j*(h-hc)])
    return np.column_stack(cols)

def proxy(f):
    # Above and below the measured direct band, test two hypotheses: flat or the same mode structure.
    shared=.0228*optical_plant(f)*np.exp(2j*np.pi*f*135e-9)
    flat=np.full(len(f),25e3,complex)
    fast=read_sweep('custom_15V*204314*.csv')
    fm=np.interp(f,fast.index,-fast)
    u=np.clip(np.minimum((f-195e3)/5e3,(235e3-f)/5e3),0,1)
    return [h*(1-u)+fm*u for h in [shared,flat]]

def main(soft=False):
    prefix = 'mild_' if soft else ''
    prior_modes=build_sections(design()[0],EXTRA)[:3]
    fg,u=measured_plants()['Dec 11 fitted grid']
    f=np.unique(np.r_[np.arange(30,581,.85),np.arange(165,245,.15),np.arange(290,310,.1)])*1000
    inter=.79*np.interp(f,fg,u)*response(f,*prior_modes)
    plant=proxy(f)
    K=.18*np.exp(-2j*np.pi*f*delay_s)/(1j*f)
    P=[(h*K)[:,None]*basis(f) for h in plant]
    n=P[0].shape[1]
    A=[];B=[]
    def ub(m,b):
        A.append(m.real)
        B.append(np.broadcast_to(b,len(m)))
    fe=np.r_[np.geomspace(1,30e3,100),np.arange(30e3,910e3,2500),np.geomspace(910e3,FS/2,120)]
    b=basis(fe)
    # Cap voltage gain and force HP DC zero. Limit actuator contribution below lower crossover.
    for phase in np.arange(12)*np.pi/6:
        rot=np.exp(1j*phase)
        ub(b*rot,np.interp(fe,[0,1e4,3e4,1.6e5,2.3e5,2.6e5,3.3e5,6e5,1e6,2e6,FS/2],[0,.05,.35,2,4,78,95,37,18,4,3]))
    for p in P:
        stop=(f<230e3)
        limit=np.interp(f[stop],[30e3,150e3,190e3,205e3,230e3],[.05,.10,.10,.093,.093])
        for phase in np.arange(10)*np.pi/5:
            ub(p[stop]*np.exp(1j*phase),limit)
        # Require positive distance on the critical side as the fast gain is raised.
        # At points where the slow path alone violates the half-plane,
        # allow only a small further negative real contribution.
        for angle in [-1,0,1]:
            r=np.exp(1j*angle*(np.deg2rad(12)+2*np.pi*f*20e-9))
            allowed = np.interp(f,[30e3,270e3,390e3,450e3,580e3],[.28,.34,.33,.265,.265]) if soft else .38
            ub(-p*r[:,None],np.maximum(.025,allowed+np.minimum(0.,(inter*r).real)))
    # Maximize average in-phase action on 260–380k for both actuator hypotheses.
    modes=np.r_[np.arange(260e3,440e3,5e3)]
    targets=[];ww=[]
    for p in P:
        ids=np.searchsorted(f,modes)
        targets.append(p[ids].real)
        ww.extend(np.interp(modes,[260e3,300e3,330e3,400e3,440e3],[.2,1.3,1.3,.65,.5] if soft else [.5,1,1,.5,.25]))
    d=np.row_stack(targets)
    from scipy.sparse import hstack,vstack,eye
    base=csr_matrix(np.row_stack(A))
    matrix=vstack([hstack([base,csr_matrix((base.shape[0],len(d)))]),hstack([-csr_matrix(d),-eye(len(d))])])
    sol=linprog(np.r_[np.zeros(n),ww],A_ub=matrix,b_ub=np.r_[np.concatenate(B),-1*np.ones(len(d))],bounds=[(-200,200)]*n+[(0,None)]*len(d),method='highs')
    print(sol.success,sol.message)
    if not sol.success:return
    c=sol.x[:n]
    np.savetxt(HERE/(prefix+'hypothetical_fast_weights.csv'),c)
    f=fg
    inter=.79*u*response(f,*prior_modes)
    h=basis(f)@c
    print('peak gain',max(abs(h)))
    for name,hfm in zip(['shared','flat'],proxy(f)):
        lf=hfm*.18*np.exp(-2j*np.pi*f*delay_s)/(1j*f)*h
        l=lf+inter
        for lo,hi in [(30,180),(205,230),(250,290),(290,310),(310,380),(380,580)]:
            b=(f>=lo*1000)&(f<hi*1000)
            print(name,lo,hi,'|Lf| max',round(np.max(abs(lf[b])),2),'|L| median',round(np.median(abs(l[b])),2),'reject percentiles',np.round(np.percentile(20*np.log10(abs(1+l[b])),[0,10,50,90]),2))
        rows=[]
        for fr in [213,226,245,250,260,270,280,290,295,298,300,305,310,320,340,350,375,400,425,450,500]:
            j=np.argmin(abs(f-fr*1000)); rows.append([fr,abs(h[j]),np.angle(h[j],deg=True),abs(lf[j]),abs(l[j]),np.angle(l[j],deg=True),20*np.log10(abs(1+l[j]))])
        table=pd.DataFrame(rows,columns=['kHz','gain_V_V','electronic_phase_deg','fast_return','composite_return','composite_phase_deg','rejection_dB'])
        table.to_csv(HERE/f'{prefix}projection_{name}.csv',index=False)

if __name__=='__main__':
    main()
    main(soft=True)
