"""Measure completed electrical mixer fringes on the TDS2004C captures.

The mixer IF contains one real projection of phase. A like-going crossing
period estimates unsigned frequency while the phase rotates monotonically.
A stationary crossing-free interval does not establish phase lock.
"""
from pathlib import Path
import csv
import numpy as np
from scipy.ndimage import median_filter
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

input_dir = Path('/media/levlabcukomen/USB321FD')
output_dir = Path(__file__).resolve().parent
windows_us = [(-30, -15), (-5, 5), (15, 40)]


def read_channel(run, channel):
    src = next((input_dir / f'ALL{run:04d}').glob(f'*CH{channel}.CSV'))
    t_s, voltage_v = np.loadtxt(src, delimiter=',', usecols=(3, 4), unpack=True)
    return t_s * 1e6, voltage_v


def rising_crossings(t_us, mixer_v, threshold_v):
    # Accept an interpolated zero only after the signal spans both thresholds.
    armed = False
    zero_us = None
    events_us = []
    for j in range(1, len(t_us)):
        if mixer_v[j] < -threshold_v:
            armed = True
            zero_us = None
        if armed and mixer_v[j-1] <= 0 < mixer_v[j]:
            fraction = mixer_v[j] / (mixer_v[j] - mixer_v[j-1])
            zero_us = t_us[j] - fraction * (t_us[j] - t_us[j-1])
        if armed and zero_us is not None and mixer_v[j] > threshold_v:
            events_us.append(zero_us)
            armed = False
    return np.asarray(events_us)


def fringe_rates(t_us, mixer_v, threshold_v):
    mixer_v = median_filter(mixer_v, size=3)
    midpoints_us, rates_khz = [], []
    for sign in (-1, 1):
        crossings_us = rising_crossings(t_us, sign * mixer_v, threshold_v)
        midpoints_us.extend((crossings_us[1:] + crossings_us[:-1]) / 2)
        rates_khz.extend(1e3 / np.diff(crossings_us))
    return np.asarray(midpoints_us), np.asarray(rates_khz)


def window_medians(t_us, rates_khz):
    medians = []
    for a, b in windows_us:
        selected = rates_khz[(t_us >= a) & (t_us < b)]
        medians.append(np.median(selected) if selected.size else np.nan)
    return medians


if __name__ == '__main__':
    fig, axes = plt.subplots(1, 2, figsize=(10.7, 3.8), layout='constrained')
    results = []
    for run in range(12):
        t_us, mixer_v = read_channel(run, 3)
        midpoint_us, rate_khz = fringe_rates(t_us, mixer_v, 0.040)
        med = window_medians(midpoint_us, rate_khz)
        threshold_medians = np.array([
            window_medians(*fringe_rates(t_us, mixer_v, v)) for v in (0.030, 0.050)])
        thresh_sensitivity_khz = np.nanmax(np.abs(threshold_medians - med))
        missing_threshold_windows = np.count_nonzero(~np.isfinite(threshold_medians))
        counts = [np.count_nonzero((midpoint_us >= a) & (midpoint_us < b)) for a, b in windows_us]
        results.append([f'ALL{run:04}', *med, *counts, missing_threshold_windows, thresh_sensitivity_khz])
        if run == 4:
            axes[0].plot(midpoint_us, rate_khz, '.', color='#1867a7', ms=4)
        axes[1].plot(range(3), med, '-o', color='#87a5b5', lw=0.9, ms=3)
    with (output_dir / 'fringe_rates_by_record.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['record', 'early_kHz', 'trigger_kHz', 'late_kHz',
                         'early_periods_both_polarities', 'trigger_periods_both_polarities',
                         'late_periods_both_polarities', 'missing_threshold_test_windows', 'max_threshold_sensitivity_kHz'])
        writer.writerows(results)
    med = np.median(np.asarray([row[1:4] for row in results]), axis=0)
    axes[1].plot(range(3), med, '-o', color='#9b381d', lw=2.5, label='Median across 12 records')
    axes[1].set_xticks(range(3), ['−30 to −15', '−5 to +5', '+15 to +40'])
    axes[1].set(xlabel='Window relative to scope trigger (µs)', title='Each line is one engagement record')
    axes[1].legend(frameon=False)
    axes[0].axvline(0, color='grey', ls=':', lw=1)
    axes[0].set(xlabel='Time relative to scope trigger (µs)', title='ALL0004 • one point per like-going period')
    for ax in axes:
        ax.set(ylabel='Unsigned mixer fringe rate (kHz)', ylim=(0, 550))
        ax.grid(axis='y', alpha=.25)
    fig.savefig(output_dir / 'fringe_rates.png', dpi=170)
    print('Across-record median in each window (kHz)', med)
    print('Maximum change in all window medians for thresholds 30, 40 and 50 mV:', max(r[-1] for r in results))
