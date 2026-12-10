"""Compare CH3 voltages with all possible single-quadrature projections of the I/Q beat.

The acquisition times are independent. Calibrate the ideal mixer by half the
0.5–99.5 percentile scope fringe span, and sweep the unknown relative LO phase.
Eigenvalues of the band-integrated two-quadrature covariance give the extremes.
"""
from pathlib import Path
import csv
import numpy as np
from scipy import signal
import matplotlib.pyplot as plt

out=Path(__file__).resolve().parent
scope_dir=Path('/media/levlabcukomen/USB321FD')
source=next((Path.home()/'Downloads').glob('ScopeCaptureMatchedSettings*202558*.npz'))
with np.load(source) as a:
    z=a['i_adc_counts'].astype('complex64')
    z.imag=a['q_adc_counts']
    fs_native=float(a['sample_rate_hz'])
amplitude=abs(z)
fs=fs_native/4
bands=[(50e3,150e3),(200e3,300e3),(400e3,1e6),(1e6,4.9e6),(1.72e6,1.735e6)]
def iq_covariances(w):
    w=signal.resample_poly(w,1,4)
    kw=dict(fs=fs,nperseg=65536,noverlap=32768)
    f,pi=signal.welch(w.real,**kw)
    _,pq=signal.welch(w.imag,**kw)
    _,cross=signal.csd(w.real,w.imag,**kw)
    df=f[1]
    cov=[]
    for lo,hi in bands:
        m=(f>=lo)&(f<hi)
        piq=np.sum(cross[m].real)*df
        cov.append(np.array([[pi[m].sum()*df,piq],[piq,pq[m].sum()*df]]))
    return np.sqrt(np.maximum(0.,np.linalg.eigvalsh(cov)))
bounds=iq_covariances(z/amplitude.mean(dtype='f8'))
pm=iq_covariances(z/amplitude)
# An oscilloscope sampling faster analog fluctuations without an ideal Nyquist
# filter can fold them into baseband. Fold the observed full-rate I/Q covariance
# to estimate this effect, with an assumed flat input up to the I/Q Nyquist.
scaled=z/amplitude.mean(dtype='f8')
kw=dict(fs=fs_native,nperseg=65536,noverlap=32768)
fn,ii=signal.welch(scaled.real,**kw)
_,qq=signal.welch(scaled.imag,**kw)
_,iq=signal.csd(scaled.real,scaled.imag,**kw)
def folded_bounds(rate,lo,hi):
    image=abs((fn+rate/2)%rate-rate/2)
    use=(image>=lo)&(image<hi)
    xx,yy,xy=[v[use].sum()*(fn[1]-fn[0]) for v in (ii,qq,iq.real)]
    return np.sqrt(np.linalg.eigvalsh([[xx,xy],[xy,yy]]))
rows=[]
for n in range(19,25):
    path=scope_dir/f'ALL{n:04d}'/f'F{n:04d}CH3.CSV'
    t,y=np.loadtxt(path,delimiter=',',usecols=(3,4),unpack=True)
    rate=1/np.median(np.diff(t));df=rate/len(t)
    tapers=signal.windows.dpss(len(y),2.5,Kmax=4)
    psd=2*np.mean(abs(np.fft.rfft((y-y.mean())*tapers))**2,axis=0)/rate
    psd[[0,-1]]*=.5
    f=np.fft.rfftfreq(len(y),1/rate)
    peak_v=np.ptp(np.quantile(y,[.005,.995]))/2
    for k,(lo,hi) in enumerate(bands):
        if hi>rate/2:continue
        measured=np.sqrt(np.sum(psd[(f>=lo)&(f<hi)])*df)
        rows.append([n,lo,hi,peak_v,measured,*(peak_v*bounds[k]),*(peak_v*pm[k]),*(peak_v*folded_bounds(rate,lo,hi))])
with (out/'ideal_mixer_vs_scope.csv').open('w',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['scope','low_Hz','high_Hz','mixer_peak_V','CH3_Vrms','IQ_min_Vrms','IQ_max_Vrms','unit_phase_min_Vrms','unit_phase_max_Vrms','flat_scope_folded_IQ_min_Vrms','flat_scope_folded_IQ_max_Vrms'])
    writer.writerows(rows)
fig,ax=plt.subplots(figsize=(8.4,4.4),layout='constrained')
for n,lo,hi,amp,meas,l,h,_,_,fl,fh in rows:
    k=bands.index((lo,hi)); x=k+(n-21.5)*.055
    ax.plot([x,x],[1000*l,1000*h],lw=4,color='#80aabd',alpha=.92,solid_capstyle='round')
    ax.plot([x+.012,x+.012],[1000*fl,1000*fh],lw=2,color='#649267',solid_capstyle='round')
    ax.plot(x,1000*meas,'.',color='#a64d24',ms=7)
for k in range(len(bands)):
    nums=np.array([r[4:] for r in rows if r[1]==bands[k][0] and r[2]==bands[k][1]])
    print(bands[k], np.round([nums[:,0].min(),nums[:,0].max(),nums[:,1].min(),nums[:,2].max(),nums[:,5].min(),nums[:,6].max()],5))
ax.plot([],[],'.',color='#a64d24',ms=8,label='Measured CH3 (one dot per record)')
ax.plot([],[],lw=4,color='#80aabd',label='Ideal mixer from I/Q (all LO phases)')
ax.plot([],[],lw=2,color='#649267',label='I/Q folded at scope sample rate (flat input to 30.72 MHz)')
ax.set(yscale='log',ylabel='Band-integrated mixer voltage (mV RMS)',
       title='Measured analog IF and expected projection of the digital beat',
       xticks=range(len(bands)),xticklabels=['50–150 kHz','200–300 kHz','0.4–1 MHz','1–4.9 MHz','1.720–1.735 MHz'])
ax.grid(axis='y',alpha=.2)
ax.spines[['top','right']].set_visible(False)
ax.legend(fontsize=9)
fig.savefig(out/'ideal_mixer_vs_scope.png',dpi=170)
