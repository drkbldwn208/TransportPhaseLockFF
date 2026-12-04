"""Compare commanded optical ramps with recorded photon rates; no hardware writes.

The HDF5 time axis gives 16 us histogram bins. Convert counts to rates rather
than treating these as the proposed 10 us RFSoC bins. Ramp voltages are converted
using each shot's saved command calibration, not the photodiode ADC calibration.
"""
from pathlib import Path
import json

import h5py
import matplotlib.pyplot as plt
import numpy as np

SOURCE = Path('/home/levlabcukomen/Downloads/Nov25Shots')
OUTPUT = Path(__file__).resolve().parent
groups = {}
skipped = []

for path in sorted(SOURCE.rglob('*.h5')):
    base_path = path.with_name(path.name.split('_rep')[0] + '.h5') if '_rep' in path.name else path
    with h5py.File(base_path, 'r') as base:
        counter = base['results/photon_counter']
        ramp = counter['tp_int_ramp'][:]
        power_mW = np.maximum(0, 1000 * (
            counter.attrs['tp_command_W_per_V'] * ramp['value'].astype(float)
            + counter.attrs['tp_command_offset_W']))
        plateau_mW = round(float(power_mW.max()), 1)
        ramp_time_s = ramp['time']
    with h5py.File(path, 'r') as shot:
        if 'results/photon_counter/histogram' not in shot:
            skipped.append(str(path))
            continue
        counts = shot['results/photon_counter/histogram'][:].astype(float)
        time_s = shot['results/photon_counter/superradiance_fit/time'][:]
        dt_s = float(np.median(np.diff(time_s)))
        assert len(counts) == len(time_s) and np.allclose(np.diff(time_s), dt_s)
        assert np.isclose(dt_s, 16e-6)
    group = groups.setdefault(plateau_mW, dict(
        time_s=time_s, ramp_time_s=ramp_time_s, ramp_mW=power_mW, rates=[], files=[]))
    assert np.allclose(group['time_s'], time_s)
    group['rates'].append(counts / dt_s)
    group['files'].append(str(path))

plt.rcParams.update({'font.size': 11})
fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True, constrained_layout=True)
summary = dict(source=str(SOURCE), histogram_bin_us=16,
               proposed_servo_bin_us=2458/245.76, target_counts_per_us=2,
               slow_ramp_mW_per_ms=6, skipped=skipped, groups=[])
for index, (power, group) in enumerate(sorted(groups.items())):
    color = plt.cm.tab10(index)
    mean_rate = np.mean(group['rates'], axis=0)
    # Seven-bin smoothing is solely for a readable figure, not feedback design.
    smooth_rate = np.convolve(mean_rate, np.ones(7)/7, mode='valid')
    smooth_time = group['time_s'][3:-3]
    axes[0].plot(group['ramp_time_s']*1000, group['ramp_mW'], color=color,
                 label=f'{power:g} mW ({len(group["rates"])} shots)')
    axes[1].plot(smooth_time*1000, smooth_rate/1e6, color=color)
    late = (group['time_s'] >= 0.010) & (group['time_s'] < 0.012)
    summary['groups'].append(dict(plateau_mW=power, shots=len(group['rates']),
        peak_rate_counts_per_us=float(smooth_rate.max()/1e6),
        late_rate_counts_per_us=float(mean_rate[late].mean()/1e6), files=group['files']))
axes[0].set_ylabel('Commanded optical power [mW]')
axes[0].legend(ncol=2, fontsize=9, loc='upper right')
axes[0].annotate('0 to 18 mW in 3 ms\n6 mW/ms', xy=(1.5, 9), xytext=(4.4, 9),
                 arrowprops={'arrowstyle': '->'})
axes[1].axhline(2, color='black', linestyle='--', label='Requested target: 2 counts/us')
axes[1].set_ylabel('Photon rate [counts/us]')
axes[1].set_xlabel('Time from shot trigger [ms]')
axes[1].legend(fontsize=9)
axes[1].set_title('Mean over shots; 112 us display smoothing', fontsize=10)
for ax in axes:
    ax.grid(alpha=0.25)
    ax.set_xlim(0, 14)
fig.savefig(OUTPUT/'ramps_and_photon_rates.png', dpi=170)
plt.close(fig)
(OUTPUT/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k not in ('groups','skipped')}, indent=2))
for group in summary['groups']:
    print({k:v for k,v in group.items() if k != 'files'})
