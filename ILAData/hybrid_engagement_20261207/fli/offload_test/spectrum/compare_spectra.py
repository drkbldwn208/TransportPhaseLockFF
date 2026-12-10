"""Compare the complex beat and its AM and unwrapped phase across piezo offload gains."""
import csv
from pathlib import Path
import json

import numpy as np
from scipy import signal
import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent
captures = [('Off', 'no p', '#4d555e'), ('Intermediate', 'intermediate p', '#007d78'),
            ('High', 'high p', '#bd562c')]
bands_khz = [(1, 10), (2, 8), (6, 7), (88, 100), (93, 95), (10, 100), (100, 500), (180, 230), (200, 300),
             (180, 300), (300, 500), (500, 1000)]
shot_rows, band_rows = [], []
fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.4), layout='constrained')


def save_csv(name, rows):
    with (here/name).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def band_average(f_hz, values, edges):
    indices = np.searchsorted(f_hz, edges)
    enough = np.diff(indices) > 0
    # Both linear and logarithmic bins use the arithmetic mean of the original power.
    cumulative = np.r_[0., np.cumsum(values, dtype=np.float64)]
    return ((edges[1:] + edges[:-1])[enough]/2,
            np.diff(cumulative[indices])[enough]/np.diff(indices)[enough])


