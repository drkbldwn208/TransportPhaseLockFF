"""Place prospective slip risk in bins of prior phase displacement and fast RMS."""
import csv
from pathlib import Path

import numpy as np
from scipy.signal import butter, firwin, sosfilt, upfirdn


def observations(path):
    with np.load(path) as data:
        z = data['i_adc_counts'].astype('complex64')
        z.imag = data['q_adc_counts']
        fs_hz = float(data['sample_rate_hz'])
    phase = np.unwrap(np.angle(z).astype(float))
    center = np.angle(np.mean(z / abs(z), dtype='complex128'))
    phase -= center
    well = np.rint(phase / (2*np.pi)).astype(np.int32)
    visits = np.flatnonzero(abs(phase / (2*np.pi) - well) < .1)
    slips = visits[1:][np.diff(well[visits]) != 0]
    # Use only past samples. The antialias FIR delays the fast predictor by 1 µs.
    dec = 16
    fs_low = fs_hz / dec
    low = upfirdn(firwin(129, 1.4e6, fs=fs_hz),phase,down=dec)
    fast = sosfilt(butter(2, [180e3, 300e3], 'bandpass', fs=fs_low, output='sos'),low)
    k = np.arange(round(fs_hz*.001),len(phase)-round(fs_hz*50e-6),round(fs_hz*5e-6))
    idx = np.searchsorted(slips,k,side='right')
    ok = (idx>0) & (idx<len(slips))
    k,idx = k[ok],idx[ok]
    old = slips[idx-1]
    ok = ((k-old)>=round(fs_hz*100e-6)) & (abs(phase[k]-2*np.pi*well[old]) <= np.pi/2)
    k,idx,old = k[ok],idx[ok],old[ok]
    end = k//dec
    start = (k-round(fs_hz*25e-6))//dec
    def trailing(signal):
        area = np.r_[0,np.cumsum(signal)]
        return (area[end]-area[start])/(end-start)
    bias = np.abs(trailing(phase[::dec])-2*np.pi*well[old])
    fast_rms = np.sqrt(trailing(fast**2))
    slip_soon = (slips[idx]-k) <= 50e-6*fs_hz
    return bias,fast_rms,slip_soon


def compare(stamp):
    file, = (Path.home()/'Downloads').glob(f'ScopeCaptureMatchedSettings*{stamp}*.npz')
    bias, rms, soon = observations(file)
    # Select high and low fast noise at matching absolute bias (50 mrad bins).
    # Neighboring windows overlap. These are descriptive conditional time fractions.
    quartile = np.zeros(len(bias), dtype=int)
    for band in np.unique((bias/.05).astype(int)):
        indices = np.flatnonzero((bias/.05).astype(int)==band)
        if len(indices)<8:
            continue
        order = indices[np.argsort(rms[indices])]
        n = len(order)//4
        quartile[order[:n]] = -1
        quartile[order[-n:]] = 1
    for low, high in [(0,.25),(.25,.5),(.5,.75),(.75,2.5),(0,2.5)]:
        for code, name in [(-1,'low'),(1,'high')]:
            selected = (bias>=low)&(bias<high)&(quartile==code)
            yield dict(capture=stamp,bias_lo_rad=low,bias_hi_rad=high,fast_quartile=name,
                       anchors=selected.sum(),mean_fast_rms_rad=rms[selected].mean(),
                       upcoming_slips=soon[selected].sum(),fraction=soon[selected].mean())


if __name__ == '__main__':
    rows = [row for stamp in ['211835','212032'] for row in compare(stamp)]
    with Path(__file__).with_name('conditional_risk.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row['capture'], row['bias_lo_rad'],row['fast_quartile'],round(row['fraction'],3))
