"""Test whether the held FPGA output predicts signed or unsigned changes on CH3."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.signal import savgol_filter

usb = Path('/media/levlabcukomen/USB321FD')
here=Path(__file__).resolve().parent
period_us = 1e6/240000

def read_scope(n,c):
    return np.loadtxt(usb/f'ALL{n:04}'/f'F{n:04}CH{c}.CSV',delimiter=',',usecols=(3,4),unpack=True)

def corr(x,y):
    if len(x)<5 or min(np.std(x),np.std(y))<1e-10:return np.nan
    return np.corrcoef(x,y)[0,1]

def get_blocks(n):
    t,x=read_scope(n,1);_,y=read_scope(n,3)
    t=(t-t[0])*1e6
    dt=np.median(np.diff(t))
    # Remove stationary electrical lines on CH1 via least squares before locating DAC steps.
    design=[np.ones(len(t))]
    for f_MHz in [.303,.606,1.212]:
        for trig in (np.cos,np.sin):
            design.append(trig(2*np.pi*f_MHz*t))
    M=np.transpose(design);x-=M@np.linalg.lstsq(M,x,rcond=None)[0]
    def meanvar(z):
        av=np.bincount(z,x)/np.bincount(z)
        return np.mean((x-av[z])**2)
    offsets=np.arange(0,period_us,.025)
    # Minimize the residual inside clock cells, including both partial ends.
    residuals=[]
    for off in offsets:
        k=np.floor((t-off)/period_us).astype(int)
        residuals.append(meanvar(k-k.min()))
    edge=offsets[np.argmin(residuals)]
    print('clock',n,'best',round(edge,3),'range fit improvement',round((max(residuals)-min(residuals))/np.var(x),3))
    grid= np.arange(edge+period_us,t[-1]-12-period_us,period_us)
    win=min(5,len(y))
    # On the 2.5 MS/s record use a short 3-point symmetric derivative.
    v=savgol_filter(y,win if dt<.2 else 3,2)
    dv=savgol_filter(y,win if dt<.2 else 3,2,deriv=1,delta=dt)
    a,b=np.quantile(v,[.005,.995]);mid=(a+b)/2;amp=(b-a)/2
    yy=(v-mid)/amp
    # Signed slope of the *projection* in cycles/us, only when the phase slope is observable.
    local_rate=dv/(2*np.pi*np.sqrt(np.maximum(.01,1-yy**2))*amp)
    local_rate[abs(yy)>.80]=np.nan
    centers=grid+period_us/2
    def held(q):
        return np.array([np.mean(x[abs(t-u)<1.5]) for u in q])
    step=held(centers)-held(centers-period_us)
    return t,y,local_rate,yy,grid,step,held(centers-period_us)

def frame():
    rows=[]
    for n in range(19,25):
        t,y,f,yy,grid,step,pre=get_blocks(n)
        for j,g in enumerate(grid):
            for lag in np.arange(-4,12.25,.5):
                valid=(abs(t-(g+lag))<.5)&np.isfinite(f)
                if not valid.any():continue
                idx=np.argmin(abs(t-g+.4))
                rows.append([n,j,lag,step[j],pre[j],np.nanmean(f[valid]),np.mean(abs(f[valid])),yy[idx],np.sign(f[idx])])
    return pd.DataFrame(rows,columns=['record','j','lag_us','step_V','prior_V','signed_rate_MHz','abs_rate_MHz','pre_projection','pre_direction'])

if __name__=='__main__':
    p=frame();rows=[]
    for n,g in p.groupby('record'):
        # Baselines must be computed on the same cycle and pre-edge window, then joined by cycle number.
        base=g[g.lag_us.between(-2,-.5)].groupby('j')[['signed_rate_MHz','abs_rate_MHz']].mean()
        for lag in [0,1,2,3,4,5,6,8,10]:
            a=g[g.lag_us.between(lag-.5,lag+.5)].groupby('j').mean().join(base,rsuffix='_pre').dropna(subset=['abs_rate_MHz_pre'])
            ab=a.abs_rate_MHz-a.abs_rate_MHz_pre;sg=a.signed_rate_MHz-a.signed_rate_MHz_pre
            # Reversing two-fold projection ambiguity near zero requires reporting both pre-edge slope branches.
            good=abs(a.pre_projection)<.65
            rows.append([n,lag,len(a),corr(abs(a.step_V),ab),corr(a.step_V,sg),corr(a.step_V*np.sign(a.prior_V),ab),
                        corr(a.step_V[good&(a.pre_direction>0)],sg[good&(a.pre_direction>0)]),
                        corr(a.step_V[good&(a.pre_direction<0)],sg[good&(a.pre_direction<0)]),
                        int((good&(a.pre_direction!=0)&a.pre_direction.notna()).sum())])
    d=pd.DataFrame(rows,columns=['record','lag_us','n_steps','abs_step_vs_accel','signed_step_vs_signed_projection_accel','step_towards_extreme_vs_accel','r_rising_near_zero','r_falling_near_zero','n_near_zero'])
    d.to_csv(here/'step_correlations.csv',index=False)
    # Equal weight per scope record. Shuffle the alignment by whole DAC bins, preserving serial structure.
    rng=np.random.default_rng(20261207)
    summary=[]
    for name in ['signed step vs projected slope','absolute step vs speed change']:
        for lag in [-3,0,1,2,3,4,5,6,8,10]:
            by_record=[]
            for n,g in p.groupby('record'):
                s=g.groupby('j').step_V.mean()
                col='signed_rate_MHz' if name.startswith('signed') else 'abs_rate_MHz'
                target=g[g.lag_us.between(lag-.5,lag+.5)].groupby('j')[col].mean().reindex(s.index)
                if name.startswith('absolute'):
                    target=target-g[g.lag_us.between(-2,-.5)].groupby('j')[col].mean().reindex(s.index)
                    s=abs(s)
                x=s.to_numpy();y=target.to_numpy();mask=np.isfinite(y)
                true=corr(x[mask],y[mask])
                null=[corr(np.roll(x,k)[mask],y[mask]) for k in range(4,len(x)-3)]
                by_record.append((true,np.array(null)))
            r_true=np.mean([a[0] for a in by_record])
            r_null=np.mean([rng.choice(a[1],10000) for a in by_record],axis=0)
            two_sided=(1+sum(abs(r_null)>=abs(r_true)))/(len(r_null)+1)
            summary.append([name,lag,r_true,two_sided,*[a[0] for a in by_record]])
    h=pd.DataFrame(summary,columns=['observable','lag_us','equal_record_mean_r','circular_shift_p_unadjusted',*[f'ALL{i:04d}' for i in range(19,25)]])
    h.to_csv(here/'step_lag_null.csv',index=False)
    print(h.iloc[:,:4].round(4).to_string(index=False))
