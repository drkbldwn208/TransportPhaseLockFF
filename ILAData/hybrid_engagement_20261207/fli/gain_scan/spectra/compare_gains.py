"""Compare signed optical frequency noise at two Sirah X-box settings.

A polyphase anti-alias FIR decimates frequency estimates after differencing
successive I/Q phases. Welch spectra include the full record, including slips.
The 3.2 ms synchronous average separates a phase-coherent 250 kHz line from
the broad servo response. Optical I/Q alone does not measure open-loop phase.
"""
from pathlib import Path
import csv
import json

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal, ndimage

out = Path(__file__).resolve().parent
files = [('210903','Earlier filtered'), ('211835','50.6'), ('212032','60.6')]
bands_khz = [(0.1,2),(2,8),(8,20),(20,100),(100,180),(180,230),
             (200,300),(245,255),(300,500),(500,1000)]
bands, lines, resonances, curves = [], [], [], []
for tag, label in files:
    data_path = next((Path.home()/'Downloads').glob(f'ScopeCaptureMatched*_{tag}_*.npz'))
    with np.load(data_path) as d:
        z = d['i_adc_counts'].astype(np.complex64)
        z.imag = d['q_adc_counts']
        fs_hz = float(d['sample_rate_hz'])
        meta = json.loads(str(d['metadata_json']))
    assert fs_hz == 61.44e6 and not meta['settings_changed'] and not meta['monitor_status'] & 12
    phase_step_rad = np.angle(z[1:] * z[:-1].conj())
    assert np.max(abs(phase_step_rad)) < np.pi/2
    fm_hz = signal.resample_poly(phase_step_rad * (fs_hz / (2*np.pi)), 1, 16)[16:-16]
    reduced_hz = fs_hz / 16
    f_hz, psd = signal.welch(fm_hz, fs=reduced_hz, nperseg=65536)
    curves.append(psd)
    for lo, hi in bands_khz:
        use = (f_hz >= lo*1000) & (f_hz < hi*1000)
        bands.append((tag,label,lo,hi,np.sqrt(psd[use].sum() * f_hz[1])))
    # Summarize any localized features (0.5 kHz smoothing). Also separate their
    # narrow peaks from the local floor using a 9 kHz running median.
    smoothed = ndimage.uniform_filter1d(psd, 9)
    floor = ndimage.median_filter(smoothed, 155)
    for lo, hi in [(180,218),(220,246),(246,255),(255,350),(350,900)]:
        use = np.flatnonzero((f_hz >= lo*1000) & (f_hz < hi*1000))
        k = use[np.argmax(smoothed[use])]
        resonances.append((tag,label,lo,hi,f_hz[k],smoothed[k],floor[k],10*np.log10(smoothed[k]/floor[k])))
    n = 12288
    blocks = fm_hz[:len(fm_hz)//n*n].reshape(-1,n)
    t_s = np.arange(n)/reduced_hz
    win = signal.windows.hann(n, sym=False)
    for tone_hz in (240e3,250e3):
        v = (blocks-blocks.mean(axis=1,keepdims=True)) @ (win*np.exp(-2j*np.pi*tone_hz*t_s)) * (2/win.sum())
        lines.append((tag,label,tone_hz,abs(v.mean()),v.std(ddof=1)/np.sqrt(len(v))))

def write_csv(name, header, rows):
    with (out/name).open('w',newline='') as f:
        w = csv.writer(f)
        w.writerow(header.split(','))
        w.writerows(rows)
write_csv('frequency_noise_bands.csv','capture,setting,low_khz,high_khz,rms_hz',bands)
write_csv('frequency_noise_peaks.csv','capture,setting,low_khz,high_khz,peak_hz,smoothed_psd_hz2_per_hz,local_median_psd_hz2_per_hz,peak_excess_db',resonances)
write_csv('coherent_lines.csv','capture,setting,frequency_hz,peak_deviation_hz,complex_standard_error_hz',lines)
np.savez_compressed(out/'frequency_noise_spectra.npz',frequency_hz=f_hz,
                    earlier_psd=curves[0],gain50_psd=curves[1],gain60_psd=curves[2])
fig, axes = plt.subplots(1,2,figsize=(10.8,3.8),layout='constrained')
edges = np.geomspace(350,1e6,230)
for (tag,label), p, color in zip(files,curves,['#969ba3','#2366a3','#ac4128']):
    bins = np.searchsorted(edges,f_hz)-1
    in_grid = (bins>=0) & (bins<len(edges)-1)
    count = np.bincount(bins[in_grid],minlength=len(edges)-1)
    density = np.bincount(bins[in_grid],weights=p[in_grid],minlength=len(edges)-1)/np.maximum(count,1)
    centers = np.sqrt(edges[:-1]*edges[1:])
    legend = f'{tag[:2]}:{tag[2:4]}  ·  {label}' if tag==files[0][0] else f'{tag[:2]}:{tag[2:4]}  ·  X-box {label}'
    axes[0].loglog(centers[count>0],np.sqrt(density[count>0]),lw=1.45,color=color,label=legend)
    mask=(f_hz>=155e3)&(f_hz<=405e3)
    axes[1].semilogy(f_hz[mask]/1000,np.sqrt(ndimage.uniform_filter1d(p,19)[mask]),lw=1.2,color=color)
axes[0].set(title='Optical beat frequency noise',xlabel='Fourier frequency (Hz)',ylabel='Frequency noise (Hz/√Hz)')
axes[0].legend(fontsize=8)
axes[1].set(title='Fast structure across gain settings',xlabel='Fourier frequency (kHz)',ylabel='Frequency noise (Hz/√Hz)')
axes[1].axvline(250,color='#434343',ls=':',lw=.9)
for a in axes:
    a.grid(alpha=.18)
    a.spines[['top','right']].set_visible(False)
fig.savefig(out/'frequency_noise_gain.png',dpi=170)
