"""Actuator FM calibration from I/Q; no feedback or hardware modifications.

Phase increments are extracted BEFORE any software time averaging. A constant
complex rotation of the adjacent-sample product moves the mean beat away from
its angle branch cut. This helps noisy off-center D2 data but cannot repair
information already aliased or removed by hardware boxcar averaging.

Sinusoidal amplitudes are peak quantities. Drive voltage is interpreted at the
plane documented by the user, not inferred from generator display or amplifier
nominal gain. Without a recorded drive, absolute transfer phase is unknown.
"""
from pathlib import Path
import json, hashlib
import numpy as np
from scipy import signal, optimize
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
INPUT = Path('/home/levlabcukomen/Downloads')
FILES = [
 ('FastPiezoMod_ch0_D2_20261206_234951_394946',500.,.05),
 ('FastPiezoMod_ch0_D4_20261206_235107_700831',500.,.05),
 ('EOMMod_ch0_D5_20261207_000009_022372',50000.,.25),
 ('EOMMod_ch0_D5_20261207_000149_247587',50000.,.25),
 ('EOMMod_ch0_D5_20261207_000308_201607',50000.,.25)]

def fit_tone(t, y, frequency_hz, polynomial_order=1):
    # Rescale time for well-conditioned nuisance polynomial fits.
    u=(t-t.mean())/(t[-1]-t[0])
    angle=2*np.pi*frequency_hz*t
    matrix=np.column_stack([u**k for k in range(polynomial_order+1)] +
                           [np.cos(angle),np.sin(angle)])
    coef=np.linalg.lstsq(matrix,y,rcond=None)[0]
    residual=y-matrix@coef
    complex_amplitude=coef[-2]-1j*coef[-1]
    return complex_amplitude,float(np.mean(residual**2)),matrix@coef

