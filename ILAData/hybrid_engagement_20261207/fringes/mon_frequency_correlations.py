"""Estimate the association of MON voltage with simultaneous unsigned mixer fringe rate.

Fit one intercept for each engagement, and one common slope. Estimate sampling
uncertainty by bootstrapping entire records, preserving intra-record correlations.
Changing time windows tests how much that slope depends on the ramp segment.
A positive/negative IF voltage crossing describes the detector signal, not the
sign of optical detuning. These fits do not measure the EOM transfer function.
"""
import numpy as np
import pandas as pd
from scipy.ndimage import median_filter
from analyze_fringes import output_dir, read_channel, rising_crossings

windows_us = [(-45, -15), (-45, -9), (-45, -5), (-45, 0), (-40, -5),
              (-75, -8), (5, 40), (15, 40)]
cycles = []
for run in range(12):
    t_us, mixer_v = read_channel(run, 3)
    t_mon_us, mon_v = read_channel(run, 4)
    np.testing.assert_allclose(t_us, t_mon_us, atol=1e-5, rtol=0)
    mixer_v = median_filter(mixer_v, size=3)
    for sign, direction in [(1, 'rising'), (-1, 'falling')]:
        for threshold_mv in [30, 40, 50]:
            edges_us = rising_crossings(t_us, sign*mixer_v, threshold_mv/1000)
            for start_us, end_us in zip(edges_us[:-1], edges_us[1:]):
                select = (t_us >= start_us) & (t_us < end_us)
                cycles.append((f'ALL{run:04d}', direction, threshold_mv,
                               start_us, end_us, mon_v[select].mean(), 1/(end_us-start_us)))

data = pd.DataFrame(cycles, columns=['record', 'crossing_direction', 'threshold_mV',
                 'start_us', 'end_us', 'mean_MON_V', 'unsigned_fringe_MHz'])
data.to_csv(output_dir / 'fringe_cycles_with_MON.csv', index=False)
fits = []
for (direction, threshold_mv), group in data.groupby(['crossing_direction', 'threshold_mV']):
    for start_us, end_us in windows_us:
        selected = group[(group.start_us >= start_us) & (group.end_us <= end_us)]
        contributions = []
        total_cycles = 0
        for _, record in selected.groupby('record'):
            if len(record) < 2:
                continue
            v = record.mean_MON_V.to_numpy()
            v = v-v.mean()
            f = record.unsigned_fringe_MHz.to_numpy()
            f = f-f.mean()
            if v @ v > 0:
                contributions.append((v @ f, v @ v))
                total_cycles += len(record)
        if not contributions:
            continue
        numer_denom = np.array(contributions)
        n_records = len(contributions)
        common_slope = numer_denom[:, 0].sum() / numer_denom[:, 1].sum()
        rng = np.random.default_rng(321)
        draws = rng.integers(n_records, size=(2000, n_records))
        bootstrap = numer_denom[draws].sum(axis=1)
        bottom, top = np.percentile(bootstrap[:, 0] / bootstrap[:, 1], [2.5, 97.5])
        fits.append((direction, threshold_mv, start_us, end_us, total_cycles, n_records,
                     np.count_nonzero(numer_denom[:, 0] < 0), common_slope, bottom, top))

fits = pd.DataFrame(fits, columns=['crossing_direction', 'threshold_mV', 'window_start_us',
      'window_end_us', 'complete_periods', 'records', 'records_negative_slope', 'slope_MHz_per_MON_V',
      'record_bootstrap_2p5_MHz_per_V', 'record_bootstrap_97p5_MHz_per_V'])
fits.to_csv(output_dir / 'fringe_MON_correlations.csv', index=False)
print(fits[(fits.threshold_mV == 40) & (fits.window_start_us == -45)].round(3).to_string(index=False))
