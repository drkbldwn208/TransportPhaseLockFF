"""Conditional EOM detection limits and baseline comparison.

No simultaneous drive was recorded. Limits apply to a steady coherent FM tone
at the searched frequency in these records, not to unverified physical EOM gain.
Nonoverlapping Hann-weighted block phasors suppress distant-line leakage.
Hotelling confidence regions assume approximately independent Gaussian block
errors; drift/nonstationarity make this a statistical, conditional estimate.
"""
from pathlib import Path
import json, os
os.environ.setdefault('MPLCONFIGDIR','/tmp/eom_bounds_mpl')
import numpy as np
from scipy import signal, stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
SOURCE=Path('/home/levlabcukomen/Downloads')
EOMS=['EOMMod_ch0_D5_20261207_000009_022372','EOMMod_ch0_D5_20261207_000149_247587','EOMMod_ch0_D5_20261207_000308_201607']
BASELINES=[('Baseline234303','Unconfirmed 352775.crdownload'),('Baseline234633','FreqLockOnly_ch0_D5_20261206_234633_861003.npz')]


def get_frequency(filename):
    with np.load(SOURCE/filename) as d:
        z=d['i_adc_counts']+1j*d['q_adc_counts']; fs=float(d['sample_rate_hz'])
    p=z[1:]*z[:-1].conj()
    center=np.angle(np.sum(p,dtype=np.complex128))*fs/(2*np.pi)
    nu=center+np.angle(p*np.exp(-2j*np.pi*center/fs)).astype(float)*fs/(2*np.pi)
    # Match all records at 480 kS/s; extract phase before software averaging.
    step=round(fs/480000); n=len(nu)//step
    y=nu[:n*step].reshape(-1,step).mean(axis=1)
    return y,fs/step


def block_phasors(y,fs,freqs,nblock=20):
    size=len(y)//nblock
    w=signal.windows.hann(size,sym=False)
    result=np.empty((len(freqs),nblock),complex)
    for b in range(nblock):
        tt=(np.arange(size)+b*size+.5)/fs
        yy=signal.detrend(y[b*size:(b+1)*size],type='linear')
        for k,f in enumerate(freqs):
            result[k,b]=2*np.sum(w*yy*np.exp(-2j*np.pi*f*tt))/w.sum()/np.sinc(f/fs)
    return result


def confidence_bound(phasors,alpha=.05):
    X=np.column_stack([phasors.real,phasors.imag]); n=len(X); mean=X.mean(axis=0)
    cov=np.cov(X,rowvar=False,ddof=1)/n
    critical=2*(n-1)/(n-2)*stats.f.ppf(1-alpha,2,n-2)
    # Conservative circle enclosing the 2D mean confidence ellipse.
    radius=np.sqrt(critical*np.linalg.eigvalsh(cov).max())
    return dict(fit_peak_hz=float(np.linalg.norm(mean)),confidence_radius_hz=float(radius),
                upper_95_peak_hz=float(np.linalg.norm(mean)+radius),
                phasor_sem_hz=float(np.sqrt(np.trace(cov))),
                gain_limit_Hz_per_V_if_delivered_500mVpp=float((np.linalg.norm(mean)+radius)/.25),
                gain_limit_Hz_per_V_if_delivered_1Vpp=float((np.linalg.norm(mean)+radius)/.5))


records={}
for stem in EOMS:
    y,fs=get_frequency(stem+'.npz'); records[stem]=(y,fs)
for label,filename in BASELINES:
    records[label]=get_frequency(filename)

# Identical Welch bin spacing and windows across all baseline and EOM data.
spectra={}; freqs=None
for label,(y,fs) in records.items():
    freqs,psd=signal.welch(y,fs,nperseg=131072,noverlap=65536,window='hann',detrend='constant')
    psd/=np.sinc(freqs/fs)**2
    spectra[label]=psd

