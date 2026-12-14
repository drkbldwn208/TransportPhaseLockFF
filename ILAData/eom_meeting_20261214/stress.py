"""Conditional resolution at the measured dip, with 40 independent 4-shot averages."""
import numpy as np
import pandas as pd
from meeting import here,plt,save,blue,orange,ink,Line2D

def dip_test():
    d=pd.read_csv(here/'null.csv').sort_values(['repeat','requested_Hz'])
    assert d.valid.all()
    f=np.unique(d.requested_Hz)/1e3
    target=(d.true_real_MHz_V.to_numpy()+1j*d.true_imag_MHz_V.to_numpy())[:len(f)]
    h=(d.real_MHz_V.to_numpy()+1j*d.imag_MHz_V.to_numpy()).reshape(40,4,len(f)).mean(axis=1)
    err=np.abs(np.angle(h/target,deg=True))
    deg=np.angle(h[:,1:]*h[:,:-1].conj(),deg=True).sum(axis=1)
    expected=np.angle(target[1:]*target[:-1].conj(),deg=True).sum()
    errors=np.rint((deg-expected)/360)
    counts=np.unique(errors,return_counts=True)
    print('Turn errors relative to injected dip',counts)
    summary=pd.DataFrame(dict(f_kHz=f,assumed_MHz_V=abs(target),
        rms_error_MHz_V=np.sqrt(np.mean(abs(h-target)**2,axis=0)),
        median_deg=np.median(err,axis=0),p95_deg=np.percentile(err,95,axis=0)))
    print(summary.round(3).to_string(index=False))
    summary.to_csv(here/'dip_precision.csv',index=False)
    fig,(a,b)=plt.subplots(1,2,figsize=(13,6.5))
    fig.subplots_adjust(left=.09,right=.967,top=.74,bottom=.19,wspace=.32)
    for ax,k in zip((a,b),[0,np.argmin(abs(target))]):
        ax.scatter(h[:,k].real,h[:,k].imag,s=33,color=blue,alpha=.75,edgecolor='none')
        ax.axhline(0,color='#748695',lw=1.1); ax.axvline(0,color='#748695',lw=1.1)
        ax.plot([0,target[k].real],[0,target[k].imag],color=orange,lw=3.2)
        ax.scatter(target[k].real,target[k].imag,color=orange,marker='D',ec='white',s=125,zorder=4)
        ax.set_title(f'{f[k]:g} kHz',fontsize=22)
        ax.set(aspect='equal',xlabel='In phase (MHz/V)',ylabel='Quadrature (MHz/V)')
    a.set(xlim=(-.1,.54),ylim=(-.05,.59))
    b.set(xlim=(-.25,.20),ylim=(-.2,.25))
    fig.suptitle('Phase becomes uncertain at the deepest cancellation',fontsize=24,weight='bold',y=.98)
    handles=[Line2D([],[],marker='D',ls='',ms=10,color=orange,label='Input response'),
             Line2D([],[],marker='o',ls='',ms=8,color=blue,label='Four-record means')]
    fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,.925),frameon=False,
               handlelength=1.2,handletextpad=.45,ncol=2,fontsize=18)
    save(fig,'dip_check')

if __name__=='__main__':
    dip_test()
