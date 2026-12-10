"""Plot measured EOM tuning and return-ratio estimates at the measured frequencies."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D


out = Path(__file__).resolve().parent
local = pd.read_csv(out / "combined_transfer.csv")
wide = pd.read_csv(out.parents[1] / "hybrid_engagement_20261207" / "fli"
                   / "custom_intermediate" / "fli9_three_point_estimate.csv")
wide = wide[wide.falc_v_per_v_at_200khz == 0.8]

# Illustrative gain puts the *unfiltered* 207.9 kHz return near unity.
# Scale the earlier wide-band FLI 9 estimate by the same gain change.
falc_v_per_v = 0.40
f_hz = np.r_[wide.frequency_hz, local.drive_hz]
fm_mhz_per_v = np.r_[wide.measured_frequency_gain_mhz_per_v, local.iq_gain_mhz_per_v]
gain = np.r_[wide.estimated_loop_gain * falc_v_per_v / 0.8,
             falc_v_per_v / local.unity_controller_v_per_v_at_0p18_v_per_rad]
phase_deg = np.r_[wide.estimated_loop_phase_deg, local.estimated_return_phase_deg]

# Finite-depth analog biquads. Pole bandwidth and centers are examples.
# Evaluate the filter only at the measured plant frequencies below.
notch = np.ones(len(f_hz), dtype=complex)
for center_hz in (207900, 209700):
    s = 1j * f_hz / center_hz
    damping = 800 / center_hz  # pole bandwidth 800 Hz, damping term 1/Q
    notch *= (1 + s**2 + 10**(-12 / 20) * damping * s) / (1 + s**2 + damping * s)

gain_db = 20 * np.log10(gain)
trial_gain_db = gain_db + 3 + 20 * np.log10(abs(notch))
trial_phase_deg = phase_deg + np.angle(notch, deg=True)
assert abs(gain_db[np.argmin(abs(f_hz - 207900))]) < 0.1

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(3, 2, figsize=(11.3, 7.9), sharex="col", sharey="row")
fig.subplots_adjust(left=0.108, right=0.975, top=0.82, bottom=0.13, hspace=0.15, wspace=0.12)
teal, blue, orange = "#0b746e", "#24578c", "#bd5326"

for col in (0, 1):
    top, mag, phase = axes[:, col]
    for ax in (top, mag, phase):
        ax.grid(axis="y", linewidth=0.65, alpha=0.23)
        if col == 0:
            ax.axvspan(213, 400, color="#eeeeee", zorder=-2)
            ax.set_xlim(43, 426)
            ax.set_xticks([60, 100, 150, 200, 250, 300, 350, 400])
        else:
            ax.set_xlim(204.4, 213.8)
            ax.set_xticks([205, 206, 207, 208, 209, 210, 211, 212, 213])
    f_khz = f_hz / 1000
    top.scatter(f_khz, fm_mhz_per_v, color=teal, s=38, zorder=3)
    for ax, baseline, trial in ((mag, gain_db, trial_gain_db),
                                (phase, phase_deg, trial_phase_deg)):
        ax.vlines(f_khz, np.minimum(baseline, trial), np.maximum(baseline, trial),
                  color="#acacac", lw=1)
        ax.scatter(f_khz, baseline, facecolor="white", edgecolor=blue, lw=1.6, s=58, zorder=3)
        ax.scatter(f_khz, trial, color=orange, marker="x", lw=1.6, s=39, zorder=4)
    mag.axhline(0, color="#444444", ls="--", lw=1)
    phase.axhline(-180, color="#444444", ls="--", lw=1)
    phase.set_xlabel("Modulation frequency (kHz)")
axes[0, 0].text(305, 2.75, "No driven optical points\nbetween 213 and 400 kHz",
                ha="center", va="top", fontsize=9, color="0.32")
axes[0, 0].set(ylabel="Optical FM gain\n(MHz/V)", ylim=(0.38, 3.3), yticks=[1, 2, 3])
axes[1, 0].set(ylabel="Estimated loop gain\n(dB)", ylim=(-19, 6), yticks=[-18, -12, -6, 0, 6])
axes[2, 0].set(ylabel="Estimated return phase\n(degrees)", ylim=(-255, -105),
               yticks=[-240, -210, -180, -150, -120])
axes[0, 0].set_title("Wide view", weight="bold")
axes[0, 1].set_title("Doublet region", weight="bold")
fig.suptitle("How much gain could the doublet be costing?", y=0.985, size=17, weight="bold")
fig.legend(handles=[
    Line2D([], [], marker="o", ls="", color=teal, label="Measured actuator"),
    Line2D([], [], marker="o", ls="", markerfacecolor="white", color=blue, label="FLI 9 example"),
    Line2D([], [], marker="x", ls="", color=orange, label="Same loop with +3 dB and two notches")],
    loc="upper center", bbox_to_anchor=(0.5, 0.946), ncol=3, frameon=False)
fig.text(0.11, 0.035,
         "Example assumes 0.40 V/V FALC gain near 200 kHz and 0.18 V/rad mixer slope. Each notch has 12 dB depth and 0.8 kHz pole bandwidth.\n"
         "Symbols show only driven frequencies. Return phase includes the estimated FALC phase. The notch widths have yet to be measured.",
         fontsize=9, color="0.27")
fig.savefig(out / "notch_headroom.png", dpi=180, facecolor="white")
for f, before, after, phi in zip(f_khz, gain_db, trial_gain_db, trial_phase_deg):
    print(f"{f:7.1f} kHz {before:6.2f} -> {after:6.2f} dB, trial phase {phi:7.1f} deg")
