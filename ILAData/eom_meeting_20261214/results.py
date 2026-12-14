"""Estimate the winding from the accepted complex samples, independent of model truth.
Pointwise phase errors use principal differences. Net rotation uses the full path.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from meeting import here, plt, save, ink, blue, orange, Line2D

conditions=['quiet','slow','free','wide']
models=['signed','weak','positive','mirror']
names={'signed':'Fitted couplings','weak':'Weaker couplings','positive':'Same-sign fit','mirror':'Equal gain, reflected zero'}
raw=pd.read_csv(here.parent/'eom_inverse_20261211/qc/frequency_quality.csv')
raw=raw[raw.frequency_hz.between(195000,245000)]
grid=raw.frequency_hz.to_numpy()
x=grid/1e3
def net_deg(z):
    return np.angle(z[...,1:]*z[...,:-1].conj(),deg=True).sum(axis=-1)
def unwrap(z):
    return np.rad2deg(np.unwrap(np.angle(z)))
def rms(x):
    return np.sqrt(np.mean(abs(x)**2))

def complex_bootstrap(Z, seed=123):
    """Empirical repeat resampling at each tone. No coupling model used in counting."""
    rng=np.random.default_rng(seed)
    estimates=[]
    for _ in range(20):
        index=rng.integers(len(Z),size=(100,len(Z),Z.shape[1]))
        trial=Z[index,np.arange(Z.shape[1])].mean(axis=1)
        estimates.extend(net_deg(trial))
    return np.asarray(estimates)

def summarize():
    runs=pd.read_csv(here/'main.csv')
    assert len(runs)==len(grid)*4*13 and not runs.duplicated(['condition','model','requested_Hz','repeat']).any()
    assert np.array_equal(grid,np.unique(runs.requested_Hz))
    assert np.isfinite(runs.real_MHz_V).equals(runs.valid)
    assert np.all(runs.valid==runs['flags'].isna())
    assert runs.drive_mVpp.between(39.5,40).all()
    stats=[]
    averages=[]
    traces={}
    for condition in conditions:
        for model in models:
            d=runs[(runs.condition==condition)&(runs.model==model)].sort_values(['repeat','requested_Hz'])
            ref=(d.true_real_MHz_V.values+1j*d.true_imag_MHz_V.values).reshape(-1,len(x))[0]
            Z=(d.real_MHz_V.values+1j*d.imag_MHz_V.values).reshape(-1,len(x))
            counts=np.isfinite(Z).sum(axis=0)
            valid=counts>0
            h=np.full(len(x),complex(np.nan,np.nan))
            h[valid]=np.nansum(Z[:,valid],axis=0)/counts[valid]
            good=valid & (abs(ref)>=.5)
            ratio=h[valid]/ref[valid]
            angle=np.abs(np.angle(ratio,deg=True))
            db=np.abs(20*np.log10(abs(ratio)))
            turn=net_deg(ref)
            turns=net_deg(h) if valid.all() else np.nan
            b=complex_bootstrap(Z) if np.isfinite(Z).all() and len(Z)>1 else []
            if condition=='quiet':
                assert np.max(abs(ratio-1))<.002
            row=dict(condition=condition,model=model,accepted=int(counts.sum()),attempted=Z.size,
                     tones=int(valid.sum()),complete=int((counts==len(Z)).sum()),target_deg=turn,net_deg=turns,
                     median_abs_deg=np.median(angle),p95_abs_deg=np.percentile(angle,95),max_abs_deg=np.max(angle),
                     median_abs_dB=np.median(db),p95_abs_dB=np.percentile(db,95),
                     rms_complex_MHz_V=rms(h[valid]-ref[valid]),p95_strong_deg=np.percentile(abs(np.angle(h[good]/ref[good],deg=True)),95),
                     bootstrap_turn_match=np.mean(np.rint(np.array(b)/360)==round(turn/360)) if len(b) else np.nan)
            stats.append(row)
            for i, freq in enumerate(grid):
                averages.append([condition,model,freq,counts[i],ref[i].real,ref[i].imag,h[i].real,h[i].imag])
            traces[condition,model]=(ref,h)
    summary=pd.DataFrame(stats)
    print(summary.drop(columns=['p95_strong_deg','median_abs_dB','max_abs_deg','p95_abs_dB']).round(3).to_string(index=False))
    summary.to_csv(here/'results.csv',index=False)
    pd.DataFrame(averages,columns=['condition','model','frequency_Hz','n_valid','truth_real_MHz_V',
        'truth_imag_MHz_V','mean_real_MHz_V','mean_imag_MHz_V']).to_csv(here/'recovered.csv',index=False)
    for cond in ('wide','slow'):
        a=abs(traces[cond,'signed'][0]); b=abs(traces[cond,'mirror'][0])
        assert max(abs(a-b))<1e-10
    f=next((here.parent/'eom_inverse_20261211/raw').glob('*.csv'))
    measurements=pd.read_csv(f)
    measurements=measurements[measurements.frequency_hz.round().isin(grid)].sort_values(['repeat','frequency_hz'])
    assert measurements.valid.all()
    z=(measurements.fm_real_hz_per_v.values+1j*measurements.fm_imag_hz_per_v.values).reshape(-1,len(x))/1e6
    assert np.max(abs(z.mean(axis=0)-(raw.real_MHz_per_V.values+1j*raw.imag_MHz_per_V.values)))<1e-6
    bootstrap=complex_bootstrap(z)
    print('Measured per-repeat rotation and complex mean, degrees',net_deg(z),net_deg(z.mean(axis=0)))
    print('Measured resampled turns',np.unique(np.rint(bootstrap/360),return_counts=True))
    print('Strongest weak-point caveat',x[abs(z.mean(axis=0)).argmin()],min(abs(z.mean(axis=0))))
    print('Median p99 detuning (Hz)',runs.groupby('condition').background_p99_Hz.median().to_dict())
    print('Flags',runs.groupby(['condition','flags']).size())
    return traces

def plot_check(traces, pair, filename):
    fig,axes=plt.subplots(2,2,figsize=(14,8),sharex='col',sharey='row')
    fig.subplots_adjust(left=.122,right=.975,bottom=.13,top=.80,hspace=.12,wspace=.075)
    for col,m in enumerate(pair):
        ax,bx=axes[:,col]
        ax.set_title(names[m],fontsize=22,pad=10)
        for cond,color,marker in [('wide',orange,'o'),('slow',blue,'.')]:
            ref,h=traces[cond,m]
            # Do not assign a phase to a missing tone. Draw unwrapped measured
            # traces independently, without shifting either to match the input.
            valid=np.isfinite(h)
            ax.plot(x[valid],abs(h[valid]),marker,ms=4.4 if cond=='wide' else 7,alpha=.76,mew=0,color=color)
            bx.plot(x[valid],unwrap(h[valid]),marker,ms=4.4 if cond=='wide' else 7,alpha=.76,mew=0,color=color)
        ax.plot(x,abs(ref),color=ink,lw=2)
        bx.plot(x,unwrap(ref),color=ink,lw=2)
        ax.set_ylim(-.05,4.7)
        bx.set(xlim=(195,245),ylim=(-446,170),yticks=[-360,-180,0,90],xticks=[200,210,220,230,240],xlabel='Drive frequency (kHz)')
        bx.axhline(-360,color='#869BA9',ls='--',lw=1.1)
    axes[0,0].set_ylabel('Tuning (MHz/V)')
    axes[1,0].set_ylabel('Unwrapped phase (°)')
    handles=[Line2D([],[],lw=2.2,color=ink,label='Input model'),
             Line2D([],[],ls='',marker='o',ms=8,color=blue,label='Slow lock · 2 MHz IF'),
             Line2D([],[],ls='',marker='o',ms=8,color=orange,label='Free running · 3.85 MHz IF')]
    fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,.934),frameon=False,ncol=3,
               columnspacing=1.4,handlelength=1.5,handletextpad=.4,fontsize=18)
    fig.suptitle('Can the recorder recover a full phase turn?',y=.978,fontsize=26,weight='bold')
    save(fig,filename)

if __name__=='__main__':
    traces=summarize()
    plot_check(traces,['signed','weak'],'reconstruction')
    plot_check(traces,['signed','mirror'],'equal_gain_check')
