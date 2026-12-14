"""Fit the optical frequency shift per preamp volt, including causal quadrature terms.
Fit repeats 1-3, test repeat 4 and the later independent optical measurement.
The fit is local to 151-313 kHz. All s-plane coordinates use s/(2*pi) in kHz.
"""
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.linalg import block_diag
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
archive=here.parents[1]
sys.path.insert(0,str(archive/'eom_inverse_20261211/fit'))
from fit_modes import read_records,averages,fit,rms,BANDS
from matplotlib import pyplot as plt
d=read_records()
d=d[d.f.between(151,313)]
training=averages(d[d['repeat']<=3])
test=averages(d[d['repeat']==4])
observed=averages(d)
raw13=pd.read_csv(next((archive/'eom_electrodes_20261213/raw').glob('custom_150V*.csv')))
raw13=raw13[raw13.valid & raw13['flags'].fillna('').eq('')].copy()
raw13['f']=raw13.frequency_hz.round()/1e3
raw13['h']=(raw13.fm_real_hz_per_v+1j*raw13.fm_imag_hz_per_v)/1e6
check=averages(raw13)
init=pd.read_csv(archive/'eom_controller_20261213/microscopic/wide/joint_poles.csv')
f0=init.f0_kHz.values
width=init.width_kHz.values
def response_basis(f, centers, widths, delay_ns, quadrature):
    # Each mode has a real numerator proportional to A*f0 + B*s.
    # The B term is a velocity-like readout or effective phase of a mode.
    s=1j*np.asarray(f)[:,None]
    den=centers**2+widths*s+s*s
    cols=[np.ones_like(s),centers*widths/den]
    if quadrature:
        cols.append(s*widths/den)
    return np.hstack(cols)*np.exp(-2*np.pi*s*delay_ns*1e-6)
def physical_model(quadrature,delay_ns):
    f=training.index.values
    weights=np.sqrt(np.clip(np.gradient(f)/np.median(np.diff(f)),.25,4))
    def solve(p):
        centers,widths=np.split(p,2)
        mat=response_basis(f,centers,widths,delay_ns,quadrature)*weights[:,None]
        y=training.values*weights
        gain=np.linalg.lstsq(np.vstack([mat.real,mat.imag]),np.r_[y.real,y.imag],rcond=None)[0]
        err=mat@gain-y
        return np.r_[err.real,err.imag],gain
    model=least_squares(lambda p:solve(p)[0],np.r_[f0,width],bounds=(np.r_[f0-width,width/5],np.r_[f0+width,width*5]))
    assert model.success and not model.active_mask.any()
    centers,widths=np.split(model.x,2)
    gain=solve(model.x)[1]
    if not quadrature: gain=np.r_[gain,0*centers]
    # Zeros of the proper rational part with the delay factored out.
    # Derivative here means a readout of a damped state, no unbounded differentiator.
    A,B=np.split(gain[1:],2)
    M=block_diag(*[np.array([[0,1],[-c*c,-b]]) for c,b in zip(centers,widths)])
    drive=np.tile([0.,1.],len(A))
    readout=np.column_stack([centers*widths*A,widths*B]).ravel()
    roots=np.linalg.eigvals(M-np.outer(drive,readout)/gain[0])
    print('delay, prompt, RHP and near-dip zeros',delay_ns, gain[0],roots[(roots.imag>0)&((roots.real>0)|(abs(roots.imag-220.5)<.65))])
    if quadrature and delay_ns==239.61:
        pd.DataFrame(dict(center_kHz=centers,width_kHz=widths,displacement_MHz_V=A,quadrature_MHz_V=B,
                     prompt_MHz_V=gain[0],delay_ns=delay_ns)).to_csv(here/'causal_parameters.csv',index=False)
        print('residues',np.column_stack((centers,widths,A,B)).round(3))
    return lambda f: response_basis(f,centers,widths,delay_ns,True)@gain
fixed=physical_model(False,239.61)
extended=physical_model(True,239.61)
central=training.loc[192:251]
_,_,empirical,_=fit(central.index.values,central.values,BANDS['cluster'][2])
def fit_stats(label,H):
    f=np.linspace(220,221,10001)
    a=abs(H(f)); idx=a.argmin()
    print(label, 'dip',f[idx],a[idx],'at 220.625',abs(H([220.625])[0]))
    print('complex rms central, dip, Dec13 dip, Dec13 all', [round(rms(H(y.index.values)-y.values),4) for y in [test.loc[192:251],test.loc[220:221.25],check.loc[220:221.25],check]])
    r=H(np.linspace(195,245,5001))
    print('rotation',np.angle(r[1:]*r[:-1].conj(),deg=True).sum())
for name,H in [('real',fixed),('causal',extended),('empirical',empirical),('causal 185ns',physical_model(True,185))]:
    fit_stats(name,H)
