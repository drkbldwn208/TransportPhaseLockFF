"""Finite-record beat spectra and frequency noise from the December 6 I/Q files.

Only analysis files are written. No FPGA files or source captures are changed.
Widths describe the measured beat over the stated observation time; they are
not an inferred intrinsic Lorentzian linewidth. A narrow reference is assumed
when interpreting the beat as laser noise. Phase increments are taken before
software averaging. Recentring avoids an arbitrary +/-pi branch at a large IF.
It cannot repair hardware aliasing or a vanishing I/Q amplitude.
"""
from pathlib import Path
import os
os.environ.setdefault('MPLCONFIGDIR', '/tmp/laser_characterization_mpl')
import json
import hashlib
import zipfile
import numpy as np
from scipy import signal, ndimage
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'linewidth'
OUT.mkdir(exist_ok=True)
SOURCE = Path('/home/levlabcukomen/Downloads')
FILES = [
    ('frequency_lock_234303', 'Unconfirmed 352775.crdownload', 'FreqLockOnly_ch0_D5_20261206_234303_132194.txt'),
    ('frequency_lock_234521', 'FreqLockOnly_ch0_D5_20261206_234521_965829.npz', None),
    ('frequency_lock_234633', 'FreqLockOnly_ch0_D5_20261206_234633_861003.npz', None),
    ('free_D4', 'Unconfirmed 348718.crdownload', 'FreeRunning_ch0_D4_20261206_235228_713288.txt'),
    ('free_D3', 'FreeRunning_ch0_D3_20261206_235410_605645.npz', None),
    ('unlabelled', 'capture_ch0_20261206_233919_224284.npz', None),
]


def spectral_widths(frequency_hz, density):
    df = frequency_hz[1] - frequency_hz[0]
    probability = np.maximum(density, 0) / np.sum(np.maximum(density, 0))
    cumulative = np.cumsum(probability)
    quantiles = np.interp([.05, .25, .5, .75, .95], cumulative, frequency_hz)
    # Smooth only for a reproducible half-height measurement, not for PSD areas.
    smooth = ndimage.gaussian_filter1d(density, 10000 / df)
    peak = int(np.argmax(smooth))
    half = smooth[peak] / 2
    lo = hi = peak
    while lo > 0 and smooth[lo - 1] >= half:
        lo -= 1
    while hi < len(smooth) - 1 and smooth[hi + 1] >= half:
        hi += 1
    if lo > 0:
        lower = frequency_hz[lo-1] + df*(half-smooth[lo-1])/(smooth[lo]-smooth[lo-1])
    else:
        lower = frequency_hz[lo]
    if hi < len(smooth)-1:
        upper = frequency_hz[hi] + df*(half-smooth[hi])/(smooth[hi+1]-smooth[hi])
    else:
        upper = frequency_hz[hi]
    above = frequency_hz[smooth >= half]
    return dict(main_peak_fwhm_hz=float(upper-lower),
                outer_half_height_span_hz=float(above[-1]-above[0]),
                central_50_percent_width_hz=float(quantiles[3]-quantiles[1]),
                central_90_percent_width_hz=float(quantiles[4]-quantiles[0]),
                spectral_median_hz=float(quantiles[2]), peak_hz=float(frequency_hz[peak]),
                smoothing_sigma_hz=10000.)


