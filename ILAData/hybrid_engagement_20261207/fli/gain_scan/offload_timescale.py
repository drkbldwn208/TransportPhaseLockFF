"""Can a causal, piezo-bandwidth estimate of mixer phase bias anticipate optical slips?"""
import csv
from pathlib import Path

import numpy as np
from scipy.signal import lfilter


def evaluate(path):
    with np.load(path) as record:
        z = record['i_adc_counts'].astype(np.complex64)
        z.imag = record['q_adc_counts']
        fs_hz = float(record['sample_rate_hz'])
    z /= np.abs(z)
    preferred_rad = np.angle(z.mean(dtype=np.complex128))
    z *= np.exp(-1j * preferred_rad)
    phase_rad = np.unwrap(np.angle(z).astype(float))
    turns = phase_rad / (2*np.pi)
    well = np.rint(turns).astype(int)
    returns = np.flatnonzero(np.abs(turns-well) < 0.1)
    changes = np.diff(well[returns])
    slip_sample = returns[1:][changes != 0]
    direction = changes[changes != 0]

    # The quadrature is a bounded optical proxy for a mixer centered on the
    # preferred phase. A real MON channel also includes the FALC response.
    group = 32
    quadrature = z.imag[:len(z)//group*group].reshape(-1, group).mean(axis=1)
    interval = round(fs_hz * 100e-6)
    horizon = round(fs_hz * 50e-6)
    anchors = np.arange(round(fs_hz * .005), len(z)-horizon, interval)
    idx = np.searchsorted(slip_sample, anchors, side='right')
    eligible = (idx > 0) & (idx < len(slip_sample))
    anchors, idx = anchors[eligible], idx[eligible]
    eligible = anchors-slip_sample[idx-1] >= interval
    anchors, idx = anchors[eligible], idx[eligible]
    upcoming = slip_sample[idx]-anchors <= horizon
    for cutoff_hz in [100, 300, 500, 1000, 2000, 3000, 5000, 8000, 15000]:
        # Exact sampled response of one pole to each 0.52 µs quadrature average.
        alpha = -np.expm1(-2*np.pi*cutoff_hz*group/fs_hz)
        filtered = lfilter([alpha], [1, alpha-1], quadrature)
        bias = filtered[(anchors+1)//group-1]
        low, high = np.percentile(np.abs(bias), [25, 75])
        weak, strong = np.abs(bias) <= low, np.abs(bias) >= high
        match = np.sign(bias[upcoming]) == direction[idx[upcoming]]
        yield dict(cutoff_hz=cutoff_hz, anchors=len(anchors),
                   low_count=weak.sum(), low_next_slips=(weak & upcoming).sum(),
                   high_count=strong.sum(), high_next_slips=(strong & upcoming).sum(),
                   low_limit_normalized=low, high_limit_normalized=high,
                   direction_matches=match.sum(), total_next_slips=len(match))


if __name__ == '__main__':
    rows = []
    for stamp in ['210903', '211835', '212032']:
        path, = (Path.home() / 'Downloads').glob(f'ScopeCaptureMatchedSettings*_{stamp}_*.npz')
        for row in evaluate(path):
            row['capture'] = stamp
            rows.append(row)
            print(stamp,row['cutoff_hz'], 'Hz, low/high quartile slip %',
                  round(100*row['low_next_slips']/row['low_count'],1),round(100*row['high_next_slips']/row['high_count'],1),
                  'direction match %',round(100*row['direction_matches']/row['total_next_slips'],1))
    with Path(__file__).with_name('offload_timescale.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
