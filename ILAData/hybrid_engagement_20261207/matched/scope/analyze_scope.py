"""Measure scope gain, quiet intervals, and remaining MON swing in ALL0019–24."""
from pathlib import Path
from collections import deque
import csv
import sys

import numpy as np
from scipy.optimize import least_squares
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

source_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/media/levlabcukomen/USB321FD")
out_dir = Path(__file__).resolve().parent


def read_record(run, channel):
    stem = f"{run:04}"
    path = source_dir / f"ALL{stem}" / f"F{stem}CH{channel}.CSV"
    t_s, v = np.loadtxt(path, delimiter=",", usecols=(3, 4)).T
    return t_s * 1e6, v


def fit_mon(t_us, mixer_v, mon_v, clip=False):
    """Compare the empirical electric transfer to a version with hard voltage limits."""
    def residual(par):
        lag_us, gain, intercept_v = par[:3]
        pred = gain * np.interp(t_us-lag_us, t_us, mixer_v) + intercept_v
        if clip:
            pred = np.clip(pred, *par[3:])
        return pred - mon_v
    start = [0.1, 2.0, 0.0]
    lo, hi = [-0.8, 0.0, -0.5], [0.8, 20.0, 0.5]
    if clip:
        start.extend(np.quantile(mon_v, [0.03, 0.97]))
        lo.extend([-2.5, 0.02])
        hi.extend([-0.02, 2.5])
    fit = least_squares(residual, start, bounds=(lo, hi), loss="soft_l1", f_scale=0.02)
    return fit.x, np.sqrt(np.mean(residual(fit.x)**2))


def longest_quiet_interval(mixer_v, width_v):
    """Find the longest contiguous raw interval with peak-to-peak swing <= width_v."""
    low, high = deque(), deque()
    left = 0
    best = (0, 0)
    for right, value in enumerate(mixer_v):
        while low and mixer_v[low[-1]] >= value:
            low.pop()
        while high and mixer_v[high[-1]] <= value:
            high.pop()
        low.append(right)
        high.append(right)
        while mixer_v[high[0]] - mixer_v[low[0]] > width_v + 1e-9:
            if low[0] == left:
                low.popleft()
            if high[0] == left:
                high.popleft()
            left += 1
        if right-left > best[1]-best[0]:
            best = (left, right)
    return best


rows = []
fig, axes = plt.subplots(3, 2, figsize=(12.4, 7.8), layout="constrained")
for run, ax in zip(range(19, 25), axes.flat):
    t_us, ch3_v = read_record(run, 3)
    t4_us, ch4_v = read_record(run, 4)
    t1_us, ch1_v = read_record(run, 1)
    np.testing.assert_allclose(t_us, t4_us)
    np.testing.assert_allclose(t_us, t1_us)
    par, rms = fit_mon(t_us, ch3_v, ch4_v)
    _, clip_rms = fit_mon(t_us, ch3_v, ch4_v, clip=True)
    left, right = longest_quiet_interval(ch3_v, 0.08)
    selected = slice(left, right+1)
    ch3_lo, ch3_hi = np.quantile(ch3_v, [0.005, 0.995])
    ch4_lo, ch4_hi = np.quantile(ch4_v, [0.005, 0.995])
    ch4_mean = ch4_v[selected].mean()
    # The direction and local sensitivity assume the IF is one sinusoidal projection.
    ch3_relative = (2*ch3_v[selected].mean()-(ch3_hi+ch3_lo)) / (ch3_hi-ch3_lo)
    margin_v = ch4_hi-ch4_mean if ch3_relative > 0 else ch4_mean-ch4_lo
    before = (t_us >= t_us[right]-5) & (t_us < t_us[right])
    after = (t_us > t_us[right]) & (t_us <= t_us[right]+5)
    rows.append(dict(record=f"ALL{run:04d}", sample_interval_us=t_us[1]-t_us[0],
                     gain_MON_per_IF=par[1], intercept_V=par[2], apparent_lag_us=par[0],
                     linear_fit_rms_mV=rms*1000, clipped_fit_rms_mV=clip_rms*1000,
                     quiet_start_us=t_us[left], quiet_end_us=t_us[right], quiet_length_us=t_us[right]-t_us[left],
                     quiet_mean_IF_V=ch3_v[selected].mean(), quiet_mean_MON_V=ch4_mean,
                     quiet_mean_IF_over_fringe_amplitude=ch3_relative,
                     local_slope_over_quadrature=np.sqrt(max(0, 1-ch3_relative**2)),
                     observed_MON_same_side_margin_V=margin_v,
                     observed_MON_q005_V=ch4_lo, observed_MON_q995_V=ch4_hi,
                     CH1_after_5us_minus_before_5us_mV=1000*(ch1_v[after].mean()-ch1_v[before].mean())))
    ax.plot(t_us, ch4_v, color="#1c5a87", lw=0.85, label="CH4   FALC MON")
    ax.plot(t_us, ch3_v, color="#b95727", lw=0.8, label="CH3   mixer IF")
    ax.plot(t_us, ch1_v, color="#499060", lw=0.72, label="CH1   slow error")
    ax.axvspan(t_us[left], t_us[right], color="#e69f00", alpha=0.21, label="Longest ≤80 mV IF span")
    ax.axvline(0, color="#777777", ls=":", lw=0.9)
    ax.set(title=f"ALL{run:04}    ·    {par[1]:.2f} V/V", ylabel="Voltage (V)", ylim=(-.43,.43))
    ax.spines[["top", "right"]].set_visible(False)
    if run >= 23:
        ax.set_xlabel("Time relative to scope EXT trigger (µs)")
    if run == 19:
        ax.legend(fontsize=8, loc="lower left", framealpha=0.95, ncol=2)
fig.savefig(out_dir/"matched_scope_traces.png", dpi=165)
with (out_dir/"matched_scope_metrics.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
