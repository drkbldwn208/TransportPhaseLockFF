"""Compare the slow-path output with full mixer-fringe excursions on the same timebase."""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import spearmanr

source_dir = Path('/media/levlabcukomen/USB321FD')
output_dir = Path(__file__).parent
fig, axes = plt.subplots(3, 3, sharex=True, sharey='row', figsize=(11, 7))
rows = []
for col, file_number in enumerate([9, 10, 11]):
    shot = f'ALL{file_number:04d}'
    data = {}
    for ch in [1, 3, 4]:
        path = next((source_dir / shot).glob(f'*CH{ch}.CSV'))
        with path.open() as stream:
            t_s, data[ch] = np.array([(float(r[3]), float(r[4])) for r in csv.reader(stream)]).T
    t_us = t_s * 1e6

    # Count alternating visits to +45 and -45 mV. Two transitions approximate
    # one cycle for a rotating phase. Reversals and incomplete fringes are ambiguous.
    side = 0
    crossing_us = []
    for time_us, voltage_V in zip(t_us, data[3]):
        new_side = 1 if voltage_V >= 0.045 else -1 if voltage_V <= -0.045 else 0
        if new_side and side != new_side:
            if side:
                crossing_us.append(time_us)
            side = new_side
    crossing_us = np.array(crossing_us)
    bin_width_us = 8
    centers_us = np.arange(-45, 36, bin_width_us)
    rates_kHz = []
    delayed_ch1_mV = []
    for center_us in centers_us:
        lo = center_us - bin_width_us / 2
        hi = lo + bin_width_us
        count = np.count_nonzero((crossing_us >= lo) & (crossing_us < hi))
        rate_kHz = count / (2 * bin_width_us) * 1000
        mV = np.mean(data[1][(t_us >= lo + 4) & (t_us < hi + 4)]) * 1000
        rows.append([shot, center_us, rate_kHz, mV])
        rates_kHz.append(rate_kHz)
        delayed_ch1_mV.append(mV)
    print(shot, 'rank correlation at fixed 4 us lag', spearmanr(rates_kHz, delayed_ch1_mV).statistic)

    axes[0, col].plot(t_us, data[4], color='#2b5191', lw=.8)
    axes[1, col].bar(centers_us, rates_kHz, width=7.5, color='#347f74')
    axes[2, col].plot(t_us, data[1] * 1000, lw=.6, color='.83')
    smooth_V = np.convolve(data[1], np.ones(51)/51, mode='valid')
    axes[2, col].plot(t_us[25:-25], smooth_V * 1000, color='#885200', lw=1.4)
    axes[0, col].set_title(shot)
    axes[2, col].set_xlabel('Scope time (µs)')
for ax in axes.flat:
    ax.axvline(0, color='.4', lw=.7, linestyle=':')
    ax.grid(alpha=.18)
axes[0, 0].set_ylabel('CH4 · FALC MON (V)')
axes[1, 0].set_ylabel('CH3 · fringe rate\nper 8 µs (kHz)')
axes[2, 0].set_ylabel('CH1 · FPGA output (mV)\nraw and 2 µs mean')
fig.suptitle('Fringe crossings and the slow frequency-error output at higher gain', fontsize=14)
fig.tight_layout()
fig.savefig(output_dir/'slow_channel.png', dpi=155)
with (output_dir/'slow_channel.csv').open('w') as stream:
    writer = csv.writer(stream)
    writer.writerow(['acquisition','mixer_bin_center_us','mixer_fringe_traversal_rate_kHz','CH1_mean_centered_4us_later_mV'])
    writer.writerows(rows)