grid=np.linspace(151,313,16201)
hf=extended(grid)
strict=fixed(grid)
h_emp=np.full_like(hf,np.nan)
central_band=(grid>=192)&(grid<=251)
h_emp[central_band]=empirical(grid[central_band])
pd.DataFrame(dict(frequency_kHz=grid,causal_Re_MHz_V=hf.real,causal_Im_MHz_V=hf.imag,
           real_modes_Re_MHz_V=strict.real,real_modes_Im_MHz_V=strict.imag,
           empirical_Re_MHz_V=h_emp.real,empirical_Im_MHz_V=h_emp.imag)).to_csv(here/'responses.csv',index=False)
def phase(h):
    return np.rad2deg(np.unwrap(np.angle(h)))
raw=pd.read_csv(archive/'eom_inverse_20261211/qc/frequency_quality.csv')
raw=raw[(raw.n_valid>=3)&(raw.frequency_hz<=600000)]
x=raw.frequency_hz.values/1e3
m=raw.gain_MHz_per_V.values
reliable=m>2*raw.sem_MHz_per_V.values
ph=np.full(len(raw),np.nan)
ph[reliable]=phase((raw.real_MHz_per_V.values+1j*raw.imag_MHz_per_V.values)[reliable])
for freq in (151,170,195,225,245,290,310):
    i=np.argmin(abs(grid-freq))
    print(freq,phase(hf)[i],ph[np.argmin(abs(x-freq))])

sys.path.insert(0,str(here.parent))
from meeting import save,blue,orange,ink,Line2D,NullLocator
def plot_bode(filename,broadband):
    fig,axes=plt.subplots(2,2,figsize=(14,8.1),sharex='col',sharey='row')
    fig.subplots_adjust(left=.12,right=.966,top=.84,bottom=.135,hspace=.105,wspace=.065)
    if broadband:
        parts=[]
        for label in ['50','low','175','cluster','298','325','400','550_detail']:
            lo,hi=BANDS[label][0]
            seg=grid[central_band] if label=='cluster' else np.linspace(lo,hi,2800)
            h=empirical(seg) if label=='cluster' else None
            if h is None:
                tab=pd.read_csv(archive/'eom_inverse_20261211/fit/local_fit_curves.csv')
                tab=tab[tab.band==label]
                seg=tab.frequency_hz.values/1e3
                h=tab.fit_real_MHz_V.values+1j*tab.fit_imag_MHz_V.values
            # Align each disconnected fit window at its left edge only.
            p=phase(h)
            offset=360*round((np.interp(seg[0],x[reliable],ph[reliable])-p[0])/360)
            parts.append((seg,abs(h),p+offset))
    else:
        parts=[(grid,abs(hf),phase(hf))]
    for j in range(2):
        a,b=axes[:,j]
        for ax,obs in [(a,m),(b,ph)]:
            ax.plot(x,obs,'.',color=blue,ms=(5.8 if j else 4.6),mew=0,alpha=.84)
            if j==0:
                ax.axvspan(195,245,color='#E4F2FA',lw=0)
        for seg,mag,phs in parts:
            a.plot(seg,mag,color=orange,lw=2.1)
            b.plot(seg,phs,color=orange,lw=2.1)
        a.set_yscale('log')
        a.set_yticks([.1,.3,1,3,6],labels=['0.1','0.3','1','3','6'])
        a.yaxis.set_minor_locator(NullLocator())
        a.set_ylim(.038,8)
        b.axhline(-360,lw=1.1,color='#869BA9',ls='--')
        b.set(ylim=(-477,170),yticks=[-360,-180,0],xlabel='Drive frequency (kHz)')
    if broadband:
        axes[1,0].set(xlim=(30,600),xticks=np.arange(100,601,100))
    else:
        axes[1,0].set(xlim=(151,313),xticks=np.arange(160,311,30))
    axes[1,1].set(xlim=(195,245),xticks=np.arange(200,241,10))
    axes[0,0].set_ylabel('Tuning (MHz/V)')
    axes[1,0].set_ylabel('Unwrapped phase (°)')
    fig.suptitle('EOM and custom amplifier',fontsize=27,weight='bold',y=.972)
    handles=[Line2D([],[],color=blue,marker='o',ms=8,linestyle='none',label='Measured'),
             Line2D([],[],color=orange,lw=2.7,label='Empirical fits' if broadband else 'Ten-mode fit')]
    fig.legend(handles=handles,ncol=2,loc='upper center',bbox_to_anchor=(.5,.93),
               frameon=False,fontsize=18,handlelength=1.8,handletextpad=.5,columnspacing=1.6,borderaxespad=.25)
    for ext in ('.png','.pdf'):
        fig.savefig(here/(filename+ext))
    if Path('/tmp/meeting_sim1214').is_dir():
        fig.savefig('/tmp/meeting_sim1214/'+filename+'.png',dpi=69)
    plt.close(fig)
plot_bode('full_fit',False)
plot_bode('broadband_fit',True)
