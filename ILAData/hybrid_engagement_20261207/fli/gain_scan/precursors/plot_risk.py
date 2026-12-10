"""Summarize phase bias and future slip risk for each I/Q capture."""
from pathlib import Path
import re

import numpy as np
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parent
fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.8), layout='constrained')
settings = [('211835', '50.6', '#14648a'), ('212032', '60.6', '#b34c24')]
for idx, (time_stamp, gain, color) in enumerate(settings):
    lines = (root/time_stamp/'risk.txt').read_text().splitlines()[:4]
    probability = [100*float(re.search(r'probability ([0-9.]+)', line)[1]) for line in lines]
    axes[0].bar(np.arange(4) + (idx-.5)*.36, probability, .34,
                color=color,label=f'X-box {gain}')
    data = np.genfromtxt(root/time_stamp/'directed_phase_long_before.csv', delimiter=',', names=True)
    windows = [(-500,-400), (-300,-250), (-200,-150), (-150,-100), (-100,-75), (-50,-25)]
    directed = [np.mean(data['phase_along_exit_rad'][data['start_us']==left]) for left,right in windows]
    control = [np.mean(data['control_along_case_exit_rad'][data['start_us']==left]) for left,right in windows]
    times = np.mean(windows, axis=1)
    axes[1].plot(times, directed, 'o-', color=color,label=f'{gain} escapes')
    axes[1].plot(times, control, 'o--', color=color,label=f'{gain} controls')
axes[0].set_xticks(range(4), ['<0.25','0.25–0.5','0.5–0.75','≥0.75'])
axes[0].set(ylabel='Slip in next 50 µs (% of observations)',
            xlabel='Magnitude of prior 25 µs mean phase (rad)', ylim=(0,60),
            title='Prospective slip probability')
axes[1].set(ylabel='Phase toward eventual slip (rad)', xlabel='Time relative to departure (µs)',
            title='Phase during dwells ≥550 µs', ylim=(-.12,.85))
for ax in axes:
    ax.grid(axis='y', alpha=.23)
    ax.legend(frameon=False, fontsize=8)
fig.savefig(root/'phase_bias_and_risk.png',dpi=190)