def analyze(label, filename, notes_filename):
    path = SOURCE / filename
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None, f'Corrupt archive: {path}'
    with np.load(path) as data:
        z = data['i_adc_counts'] + 1j*data['q_adc_counts']
        fs = float(data['sample_rate_hz'])
        metadata = json.loads(str(data['metadata_json']))
    notes_path = SOURCE / notes_filename if notes_filename else path.with_suffix('.txt')
    amplitude = np.abs(z)
    adjacent = z[1:] * z[:-1].conj()
    center = float(np.angle(np.sum(adjacent, dtype=np.complex128)) * fs/(2*np.pi))
    phase_step = np.angle(adjacent*np.exp(-2j*np.pi*center/fs)).astype(np.float64)
    instantaneous_frequency = center + phase_step * fs/(2*np.pi)
    # Field spectra: each FFT is 8.533 ms (117.1875 Hz bin spacing), at all D.
    nperseg = round(fs/7.68e6)*65536
    rotated = z * np.exp(-2j*np.pi*center/fs*np.arange(len(z)))
    frequency, spectrum = signal.welch(rotated, fs, window='hann', nperseg=nperseg,
                                      detrend=False, return_onesided=False)
    order = np.argsort(frequency)
    frequency, spectrum = frequency[order], spectrum[order]
    # Unit magnitude field is a diagnostic; at low SNR it enhances phase noise.
    phase_field = rotated / np.maximum(amplitude, np.finfo(float).tiny)
    _, phase_spectrum = signal.welch(phase_field, fs, window='hann', nperseg=nperseg,
                                    detrend=False, return_onesided=False)
    phase_spectrum = phase_spectrum[order]
    df = frequency[1]-frequency[0]
    spectrum_area = np.sum(spectrum)*df
    assert abs(spectrum_area/np.mean(abs(z)**2)-1) < .03
    assert abs(np.sum(phase_spectrum)*df-1) < .03
    spectrum /= spectrum_area
    phase_spectrum /= np.sum(phase_spectrum)*df
    # Undo JUST the monitor's known boxcar droop where non-singular. This does
    # not invert the preceding FIR, reject aliases, or remove detector noise.
    d = int(metadata['decimation_log2'])
    physical_residual = frequency+center
    monitor_response = np.sinc(physical_residual/fs)/np.sinc(physical_residual/245.76e6)
    deembedded = spectrum / np.maximum(abs(monitor_response)**2, .05)
    deembedded /= np.sum(deembedded)*df
    width = spectral_widths(frequency, spectrum)
    phase_width = spectral_widths(frequency, phase_spectrum)
    deembedded_width = spectral_widths(frequency, deembedded)
    # Equal observation-time subrecords for free/locked comparisons (~0.25 s).
    chunk = round(.25*fs)
    subrecord_widths = []
    for start in range(0, len(z)-chunk+1, chunk):
        _, p = signal.welch(rotated[start:start+chunk], fs, window='hann',
                            nperseg=nperseg, detrend=False, return_onesided=False)
        subrecord_widths.append(spectral_widths(frequency, p[order]))
    # Frequency estimated over 1.04 us and 10.4 us, before temporal reduction.
    step = round(fs/960000)
    n = len(instantaneous_frequency)//step
    f_small = instantaneous_frequency[:n*step].reshape(n, step).mean(axis=1)
    small_fs = fs/step
    t = (np.arange(n)+.5)/small_fs
    smooth_frequency = ndimage.uniform_filter1d(f_small, size=10)
    nu_axis, nu_psd = signal.welch(f_small, small_fs, nperseg=65536, detrend='constant')
    # Instrumental phase noise at high Fourier frequency is not subtracted.
    band_stats = {}
    for lo, hi in [(10, 1000), (1000, 10000), (3000, 10000), (10000, 100000), (100000, 400000)]:
        take = (nu_axis >= lo) & (nu_axis <= hi)
        band_stats[f'{lo:g}_{hi:g}_Hz'] = float(np.sqrt(np.trapz(nu_psd[take], nu_axis[take])))
    result = dict(label=label, file=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  archive_crc_verified=True, metadata=metadata, notes=notes_path.read_text().strip(),
                  duration_s=len(z)/fs, center_hz=center, amplitude_percentiles=[0,.1,1,50,99],
                  amplitude_counts=np.percentile(amplitude,[0,.1,1,50,99]).tolist(),
                  below_10percent_median_amplitude_fraction=float(np.mean(amplitude < .1*np.median(amplitude))),
                  large_recentered_phase_step_fraction=float(np.mean(abs(phase_step)>.8*np.pi)),
                  field_spectrum_widths=width, phase_only_spectrum_widths=phase_width,
                  monitor_boxcar_deembedded_widths=deembedded_width,
                  common_250ms_widths=subrecord_widths,
                  frequency_1us_rms_hz=float(np.std(f_small)),
                  frequency_10us_rms_hz=float(np.std(smooth_frequency)),
                  frequency_10us_percentiles=[.5,1,5,50,95,99,99.5],
                  frequency_10us_quantiles_hz=np.percentile(smooth_frequency,[.5,1,5,50,95,99,99.5]).tolist(),
                  band_rms_hz=band_stats, frequency_psd_bin_hz=float(nu_axis[1]),
                  spectrum_fft_duration_s=nperseg/fs, spectrum_bin_hz=df)
    if label == 'free_D4':
        result['interpretation'] = 'Exclude from actuator/linewidth claims: strong aliasing, monitor averaging loss, and deep fades.'
    elif label == 'free_D3':
        result['interpretation'] = ('Approximate main-peak width is usable; weak signal and a broad pedestal prevent interpreting the 90-percent occupied bandwidth as laser linewidth. '
                                    'Full-span boxcar deembedding is ambiguous after recentering; use only its main-peak FWHM as a local robustness check. '
                                    'Frequency-noise PSD includes detector noise. Independent 3 MHz complex filtering changes 10 us frequency RMS by less than 0.1 percent.')
    elif label == 'unlabelled':
        result['interpretation'] = 'Operating state not supplied; no free/locked attribution.'
    else:
        result['interpretation'] = 'Finite-record frequency-lock beat width; reference assumed narrow. No intrinsic Lorentzian linewidth or phase-lock claim.'
    # Tone-coherent mean is not a good carrier-fraction metric with an unknown
    # slow detuning; we intentionally avoid reporting one number from mean(z).
    np.savez_compressed(OUT/(label+'_analysis.npz'),
                        time_s=t, frequency_hz=f_small,
                        frequency_10us_hz=smooth_frequency,
                        field_frequency_hz=frequency, field_density_per_hz=spectrum,
                        phase_field_density_per_hz=phase_spectrum,
                        deembedded_field_density_per_hz=deembedded,
                        noise_frequency_hz=nu_axis, frequency_noise_psd_hz2_per_hz=nu_psd)
    print(label, {k: result[k] for k in ('center_hz','frequency_10us_rms_hz','field_spectrum_widths')}, flush=True)
    return result