def analyze(stem, nominal_hz, drive_peak_V):
    path=INPUT/(stem+'.npz')
    with np.load(path) as d:
        z=d['i_adc_counts']+1j*d['q_adc_counts']; fs=float(d['sample_rate_hz'])
        meta=json.loads(str(d['metadata_json']))
    amp=np.abs(z)
    product=z[1:]*np.conj(z[:-1])
    center_hz=float(np.angle(np.sum(product,dtype=np.complex128))*fs/(2*np.pi))
    phase_increment_rad=np.angle(product*np.exp(-2j*np.pi*center_hz/fs)).astype(float)
    frequency_hz=center_hz+phase_increment_rad*fs/(2*np.pi)
    # 20 kS/s for piezo and 480 kS/s for EOM retain the injected response.
    step=round(fs/(480000 if nominal_hz>1000 else 20000))
    n=len(frequency_hz)//step
    f_small=frequency_hz[:n*step].reshape(n,step).mean(axis=1)
    sample_rate_small_hz=fs/step
    t=(np.arange(n)+.5)/sample_rate_small_hz
    # Phase at interval centers from the SAME phase increments, then independently
    # fit phase with quadratic drift. Differentiation/phase fitting weight noise
    # differently; agreement is a useful calibration check.
    phi=np.cumsum(phase_increment_rad)
    phi_small=phi[(np.arange(n)*step+step//2).astype(int)]
    test_f=np.linspace(nominal_hz-5,nominal_hz+5,101)
    objective=np.array([fit_tone(t,f_small,ff)[1] for ff in test_f])
    kk=int(np.argmin(objective))
    bounds=(test_f[max(0,kk-1)],test_f[min(len(test_f)-1,kk+1)])
    optimized=optimize.minimize_scalar(lambda ff: fit_tone(t,f_small,ff)[1],bounds=bounds,method='bounded')
    drive_hz=float(optimized.x)
    correction=float(np.sinc(drive_hz/sample_rate_small_hz))
    complex_f, _, fitted_f=fit_tone(t,f_small,drive_hz)
    complex_f/=correction
    complex_phi, _, _=fit_tone(t,phi_small,drive_hz,2)
    n_segments=6 if nominal_hz<1000 else 20
    block_amplitudes=[];block_complex=[];block_phase=[]
    for idx in np.array_split(np.arange(n),n_segments):
        ac,_,_=fit_tone(t[idx],f_small[idx],drive_hz)
        ap,_,_=fit_tone(t[idx],phi_small[idx],drive_hz,2)
        block_complex.append(ac/correction)
        block_amplitudes.append(abs(ac/correction))
        block_phase.append(abs(ap)*drive_hz)
    nominal_complex,_,_=fit_tone(t,f_small,nominal_hz)
    local_sem=np.std(block_complex,ddof=1)/np.sqrt(n_segments)
    freq,psd=signal.welch(f_small,sample_rate_small_hz,nperseg=min(n,262144))
    qamp=np.percentile(amp,[0,.01,.1,1,50,99,100])
    lowamp=amp<.1*np.median(amp)
    raw_increment=np.angle(product)
    result=dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),notes=(INPUT/(stem+'.txt')).read_text().strip(),
       sample_rate_hz=fs,duration_s=len(z)/fs,drive_frequency_nominal_hz=nominal_hz,drive_peak_V=drive_peak_V,
       drive_voltage_basis='generator display; delivered voltage unverified; 2x displayed is also possible into high impedance',
       conditional_gain_Hz_per_V_if_delivered_equals_display=abs(complex_f)/drive_peak_V,
       conditional_gain_Hz_per_V_if_delivered_is_twice_display=abs(complex_f)/(2*drive_peak_V),
       refined_frequency_hz=drive_hz,mean_center_hz=center_hz,
       frequency_fit_peak_hz=abs(complex_f),frequency_fit_gain_Hz_per_V=abs(complex_f)/drive_peak_V,
       phase_fit_peak_hz=abs(complex_phi)*drive_hz,phase_fit_gain_Hz_per_V=abs(complex_phi)*drive_hz/drive_peak_V,
       nominal_frequency_fit_peak_hz=abs(nominal_complex)/np.sinc(nominal_hz/sample_rate_small_hz),
       segment_frequency_peak_hz=block_amplitudes,segment_phase_peak_hz=block_phase,
       segment_frequency_peak_mean_hz=float(np.mean(block_amplitudes)),
       segment_frequency_peak_std_hz=float(np.std(block_amplitudes,ddof=1)),
       coherent_complex_sem_hz=float(local_sem),coherent_snr=float(abs(complex_f)/local_sem),
       amplitude_quantile_probabilities_percent=[0,.01,.1,1,50,99,100],amplitude_quantiles_counts=qamp.tolist(),
       low_amplitude_fraction=float(np.mean(lowamp)),
       raw_large_phase_step_fraction=float(np.mean(abs(raw_increment)>.8*np.pi)),
       recentered_large_phase_step_fraction=float(np.mean(abs(phase_increment_rad)>.8*np.pi)),
       frequency_quantiles_hz=np.percentile(f_small,[0,1,50,99,100]).tolist(),
       settings_unchanged=not meta['settings_changed'],metadata=meta)
    if nominal_hz<1000:
        result['quality']='usable D2 magnitude; off-center, noisy amplitude, check against recentered repeat' if 'D2' in stem else 'invalid absolute calibration: hardware averaging/aliasing/fades'
    else:
        result['quality']='no resolved nominal 50 kHz drive line; fitting noise must not be reported as actuator gain'
    fig,ax=plt.subplots(2,2,figsize=(12,8),constrained_layout=True)
    stride=max(1,len(z)//30000)
    ax[0,0].plot(np.arange(0,len(z),stride)/fs,amp[::stride],lw=.45)
    ax[0,0].set(xlabel='Time [s]',ylabel='I/Q amplitude [ADC counts]')
    ax[0,1].plot(t,f_small/1e6,lw=.5,label='Frequency increments, then averaged')
    ax[0,1].plot(t,fitted_f/1e6,lw=.9,label='Linear drift + fitted tone')
    ax[0,1].set(xlabel='Time [s]',ylabel='Residual frequency [MHz]');ax[0,1].legend(fontsize=7)
    ax[1,0].loglog(freq[1:],psd[1:],lw=.7)
    ax[1,0].axvline(nominal_hz,color='r',ls='--',lw=.8,label='Stated drive')
    ax[1,0].set(xlabel='Fourier frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]');ax[1,0].legend(fontsize=7)
    mask=(freq>nominal_hz-200 if nominal_hz<1000 else freq>49500)&(freq<nominal_hz+200 if nominal_hz<1000 else freq<50500)
    ax[1,1].semilogy(freq[mask],psd[mask],lw=.8)
    ax[1,1].axvline(nominal_hz,color='r',ls='--',lw=.8)
    ax[1,1].set(xlabel='Fourier frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]')
    for aa in ax.flat:aa.grid(alpha=.3)
    fig.suptitle(stem+'\n'+result['quality'],fontsize=10)
    fig.savefig(ROOT/(stem+'.png'),dpi=150);plt.close(fig)
    np.savez_compressed(ROOT/(stem+'_reduced.npz'),time_s=t,frequency_hz=f_small,frequency_axis_hz=freq,frequency_psd_Hz2_per_Hz=psd)
    return result

if __name__=='__main__':
    results=[]
    for args in FILES:
        r=analyze(*args);results.append(r)
        print(r['file'],{k:r[k] for k in ('frequency_fit_gain_Hz_per_V','phase_fit_gain_Hz_per_V','segment_frequency_peak_std_hz','coherent_snr')},flush=True)
    (ROOT/'actuator_results.json').write_text(json.dumps(results,indent=2))