for label, prefix, color in captures:
    path, = (Path.home()/'Downloads').glob(prefix+' gain_ch0_D2*.npz')
    with np.load(path) as data:
        z = data['i_adc_counts'].astype(np.complex64)
        z.imag = data['q_adc_counts']
        fs = float(data['sample_rate_hz'])
        metadata = json.loads(str(data['metadata_json']))
    magnitude = np.abs(z)
    power = np.mean(magnitude**2, dtype=np.float64)
    mean_z = np.mean(z, dtype=np.complex128)
    fraction = abs(mean_z)**2/power
    # RF field PSD in units of fraction of the total beat power per hertz.
    # Remove coherent phasor for pedestal only. Add its separately estimated power
    # to all bandwidth/total-power metrics and show it separately in the figure.
    z_ped = (z-mean_z)/np.sqrt(power)
    nfft = 262144
    rf_f_raw, rf_psd = signal.welch(z_ped.astype(np.complex64), fs=fs, nperseg=nfft,
                                     detrend=False, return_onesided=False)
    rf_f_hz, rf_psd = np.fft.fftshift(rf_f_raw), np.fft.fftshift(rf_psd).astype(float)
    rf_df_hz = fs/nfft
    absolute_f_order = np.argsort(abs(rf_f_hz))
    sorted_f_hz = np.abs(rf_f_hz[absolute_f_order])
    pedestal_fraction = rf_psd.sum()*rf_df_hz
    cdf = np.cumsum(rf_psd[absolute_f_order])*rf_df_hz
    cdf /= cdf[-1]

    def width_khz(probability, include_carrier):
        p = (probability-fraction)/(1-fraction) if include_carrier else probability
        return 0 if p <= 0 else 2*sorted_f_hz[np.searchsorted(cdf, p)]/1000

    # The normalized field retains all phase modulation, including complete turns.
    unit_z = z/np.maximum(magnitude, np.finfo('f').tiny)
    unit_z -= np.mean(unit_z, dtype=np.complex128)
    _, phaseonly_psd = signal.welch(unit_z, fs=fs, nperseg=nfft, detrend=False,
                                   return_onesided=False)
    phaseonly_psd = np.fft.fftshift(phaseonly_psd)
    # Match AM-only field sideband normalization to the full field.
    fractional_am = (magnitude-magnitude.mean(dtype=np.float64))/np.sqrt(power)
    am_f_hz, am_psd = signal.welch(fractional_am.astype('f'), fs=fs, nperseg=nfft, detrend=False)
    am_df_hz = am_f_hz[1]
    row = dict(label=label, capture=path.name, samples=len(z), duration_s=len(z)/fs,
               coherent_at_reference_frac=fraction, normalized_carrier_plus_pedestal=fraction+pedestal_fraction,
               width50_total_khz=width_khz(.5,True), width90_total_khz=width_khz(.9,True),
               width50_pedestal_khz=width_khz(.5,False), width90_pedestal_khz=width_khz(.9,False),
               amplitude_rel_rms=magnitude.std(dtype=np.float64)/magnitude.mean(dtype=np.float64),
               settings_unchanged=not metadata['settings_changed'])
    idx = len(rf_f_hz)//2
    rf_fold_f = rf_f_hz[idx+1:]
    rf_fold_s = (rf_psd[idx+1:]+rf_psd[1:idx][::-1])/2
    phase_fold_s = (phaseonly_psd[idx+1:]+phaseonly_psd[1:idx][::-1])/2
    x, y = band_average(rf_fold_f,rf_fold_s,np.arange(150e3,350.1e3,5000))
    row['peak_150_350_khz_5khz_bins'] = x[np.argmax(y)]/1000
    for target_lo, target_hi in [(1,10), (180,230), (200,300), (180,300), (500,1000)]:
        in_band = (rf_fold_f>=target_lo*1e3)&(rf_fold_f<target_hi*1e3)
        am_band = (am_f_hz>=target_lo*1e3)&(am_f_hz<target_hi*1e3)
        row[f'rf_frac_{target_lo}_{target_hi}khz'] = 2*rf_fold_s[in_band].sum()*rf_df_hz
        row[f'unit_phasefield_frac_{target_lo}_{target_hi}khz'] = 2*phase_fold_s[in_band].sum()*rf_df_hz
        row[f'am_only_frac_{target_lo}_{target_hi}khz'] = am_psd[am_band].sum()*am_df_hz
    for low_khz, high_khz in [(0.5, 2), (2,10), (45,80), (80,110), (160,195), (200,220)]:
        ix = np.flatnonzero((rf_fold_f >= low_khz*1000)&(rf_fold_f < high_khz*1000))
        j = ix[np.argmax(rf_fold_s[ix])]
        row[f'peak_{low_khz}_{high_khz}_khz'] = rf_fold_f[j]/1000
        row[f'peak_{low_khz}_{high_khz}_dBperHz'] = 10*np.log10(rf_fold_s[j])
    for lo, hi in [(88,100),(93,95),(6,7)]:
        ij = (rf_fold_f>=lo*1000)&(rf_fold_f<hi*1000)
        row[f'rf_frac_{lo}_{hi}khz'] = 2*rf_fold_s[ij].sum()*rf_df_hz
    print(label, row, flush=True)
    shot_rows.append(row)

    # Use the difference of adjacent angles to retain physical phase windings;
    # resample_poly antialiases frequency before PSD estimation.
    phase_step_rad = np.angle(z[1:]*z[:-1].conj())
    fm_hz = phase_step_rad*fs/(2*np.pi)
    fm_hz -= fm_hz.mean(dtype=np.float64)
    effective_fs_hz = fs/16
    fm_hz = signal.resample_poly(fm_hz,1,16)[32:-32]
    f_hz, s_nu = signal.welch(fm_hz, fs=effective_fs_hz, nperseg=65536)
    df_hz = f_hz[1]
    f_hz, s_nu = f_hz[1:], s_nu[1:]
    s_phi = s_nu / (f_hz*np.sinc(f_hz/fs))**2
    for lo, hi in bands_khz:
        use = (f_hz>=lo*1000)&(f_hz<hi*1000)
        band_rows.append(dict(label=label, low_khz=lo, high_khz=hi,
                              rms_unwrapped_phase_rad=np.sqrt(s_phi[use].sum()*df_hz),
                              rms_frequency_hz=np.sqrt(s_nu[use].sum()*df_hz)))
    print([(r['low_khz'],r['high_khz'],round(r['rms_unwrapped_phase_rad'],3))
           for r in band_rows if r['label']==label],flush=True)
    # Plot two-sided pedestal and its high-frequency shoulder without hiding the carrier.
    edges = np.linspace(-500e3,500e3,251)
    x,y = band_average(rf_f_hz,rf_psd,edges)
    axes[0,0].plot(x/1e3,10*np.log10(y),color=color,label=label)
    x,y = band_average(rf_fold_f,rf_fold_s,np.arange(10e3,550.1e3,5e3))
    axes[0,1].plot(x/1e3,10*np.log10(y),color=color,label=f'{label} ({fraction:.0%} coherent)')
    x,y = band_average(f_hz,s_phi,np.geomspace(500,9e5,145))
    axes[1,0].loglog(x/1e3,np.sqrt(y),color=color)
    am_x,am_y = band_average(am_f_hz,am_psd,np.arange(10e3,550.1e3,10e3))
    x,y = band_average(rf_fold_f, 2*phase_fold_s,np.arange(10e3,550.1e3,10e3))
    axes[1,1].plot(x/1e3,10*np.log10(y),color=color)
    axes[1,1].plot(am_x/1e3,10*np.log10(am_y),color=color,linestyle=':')

axes[0,0].set(xlabel='Signed beat offset (kHz)', ylabel='dB relative to total beat / Hz',
              title='Complex beat pedestal (carrier removed)')
axes[0,1].set(xlabel='Absolute beat offset (kHz)', ylabel='Mean of upper and lower sides (dB/Hz)',
              title='Pedestal near the feedback bandwidth')
axes[0,1].legend(fontsize=9, frameon=False)
axes[1,0].set(xlabel='Fourier frequency (kHz)',ylabel='Unwrapped phase ASD (rad/√Hz)',
              title='Phase fluctuations including slips')
axes[1,1].set(xlabel='Absolute beat offset (kHz)',ylabel='Sideband power density (dB/Hz)',
              title='Phase-only (solid) and AM-only (dotted) fields')
for ax in axes.ravel():
    ax.grid(which='both',alpha=.2)
fig.savefig(here/'offload_spectra.png',dpi=165)
save_csv('beat_metrics.csv',shot_rows)
save_csv('phase_bands.csv',band_rows)