def make_plots(results):
    plt.rcParams.update({'font.size':10, 'axes.grid':True, 'grid.alpha':.25})
    selected = ['free_D3', 'frequency_lock_234303', 'frequency_lock_234521', 'frequency_lock_234633']
    colors = ['#333333', '#e69722', '#ad567b', '#007f99']
    fig, axes = plt.subplots(2, 2, figsize=(13,8), constrained_layout=True)
    fig2, ax2 = plt.subplots(3,1,figsize=(12,9),constrained_layout=True)
    lookup = {r['label']:r for r in results}
    for label, color in zip(selected, colors):
        r = lookup[label]
        with np.load(OUT/(label+'_analysis.npz')) as data:
            f = data['field_frequency_hz']
            density = data['field_density_per_hz']
            median = r['field_spectrum_widths']['spectral_median_hz']
            smooth = ndimage.gaussian_filter1d(density, 10000/(f[1]-f[0]))
            display = label.replace('frequency_lock_', 'Freq lock ').replace('free_D3','Free running D3')
            axes[0,0].plot((f-median)/1e6, smooth*1e6, color=color, label=display)
            axes[0,1].plot((f-median)/1e6, 10*np.log10(np.maximum(smooth,1e-20)), color=color)
            p = data['frequency_noise_psd_hz2_per_hz']; ff=data['noise_frequency_hz']
            axes[1,0].loglog(ff[1:],p[1:],color=color,lw=.8)
            axes[1,1].plot((f-median)/1e6,np.cumsum(density)*(f[1]-f[0]),color=color)
            if label != 'frequency_lock_234521':
                index = ['free_D3','frequency_lock_234303','frequency_lock_234633'].index(label)
                t=data['time_s'];nu=data['frequency_10us_hz']
                # Plot a mean/envelope per ~0.1 ms display bin, not sparse raw
                # samples which could hide bursts between the plotted points.
                nbin=100; count=len(nu)//nbin
                block=nu[:count*nbin].reshape(count,nbin)
                tt=t[:count*nbin].reshape(count,nbin).mean(axis=1)
                ax2[index].fill_between(tt*1e3,block.min(axis=1)/1e6,block.max(axis=1)/1e6,color=color,alpha=.35)
                ax2[index].plot(tt*1e3,block.mean(axis=1)/1e6,color=color,lw=.6)
                ax2[index].set(title=display+f'; 10.4 us frequency averaging, RMS {r["frequency_10us_rms_hz"]/1e3:.0f} kHz',ylabel='Residual frequency [MHz]',xlabel='Time [ms]')
    axes[0,0].set(xlim=(-2,2),xlabel='Offset from each spectral median [MHz]',ylabel='Normalized beat density [1/MHz]')
    axes[0,0].legend(fontsize=8)
    axes[0,1].set(xlim=(-4,4),xlabel='Offset from each spectral median [MHz]',ylabel='Beat density [dB relative to 1/Hz]')
    axes[1,0].set(xlim=(20,400000),xlabel='Fourier frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]',title='Free D3 has lower SNR; high-frequency floor includes detector noise')
    axes[1,1].set(xlim=(-3,3),xlabel='Offset from each spectral median [MHz]',ylabel='Cumulative spectral power',title='Free D3 broad pedestal makes 90% width unsuitable')
    fig.suptitle('Measured finite-record beat widths; no Lorentzian or intrinsic-linewidth assumption')
    fig.savefig(OUT/'free_vs_frequency_lock.png',dpi=170);plt.close(fig)
    fig2.savefig(OUT/'frequency_time_series.png',dpi=170);plt.close(fig2)
    # Is the alleged 50 kHz EOM calibration tone distinguishable from baseline?
    fig, ax=plt.subplots(figsize=(11,5),constrained_layout=True)
    for label in ['frequency_lock_234633']:
        with np.load(OUT/(label+'_analysis.npz')) as d:
            ax.semilogy(d['noise_frequency_hz'],d['frequency_noise_psd_hz2_per_hz'],label='Frequency lock only',lw=.8)
    for stem in ['000009_022372','000149_247587','000308_201607']:
        path=ROOT/'actuators'/f'EOMMod_ch0_D5_20261207_{stem}_reduced.npz'
        if path.exists():
            with np.load(path) as d:
                ax.semilogy(d['frequency_axis_hz'],d['frequency_psd_Hz2_per_Hz'],label='EOM-labelled '+stem[:6],alpha=.65,lw=.7)
    ax.axvline(50000,color='k',ls='--',lw=1,label='Stated drive: 50 kHz')
    ax.set(xlim=(48000,52000),ylim=(1e2,1e7),xlabel='Fourier frequency [Hz]',ylabel='Frequency-noise PSD [Hz²/Hz]',title='Drive calibration check: nearby spurs are also present without EOM drive')
    ax.legend(fontsize=8);fig.savefig(OUT/'eom_tone_vs_baseline.png',dpi=170);plt.close(fig)


if __name__ == '__main__':
    all_results=[analyze(*args) for args in FILES]
    (OUT/'linewidth_results.json').write_text(json.dumps(all_results,indent=2))
    make_plots(all_results)
