"""Compute a parallel damped-mode controller for flat P or measured FLI 9 electronics.
Each correction mode is a first-order real pole or a complex conjugate pair.
Use nominal measured fast-open phase noise, smooth sector penalties, and independent
point checks with exact peak-sensitivity constraints. Nominal P is assumed flat
with 25 ns of propagation delay, to be checked on the bench.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize
HERE=Path(__file__).resolve().parent
old=HERE.parents[1]/'eom_notch_20261213'
sys.path.insert(0,str(old))
sys.path.insert(0,str(old/'parallel'))
import fit_modes as modal
import validate
from nyquist_bandwidth import falc_shape, unit_return
from optimize_loop import edge_rows

poles=[np.exp(-2*np.pi*f*1000/modal.FS) for f in [7,36,134,550,1250,4700]]
poles += [np.exp(np.pi*(-bw+2j*fc)*1000/modal.FS) for fc,bw in
          [(31,28),(48,35),(65,33),(76,13),(91,16),(115,45),(145,33),(171,15),
           (175,7),(194,37),(215,25),(230,24),(277,68),(298,15),(410,128),(558,96)]]
modal.POLES=poles
D=1+sum(1 if not p.imag else 2 for p in poles)
def flat_ratio(f):
    # The flat P case applies only to measured data once FLI is removed.
    return np.exp(-2j*np.pi*f*25e-9)/falc_shape(f)

def convert():
    plants=validate.measured_plants()
    fname=validate.DATA/'hybrid_engagement_20261207/fli/closed_loop_injection/falc_inverting_60khz/gain_step/ALL0108_electrical.csv'
    cal=pd.read_csv(fname)
    c=np.r_[np.arange(30,51,5),200,np.arange(580,801,5)]*1000.
    gains=[]
    for v in c:
        near=cal[abs(cal.frequency_hz-v)<=10000]
        clean=near[near.coherence>=.6]
        if len(clean): near=clean
        gains.append(10**(near.gain_db.median()/20)*np.exp(1j*np.deg2rad(near.phase_deg.median())))
    gains=np.array(gains)/abs(gains[5])
    for name,(f,h) in plants.items():
        ratio=flat_ratio(f)
        low=(f<50e3)|(f>580e3)
        ratio[low]=np.exp(-2j*np.pi*f[low]*25e-9)/np.interp(f[low],c,gains)
        if name.startswith('Dec 11 fitted'):
            # Recalculate the 30-50 kHz interval directly from the raw data below.
            lo_f,lo_h=edge_rows((1,2,3))
            use=lo_f<50e3
            b=pd.Series(lo_h[use]/np.interp(lo_f[use],c,gains)*np.exp(-2j*np.pi*lo_f[use]*25e-9),index=lo_f[use]).groupby(level=0).mean()
            ratio[low]=np.interp(f[low],np.r_[b.index.to_numpy(),50000],np.r_[b.to_numpy(),h[~low][0]*ratio[~low][0]])/h[low]
        plants[name]=f,h*ratio
    return plants

def optimize(plants, kind, start=0, strategy=0, tail=0.):
    fg,hg=plants['Dec 11 fitted grid']
    # Include edge checks down to 5 kHz using a constant low-frequency optical gain.
    f=np.r_[np.arange(2e3,30e3,500), fg[::14]]
    lo=f<3e4
    h=np.interp(f,fg,hg)
    h[lo]=hg[0]*30e3/f[lo]*np.exp(-2j*np.pi*(f[lo]-30e3)*245e-9)
    for name,(fr,hr) in plants.items():
        if name.startswith('Dec 11 fitted'): continue
        f,h=np.r_[f,fr],np.r_[h,hr]
    # For repeated points retain the largest representative of each phase range.
    t=pd.DataFrame(dict(f=f,h=h,mag=abs(h),fb=np.rint(f/325),ab=np.rint(np.angle(h,deg=True)/7)))
    t=t.loc[t.groupby(['fb','ab']).mag.idxmax()]
    f,h=t.f.to_numpy(), t.h.to_numpy()
    base=modal.basis(f)
    active=h[:,None]*base
    phase=np.deg2rad(11)+2*np.pi*f*20e-9
    guard_hi=1.26
    ar=np.cos(phase)
    ai=np.sin(phase)
    stop=(f>=204999.5)&(f<=225000.5)
    B=active[stop]
    # Use short grids for optimization and validate exact PSD bins with all repeats.
    noise=pd.read_csv(validate.OPT/'measured_phase_psd.csv')
    fr=[];weights=[]
    priorities=[(.17,.27,.21,.07,.15,.10,.03),(.33,.38,.13,.04,.06,.04,.02),(.17,.22,.13,.03,.20,.20,.05)][strategy]
    for (lo,hi),wt in zip([(30,50),(50,100),(100,160),(160,205),(225,300),(300,440),(440,580)],priorities):
        local=noise[noise.frequency_hz.between(1000*lo,1000*hi)]
        sub=local.groupby(np.rint(local.frequency_hz/650)).agg({'frequency_hz':'mean','slow_train':'sum'})
        fr.extend(sub.frequency_hz);weights.extend(wt*sub.slow_train/sub.slow_train.sum())
    fr=np.array(fr)
    weights=np.array(weights)
    grid=modal.basis(fr)*np.interp(fr,fg,hg)[:,None]
    fe=np.r_[np.arange(0,30100,500),np.geomspace(31000,modal.FS/2,240)]
    be=modal.basis(fe)
    cap=np.interp(fe,[0,3e4,8e4,2e5,5e5,8e5,1.1e6,2e6,modal.FS/2],[1.,1.5,2.6,3.5,3.5,1.6,.75,.4,.05])
    hand=fe<=30e3
    print('grid sizes',len(f),len(fr),flush=True)
    def cost(c,k):
        # Minimize additive phase variance subject to peak sensitivity and stop constraints.
        l=grid@c
        mag=abs(1+l)**2
        obj=weights@(1/mag)+1e-5*(c@c)
        grad=-2*((weights/mag**2*(1+l).conj())@grid).real+2e-5*c
        # Worst phase uncertainty rotates the loop toward the negative real axis.
        l=active@c
        angle=np.clip(np.angle(-l),-phase,phase)
        r=l*np.exp(-1j*angle)
        scale=np.clip(-r.real/np.maximum(1e-12,abs(l)**2),0,guard_hi)
        z=1+scale*r
        delta=np.minimum(0.,abs(z)-.52)
        obj+=k*delta@delta
        grad+=2*k*((delta*scale*z.conj()*np.exp(-1j*angle)/np.maximum(abs(z),1e-12))@active).real
        for matrix,limit in [(B,.184),(be,cap)]:
            r=matrix@c
            violation=np.maximum(0,abs(r)-limit)
            obj+=k*violation@violation
            grad+=2*k*((violation*r.conj()/np.maximum(abs(r),1e-12))@matrix).real
        # Maintain a positive low-frequency gain, without phase collapse at the handoff.
        v=be[hand]@c
        for orientation,ceiling in [(-1.,-.14),(1j-.12,0.),(-1j-1.8,0.)]:
            bad=np.maximum(0,(orientation*v).real-ceiling)
            obj+=k*bad@bad
            grad+=2*k*(orientation*bad@be[hand]).real
        return obj,grad
    initial=np.zeros(D)
    if start==0: initial[3]=.16
    if start==1: initial[3]=.8
    if start==2: initial[4]=.7;initial[2]=-.4
    if start==3: initial[4]=1.25;initial[3]=-.7
    if start==4: initial[2]=.2;initial[3]=3;initial[5]=1.
    if start==5: initial[4]=6.; initial[3]=-4
    if start==6: initial[2]=.8;initial[3]=-.8;initial[4]=1.0
    if start==7: initial[0]=2.
    if start==8: initial[0]=5.
    # Each stage increases the penalty until hard full-grid validation can set a scalar.
    c=initial
    for k,n in [(.04,440),(.5,330),(8.,330),(180.,340)]:
        r=minimize(cost,c,args=(k,),method='L-BFGS-B',jac=True,bounds=[(-6,6)]*D,options={'maxiter':n,'maxcor':22,'ftol':1e-11,'gtol':2e-8})
        c=r.x
        print('k,loss,nit',k,r.fun,r.nit,'minmax',np.min(c),np.max(c),flush=True)
    return c

def check(c,plants,folder):
    folder.mkdir(exist_ok=True)
    np.savetxt(folder/'residues.csv',c)
    nominal=3.
    modes=modal.map_filter(c,nominal)
    (folder/'controller_modes.svh').write_text('// Parallel EQ for flat-P scenario.\n'+modal.header(*modes).split('\n',1)[1])
    validate.HERE=folder
    eq=lambda f:modal.response(f,*modes)
    # Correct nominal marginal projection above 580 kHz using flat instead of FLI.
    fe,he=plants['Dec 11 rep 1']
    validate.edge_rows=lambda _: (fe,he)
    report=validate.compare({'new notch':eq},plants)
    print(report.to_string(index=False),flush=True)
    gain=report.operating_gain_V_V.iloc[0]
    fg,hg=plants['Dec 11 fitted grid']
    f=np.array([0,5,10,15,20,25,30,40,50,65,80,100,125,150,175,190,208,213,219,225,250,275,300,350,400,500,650,800,1200])*1e3
    a=gain*eq(f)
    h=np.interp(f,fg,hg)
    extrap=(f<30000)&(f>0)
    h[extrap]=hg[0]*3e4/f[extrap]*np.exp(-2j*np.pi*(f[extrap]-3e4)*245e-9)
    h[(f<1)|(f>580e3)]=np.nan
    out=pd.DataFrame(dict(khz=f/1e3,C=abs(a),arg=np.angle(a,deg=True),L=abs(h*a),argL=np.angle(h*a,deg=True),R=20*np.log10(abs(1+h*a))))
    print(out.round(2).to_string(index=False))
    print(pd.read_csv(folder/'validation_noise.csv').to_string(index=False))
    out.to_csv(folder/'electronics.csv',index=False)
    return modes

if __name__=='__main__':
    start=int(sys.argv[1]);strategy=int(sys.argv[2])
    kind=f'P_{start}_{strategy}' 
    plants=convert()
    folder=HERE/kind
    c=np.loadtxt(folder/'residues.csv') if '--reuse' in sys.argv else optimize(plants,kind,start,strategy)
    modes=check(c,plants,folder)
    if '--rtl' in sys.argv: modal.simulate_adc(*modes,folder=folder)
