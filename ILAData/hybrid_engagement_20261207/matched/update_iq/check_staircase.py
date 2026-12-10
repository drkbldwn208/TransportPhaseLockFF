"""Check optical FM for a clock-synchronous tone or sampled-data images.

The phase increment is measured before downsampling. File-local timing ties
successive blocks to the FPGA sample clock. A constant timing offset
relative to DAC update edges changes only the complex tone phase.
"""
from pathlib import Path
import json

import numpy as np
from scipy import signal

here = Path(__file__).resolve().parent
downloads = Path.home()/'Downloads'
rate_hz = 1.92e6
n = 6144  # 3.2 ms, integer periods of 240, 250, and 480 kHz
w = signal.windows.hann(n, sym=False)
df = rate_hz/n
freq = np.fft.rfftfreq(n, 1/rate_hz)

def analyze(path):
    with np.load(path) as data:
        fs = float(data['sample_rate_hz'])
        z = data['i_adc_counts'].astype('complex64')
        z.imag = data['q_adc_counts']
        config = json.loads(str(data['metadata_json']))['settings_before']
    step = np.angle(z[1:] * z[:-1].conj())
    assert abs(step).max() < np.pi
    fm = signal.resample_poly(step * (fs / (2*np.pi)), 1, round(fs/rate_hz))[32:-32]
    blocks = fm[:len(fm)//n*n].reshape(-1,n)
    # Zero-mean each tapered block. Exact bin integer tones share phase across blocks.
    fft = np.fft.rfft((blocks - blocks.mean(axis=1,keepdims=True))*w, axis=1)*(2/w.sum())
    ps = np.mean(abs(fft)**2,axis=0)
    lines = {}
    for test in (120e3, 240e3, 250e3, 480e3, 500e3, 720e3):
        j = round(test/df)
        x = fft[:,j]
        coherent = abs(np.mean(x))
        # Conservative approximate upper scale for a stationary coherent tone.
        # At each exact test frequency the combined two-quadrature standard error
        # is computed across non-overlapping blocks. Colored / nonstationary noise
        # limits interpretation as a confidence interval.
        err = np.std(x,ddof=1)/np.sqrt(len(x))
        neighbor = (abs(freq-freq[j]) >= 1100)&(abs(freq-freq[j]) <= 7500)
        lines[int(test)] = dict(fm_pk_hz=round(coherent,1), se_hz=round(err,1),
            local_power_ratio_db=round(10*np.log10(ps[j]/np.median(ps[neighbor])),2))
    check = {}
    for fu in (230e3,235e3,240e3,245e3,250e3,255e3):
        j = round(fu / df)
        sel = (freq>=1e3)&(freq<=65e3)
        idx = np.flatnonzero(sel)
        # Low-frequency F component will have images at fs_update ± F in a sampled loop.
        # Unknown clock phase is constant within a record; use magnitude-squared coherence.
        xlo = fft[:,idx]
        metrics = []
        for js,lo_reference in ((j-idx, xlo.conj()), (j+idx, xlo)):
            xhi = fft[:,js]
            cross = np.mean(xhi * lo_reference.conj(),axis=0)
            coherence = abs(cross)**2 / (ps[idx] * ps[js])
            resonant = np.abs(freq[js]-206.8e3)<2e3
            metrics.append(dict(median_coherence=round(float(np.median(coherence)),4),
               resonant_coherence_median=round(float(np.median(coherence[resonant])),4) if np.any(resonant) else None,
               max_coherence=round(float(coherence.max()),4),
               max_coherence_at_low_hz=round(float(freq[idx[np.argmax(coherence)]]))))
        check[int(fu)] = metrics
    # Target the previously identified 206.8 kHz feature. A clocked sampler
    # can couple independent-looking sources at F and f_update - F. Sum
    # complex cross spectra over the 4 kHz band, assuming little phase
    # rotation of the coupling within the band. Calibrate the null with
    # independent phase rotations of each block's entire cross spectrum.
    rng = np.random.default_rng(832)
    image_band = {}
    for length in (1536,3072,6144):
        records = fm[:len(fm)//length*length].reshape(-1,length)
        spectrum = np.fft.rfft(records * signal.windows.hann(length,sym=False))
        grid = np.fft.rfftfreq(length,1/rate_hz)
        band = np.flatnonzero(abs(grid-206.8e3) < 2e3)
        high = spectrum[:,band]
        if len(records)>200:
            continue
        for update_hz in (230000,235000,240000,245000,250000):
            low = spectrum[:,round(update_hz/grid[1])-band]
            per_block = np.sum(low*high, axis=1)
            numerator = abs(per_block.sum())
            denom = np.sum(abs(low)**2)*np.sum(abs(high)**2)
            random_phase = np.exp(2j*np.pi*rng.random((5000,len(per_block))))
            null = abs(random_phase @ per_block)
            image_band[f'{length}_{update_hz}'] = dict(
                pooled_coherence=float(numerator**2/denom),
                phase_scramble_p=float((1+(null>=numerator).sum())/(1+len(null))))
    return dict(averaging_exponent=config['tracking'][0], iir=config['iir'][0],
                blocks=len(blocks), lines=lines, cyclic_image_coherence=check,
                mirrored_206k8_band=image_band)

paths = list(sorted(downloads.glob('FreqLockOnly_ch0*234[56]*.npz')))+list(downloads.glob('ScopeCaptureMatched*104297.npz'))
out = {p.name:analyze(p) for p in paths}
(here/'update_metrics.json').write_text(json.dumps(out,indent=2))
for label,row in out.items():
    print(label,row['blocks'],row['lines'])
    print('cyclic coherent 240k:',row['cyclic_image_coherence'][240000])