summary={}
scan_hz=np.arange(49990.,50010.00001,.25)
for stem in EOMS:
    y,fs=records[stem]; ph=block_phasors(y,fs,scan_hz)
    fixed=confidence_bound(ph[np.argmin(abs(scan_hz-50000))])
    # Bonferroni over the 81 searched grid frequencies (conservative because
    # neighboring templates are correlated). Search spacing ~1/(4*T); allow a further 4% bound for an off-grid tone.
    scan_bounds=[confidence_bound(v,.05/len(scan_hz)) for v in ph]
    maxidx=int(np.argmax([v['upper_95_peak_hz'] for v in scan_bounds]))
    summary[stem]={'fixed_50000_hz':fixed,'scan_49990_to_50010_hz':{
        'grid_spacing_hz':.25,'trial_count':len(scan_hz),'maximum_upper_bound_at_hz':float(scan_hz[maxidx]),
        **scan_bounds[maxidx]},'block_count':20,'block_duration_s':(len(y)//20)/fs}
    print(stem,summary[stem],flush=True)

# List prominent narrow-line neighborhoods by integrated power, not PSD height.
# A +-40 Hz window captures small linewidth/drift and has identical width for
# every record. Convert integral variance to an equivalent sine peak amplitude.
mean_eom=np.mean([spectra[k] for k in EOMS],axis=0)
mean_baseline=np.mean([spectra[k] for k,_ in BASELINES],axis=0)
peaks=signal.find_peaks(mean_eom)[0]
peaks=peaks[(freqs[peaks]>=10)&(freqs[peaks]<=200000)]
rank=sorted(peaks,key=lambda k:mean_eom[k],reverse=True)
selected=[]
for k in rank:
    if all(abs(freqs[k]-freqs[q])>100 for q in selected):selected.append(k)
    if len(selected)==25:break
line_rows=[]
for k in selected:
    f0=float(freqs[k]);m=abs(freqs-f0)<=40;df=freqs[1]-freqs[0]
    row={'center_hz':f0,'integration_half_width_hz':40.}
    for label,ps in spectra.items():row[label+'_equivalent_peak_hz']=float(np.sqrt(2*np.sum(ps[m])*df))
    row['eom_to_baseline_variance_ratio']=float(np.sum(mean_eom[m])/np.sum(mean_baseline[m]))
    line_rows.append(row)
summary['prominent_line_neighborhoods']=line_rows
# Other plausible nominal frequencies, integrated broadly enough for a low-res
# PSD to retain power; already-existing lines must not be attributed to drive.
summary['moving_9k_harmonic_family']={}
for label,ps in spectra.items():
    idx=np.where((freqs>9200)&(freqs<9600))[0]
    fundamental=float(freqs[idx[np.argmax(ps[idx])]])
    family=[]
    for harmonic in range(1,11):
        mask=abs(freqs-harmonic*fundamental)<80
        family.append(dict(harmonic=harmonic,center_hz=harmonic*fundamental,
                           equivalent_peak_hz=float(np.sqrt(2*np.sum(ps[mask])*(freqs[1]-freqs[0])))))
    summary['moving_9k_harmonic_family'][label]=dict(fundamental_hz=fundamental,harmonics=family)

summary['alternative_nominal_frequencies']=[]
for f0 in [50,500,5000,50000]:
    m=abs(freqs-f0)<=max(10.,f0*0.001);df=freqs[1]-freqs[0]
    row={'nominal_hz':f0,'integration_half_width_hz':max(10.,f0*.001)}
    for label,ps in spectra.items():row[label+'_equivalent_peak_hz']=float(np.sqrt(2*np.sum(ps[m])*df))
    row['eom_to_baseline_variance_ratio']=float(np.sum(mean_eom[m])/np.sum(mean_baseline[m]));summary['alternative_nominal_frequencies'].append(row)
(ROOT/'eom_conditional_bounds.json').write_text(json.dumps(summary,indent=2))
np.savez_compressed(ROOT/'eom_matched_spectra.npz',frequency_hz=freqs,**spectra)
fig,ax=plt.subplots(2,2,figsize=(12,8),constrained_layout=True)
for label,ps in spectra.items():
    style={'lw':.9,'alpha':.8} if label in EOMS else {'lw':1.1,'alpha':.8,'ls':'--'}
    name=label.split('_20261207_')[-1].split('_')[0] if label in EOMS else label
    ax[0,0].loglog(freqs[1:],ps[1:],label=name,**style)
    ax[0,1].semilogy(freqs,ps,**style)
    ax[1,0].semilogy(freqs,ps,**style)
    ax[1,1].semilogy(freqs,ps,**style)
ax[0,0].set(xlim=(10,200000),xlabel='Frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]');ax[0,0].legend(fontsize=7)
ax[0,1].set(xlim=(49750,50250),xlabel='Frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]',title='No new narrow feature at stated 50 kHz')
ax[0,1].axvline(50000,color='k',lw=.7)
ax[1,0].set(xlim=(850,1200),xlabel='Frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]',title='~1.044 kHz line: compare existing baselines')
ax[1,1].set(xlim=(9000,9800),xlabel='Frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]',title='~9.43 kHz family: changes with time')
for aa in ax.flat:aa.grid(alpha=.3)
fig.suptitle('Matched 3.662 Hz bins; same 273 ms Hann windows and line-integral widths')
fig.savefig(ROOT/'eom_against_baseline_matched.png',dpi=160)
