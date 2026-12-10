"""Separate the heterodyne field, fractional beat amplitude and beat-frequency noise.

Use phase differences at the native sample rate, then low-pass each derived
quantity before downsampling for PSDs. No laser phase unwrapping after decimation.
"""
from pathlib import Path
import json

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

output_dir = Path(__file__).resolve().parent
source_dir = Path.home() / 'Downloads'
matched_file = next(source_dir.glob('ScopeCaptureMatchedSettings*202558*104297.npz'))
off_file = next(source_dir.glob('FreqLockOnly*234633*861003.npz'))
analysis_rate_hz = 3.84e6
segment_samples = 65536

def load_components(path):
    with np.load(path) as record:
        native_hz = float(record['sample_rate_hz'])
        i = record['i_adc_counts']
        z = np.empty(i.shape, dtype=np.complex64)
        z.real = i
        del i
        z.imag = record['q_adc_counts']
    amp = abs(z)
    amp_mean = np.mean(amp, dtype=np.float64)
    mean_power = np.mean(amp**2, dtype=np.float64)
    dphi = np.angle(z[1:] * z[:-1].conj())
    stats = dict(file=path.name, native_sample_rate_hz=native_hz, duration_s=len(z)/native_hz,
                 mean_amplitude_counts=float(amp_mean), amplitude_percentiles_1_99_counts=np.percentile(amp, [1, 99]).tolist(),
                 amplitude_min_counts=float(np.min(amp)), max_absolute_phase_step_rad=float(np.max(abs(dphi))),
                 signed_IplusjQ_frequency_mean_hz=float(np.mean(dphi,dtype=np.float64)*native_hz/(2*np.pi)),
                 fractional_amplitude_rms=float(np.std(amp,dtype=np.float64)/amp_mean),
                 coherent_power_fraction_at_reference=float(abs(np.mean(z,dtype=np.complex128))**2/mean_power))
    ratio = round(native_hz/analysis_rate_hz)
    assert abs(native_hz/ratio-analysis_rate_hz)<1
    # Remove FIR boundary transients. Identical time windows for all derived series.
    def decimate(x):
        return signal.resample_poly(x,1,ratio)[16:-16]
    freq_hz = decimate(dphi*(native_hz/(2*np.pi)))
    norm_z = decimate(z/np.sqrt(mean_power))
    unit_z = decimate(z/amp)
    frac_amp = decimate((amp-amp_mean)/amp_mean)
    return freq_hz, frac_amp[:len(freq_hz)], norm_z, unit_z, stats

