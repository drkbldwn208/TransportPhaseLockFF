"""Measure ramp and apparent mixer-to-MON gain in the twelve TDS2004C records."""
from pathlib import Path
import csv
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/media/levlabcukomen/USB321FD")
out = Path(__file__).resolve().parent
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


def read_channel(capture, channel):
    stem = f"{capture:04d}"
    path = source / f"ALL{stem}" / f"F{stem}CH{channel}.CSV"
    t_s, v = np.loadtxt(path, delimiter=",", usecols=(3, 4)).T
    return t_s * 1e6, v


def fit_window(t_us, mixer_v, mon_v, start_us, end_us):
    """Fit baseline, linear drift, and scaled time-shifted CH3 at the scope sample times."""
    keep = (t_us >= start_us) & (t_us < end_us)
    time = t_us[keep]
    volts = mon_v[keep]
    best_error = float("inf")
    # A fractional lag interpolates CH3; regression absorbs any constant offset and linear drift.
    for delay_us in np.linspace(-0.4, 0.8, 121):
        mixer = np.interp(time - delay_us, t_us, mixer_v)
        design = np.column_stack((np.ones(len(time)), time - time.mean(), mixer))
        bias, slope, gain = np.linalg.lstsq(design, volts, rcond=None)[0]
        residual = volts - (bias + slope * (time - time.mean()) + gain * mixer)
        error = np.mean(residual**2)
        if error < best_error:
            best_error = error
            corr = np.corrcoef(mixer, volts - slope * (time - time.mean()))[0, 1]
            best = gain, slope * 1000, corr, delay_us
    return best


fig, axes = plt.subplots(2, 2, figsize=(11.6, 6.3), layout="constrained",
                         width_ratios=[2.05, 1.0])
rows = []
for i in range(12):
    t_us, mixer_v = read_channel(i, 3)
    t_mon_us, mon_v = read_channel(i, 4)
    assert np.allclose(t_us, t_mon_us)
    early_gain, ramp_mv_us, _, _ = fit_window(t_us, mixer_v, mon_v, -25, -10)
    late_gain, _, late_corr, lag_us = fit_window(t_us, mixer_v, mon_v, 20, 45)
    pre = (t_us >= -50) & (t_us < -35)
    crossing = (t_us >= -1) & (t_us < 2)
    shift_v = np.quantile(mon_v[crossing], 0.8) - np.median(mon_v[pre])
    early = (t_us >= -25) & (t_us < -10)
    spread = np.diff(np.quantile(mixer_v[early], [0.05, 0.95]))[0]
    rows.append(dict(capture=f"ALL{i:04d}", early_slope_mV_per_us=ramp_mv_us,
                     early_gain_V_per_V=early_gain, early_mixer_90pct_span_V=spread,
                     mon_rise_V=shift_v, late_gain_V_per_V=late_gain,
                     late_pearson_r=late_corr, late_fit_lag_us=lag_us))
    if i in (2, 11):
        ax, scatter = axes[0 if i == 2 else 1]
        ax.plot(t_us, mixer_v, color="#b65322", lw=0.85, label="CH3  mixer")
        ax.plot(t_us, mon_v, color="#225695", lw=1.0, label="CH4  FALC MON")
        for a, b, color in [(-25, -10, "#e6a02b"), (20, 45, "#467a70")]:
            ax.axvspan(a, b, color=color, alpha=.12, lw=0)
        ax.set(xlabel="Time on scope record (µs)", ylabel="Scope voltage (V)",
               title=f"ALL{i:04d}")
        if i == 2:
            ax.legend(loc="lower left", ncol=2, fontsize=9)
        for a, b, color, name in [(-25, -10, "#b2832f", "Early"), (20, 45, "#347768", "Late")]:
            sel = (t_us >= a) & (t_us < b)
            # Late trace aligned by apparent fitted lag. Early MON retains its baseline ramp.
            delay = lag_us if name == "Late" else 0.
            xx = np.interp(t_us[sel] - delay, t_us, mixer_v)
            scatter.scatter(xx, mon_v[sel], color=color, s=4, alpha=.36, label=name)
        scatter.set(xlabel="Mixer voltage (V)", ylabel="MON voltage (V)",
                    title=f"Late fitted gain {late_gain:.1f} V/V")
        if i == 2:
            scatter.legend(loc="lower right", fontsize=9, markerscale=2)
fig.savefig(out / "mon_ramp_and_gain.png", dpi=165)
with (out / "mon_gain_summary.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
