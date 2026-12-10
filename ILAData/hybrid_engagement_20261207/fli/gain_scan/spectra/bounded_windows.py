"""Phase-noise power during phase-trapped 100 µs windows, across X-box gains.

Select windows by native-rate peak-to-peak phase < 2π. Estimate their phase
periodograms; at a 10 kHz bin spacing the band near 200 kHz is resolved.
No per-window linear trend is removed. This answers whether the ~206 kHz
excess persists while the loop is locally trapped near one phase branch.
"""
from pathlib import Path
import csv

import numpy as np
from scipy import signal

rows = []
for tag in ['210903','211835','212032']:
    path = next((Path.home()/'Downloads').glob(f'ScopeCaptureMatched*_{tag}_*.npz'))
    with np.load(path) as d:
        z = d['i_adc_counts'].astype(np.complex64)
        z.imag = d['q_adc_counts']
        fs_hz = float(d['sample_rate_hz'])
    phi = np.r_[0.0, np.cumsum(np.angle(z[1:]*z[:-1].conj()),dtype=np.float64)]
    n = round(100e-6*fs_hz)
    windows = phi[:phi.size//n*n].reshape(-1,n)
    bounded = np.ptp(windows,axis=1)<2*np.pi
    windows = windows[bounded].copy()
    f, p = signal.periodogram(windows, fs=fs_hz,window='hann',axis=1)
    for lo, hi in [(10,100),(100,180),(180,230),(200,300),(300,500)]:
        mask = (f>=lo*1000-1) & (f<hi*1000-1)
        var = p[:,mask].sum(axis=1)*f[1]
        vals = [tag,len(var),lo,hi,np.sqrt(var.mean()),*np.percentile(np.sqrt(var),[25,50,75])]
        print(*vals)
        rows.append(vals)
with Path(__file__).with_name('bounded_phase_noise.csv').open('w',newline='') as outf:
    out = csv.writer(outf)
    out.writerow('capture,bounded_windows,low_khz,high_khz,integrated_phase_rms_rad,window_q25_rad,window_median_rad,window_q75_rad'.split(','))
    out.writerows(rows)