def spectra(x, amplitude, z, unit_z):
    common = dict(fs=analysis_rate_hz,window='hann',nperseg=segment_samples,noverlap=segment_samples//2)
    f, sf = signal.welch(x,**common)
    _, sa = signal.welch(amplitude,**common)
    _, coherence = signal.coherence(amplitude,x,**common)
    # Preserve the coherent line by keeping the segment means of both fields.
    fz, sz = signal.welch(z, detrend=False, return_onesided=False,**common)
    _, su = signal.welch(unit_z,detrend=False, return_onesided=False,**common)
    return f,sf,sa,coherence,np.fft.fftshift(fz),np.fft.fftshift(sz),np.fft.fftshift(su)

def add_metrics(f, sf, sa, coherence, stats):
    df = f[1]-f[0]
    stats['welch_spacing_hz'] = df
    stats['welch_enbw_hz'] = 1.5*df
    stats['bands'] = []
    for lo,hi in [(1000,2000),(1000,10000),(1e4,1e5),(1e5,2e5),(2e5,3e5),(3e5,4e5),(4e5,1e6)]:
        mask = (f>=lo)&(f<hi)
        stats['bands'].append(dict(range_hz=[lo,hi],frequency_rms_hz=float(np.sqrt(np.sum(sf[mask])*df)),
            phase_rms_rad=float(np.sqrt(np.sum(sf[mask]/f[mask]**2)*df)),
            fractional_amplitude_rms=float(np.sqrt(np.sum(sa[mask])*df))))
    stats['features'] = []
    for lo,hi in [(330,365),(1000,1100),(1200,1900),(2.00e5,2.13e5),(2.48e5,2.51e5)]:
        selected = np.flatnonzero((f>=lo)&(f<hi))
        j = selected[np.argmax(sf[selected])]
        inner,outer = (175,1000) if hi<2000 else (3000,12000)
        baseline = (abs(f-f[j])>inner)&(abs(f-f[j])<outer)&(f>0)
        stats['features'].append(dict(search_hz=[lo,hi],peak_fm_bin_hz=float(f[j]),
            FM_above_local_median_db=float(10*np.log10(sf[j]/np.median(sf[baseline]))),
            AM_above_local_median_db=float(10*np.log10(sa[j]/np.median(sa[baseline]))),
            AM_FM_coherence=float(coherence[j])))

def db(v):
    return 10*np.log10(np.maximum(v,1e-30))

def smooth_display(f,val,points=420):
    # Bin-average powers solely to keep the broadband plot legible.
    edges=np.geomspace(100,1.2e6,points)
    bin_num=np.searchsorted(edges,f,side='right')-1
    keep=(bin_num>=0)&(bin_num<len(edges)-1)
    count=np.bincount(bin_num[keep],minlength=len(edges)-1)
    total=np.bincount(bin_num[keep],weights=val[keep],minlength=len(edges)-1)
    cen=np.sqrt(edges[:-1]*edges[1:])
    return cen[count>0],(total[count>0]/count[count>0])

data={}
for label, path in [('Matched',matched_file),('Frequency only',off_file)]:
    nu,a,z,unit,stats=load_components(path)
    f,sf,sa,coh,fz,sz,su=spectra(nu,a,z,unit)
    add_metrics(f,sf,sa,coh,stats)
    data[label]=(sf,sa,sz,su,stats)
    if label=='Matched':
        nu_match=nu.copy(); coh_match=coh.copy()
        field_match=z.copy(); field_pm=unit.copy()
    del z,unit,nu,a

palette = ['#226987','#b76127']
fig,axs=plt.subplots(2,2,figsize=(11.5,7.2),layout='constrained')
for (label,(sf,sa,sz,su,stats)),c in zip(data.items(),palette):
    xd,yd=smooth_display(f,sf); axs[0,0].semilogx(xd,db(yd),color=c,label=label)
    xd,yd=smooth_display(f,sa);axs[1,0].semilogx(xd,db(yd),color=c)
    mask=(f>=180e3)&(f<=275e3)
    axs[0,1].plot(f[mask]/1e3,db(sf[mask]),color=c,lw=.9,label=label)
    mask=(f>=0)&(f<=3000)
    axs[1,1].plot(f[mask]/1000,db(sf[mask]),color=c,label=label)
axs[0,0].set(title='Frequency fluctuations',xlabel='Fourier frequency (Hz)',ylabel='Frequency PSD (dB re 1 Hz²/Hz)')
axs[1,0].set(title='Fractional beat amplitude',xlabel='Fourier frequency (Hz)',ylabel='Fractional-amplitude PSD (dB/Hz)')
axs[0,1].set(title='206.8 kHz feature and 250 kHz line',xlabel='Fourier frequency (kHz)',ylabel='Frequency PSD (dB re 1 Hz²/Hz)')
axs[1,1].set(title='Low-frequency modulation',xlabel='Fourier frequency (kHz)',ylabel='Frequency PSD (dB re 1 Hz²/Hz)')
axs[0,0].legend()
for ax in axs.flat: ax.grid(alpha=.24);ax.spines[['right','top']].set_visible(False)
fig.savefig(output_dir/'frequency_amplitude_psd.png',dpi=155)
plt.close(fig)

fig,axs=plt.subplots(2,2,figsize=(11.5,7.2),layout='constrained')
sf,sa,sz,su,stats=data['Matched']
mask=abs(fz)<.5e6
axs[0,0].plot(fz[mask]/1e3,db(data['Frequency only'][2][mask]),label='Frequency only',c=palette[1],lw=.8)
axs[0,0].plot(fz[mask]/1e3,db(sz[mask]),label='Matched',c=palette[0],lw=.8)
axs[0,0].set(title='Beat spectrum around the digital reference',xlabel='Signed baseband frequency (kHz)',ylabel='Beat power / total (dB/Hz)')
axs[0,0].legend()
# Matched-only full-record Hann periodogram resolves lines at ~7.3 Hz intervals.
for measure,label,c,ls in [(field_match,'Measured beat',palette[0],'-'),(field_pm,'Constant amplitude',palette[1],'--')]:
    fq,sq=signal.periodogram(measure,analysis_rate_hz,window='hann',detrend=False,return_onesided=False)
    fq,sq=np.fft.fftshift(fq),np.fft.fftshift(sq); mask=abs(fq)<2500
    axs[0,1].plot(fq[mask]/1000,db(sq[mask]),label=label,lw=1,c=c,ls=ls)
axs[0,1].set(title='Matched beat after removing AM',xlabel='Signed baseband frequency (kHz)',ylabel='Beat power / total (dB/Hz)',ylim=(-85,-12))
axs[0,1].legend()
for (label,(sf,sa,sz,su,stats)),c in zip(data.items(),palette):
    xd,yd=smooth_display(f[1:],sf[1:]/f[1:]**2);axs[1,0].loglog(xd,yd,color=c,label=label)
axs[1,0].set(title='Unwrapped-phase noise above DC',xlabel='Fourier frequency (Hz)',ylabel='Phase PSD (rad²/Hz)')
ff,tt,P=signal.spectrogram(nu_match,analysis_rate_hz,window='hann',nperseg=16384,noverlap=0)
mask=(ff>=199e3)&(ff<215e3)
ax=axs[1,1]; im=ax.pcolormesh(tt*1e3,ff[mask]/1e3,db(P[mask]),cmap='viridis',vmin=32,vmax=62,shading='nearest',rasterized=True)
ax.set(title='Matched FM near 207 kHz',xlabel='Time (ms)',ylabel='Fourier frequency (kHz)')
fig.colorbar(im,ax=ax,label='dB re 1 Hz²/Hz')
for ax in axs.flat[:3]: ax.grid(alpha=.24);ax.spines[['right','top']].set_visible(False)
fig.savefig(output_dir/'field_phase_psd.png',dpi=155)
plt.close(fig)
pks=ff[mask][np.argmax(P[mask],axis=0)]
data['Matched'][4]['spectrogram_peak_check'] = dict(band_hz=[199000,215000], window_ms=16384/analysis_rate_hz*1000,
    windows=len(tt), min_peak_hz=float(pks.min()), max_peak_hz=float(pks.max()))
(output_dir/'metrics.json').write_text(json.dumps({k:v[-1] for k,v in data.items()},indent=2)+'\n')
