"""Compare optical phase residence and large opposite-polarity mixer swings."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

here = Path(__file__).resolve().parent
path, = (Path.home() / "Downloads").glob("intermediate p gain_ch0_D2_20261207_*.npz")
with np.load(path) as d:
    z = d["i_adc_counts"].astype("complex64")
    z.imag = d["q_adc_counts"]
    fs_hz = float(d["sample_rate_hz"])
phase_rad = np.unwrap(np.angle(z).astype(float))
phase_rad -= np.angle((z / abs(z)).mean(dtype="complex128"))
well = np.rint(phase_rad / (2 * np.pi)).astype(int)
residual_rad = phase_rad - 2 * np.pi * well
core = np.flatnonzero(abs(residual_rad) < 0.2 * np.pi)
confirmations = core[1:][np.diff(well[core]) != 0]
k = np.argmax(np.diff(confirmations))
lo, hi = confirmations[k:k+2]
e = phase_rad[lo:hi] - 2 * np.pi * well[lo]
print("Interval (ms)", 1000 * np.array([lo, hi]) / fs_hz)
print("Phase extrema and RMS (rad)", e.min(), e.max(), np.mean(e**2)**.5)
for limit_rad in (0.5, 1., np.pi/2):
    edges = np.flatnonzero(np.diff(np.r_[False, abs(residual_rad) < limit_rad, False]))
    longest_us = (edges[1::2] - edges[::2]).max() * 1e6 / fs_hz
    print(f"Longest interval inside ±{limit_rad:g} rad of a center: {longest_us:.2f} µs")

# Illustrative mixer transfer, with the zero crossing at the preferred I/Q phase.
# The calibrated phase of the independent analog LO is unavailable.
scope_fs_hz = 25e6
window_s = 100e-6
model_amplitude_v = 0.184
threshold_v = 0.140


def traversals(v):
    extremes = np.sign(v[abs(v) > threshold_v])
    return np.count_nonzero(np.diff(extremes))


def mixer_projection(e):
    samples = np.arange(round(window_s * scope_fs_hz)) * (fs_hz / scope_fs_hz)
    return model_amplitude_v * np.sin(np.interp(samples, np.arange(len(e)), e))


def measured_voltage(number):
    path = Path("/media/levlabcukomen/USB321FD") / f"ALL{number:04d}" / f"F{number:04d}CH3.CSV"
    return np.loadtxt(path, delimiter=",", usecols=4)


n = round(window_s * fs_hz)
start = (len(e) - n) // 2
model = mixer_projection(e[start:start+n])
counts = [traversals(mixer_projection(e[i:i+n])) for i in range(0, len(e)-n+1, n)]
print("Traversals per 100 µs of projected I/Q: min / median / max", np.percentile(counts, [0, 50, 100]))
# Counts from the original scope CSVs. Recheck them when the USB drive is mounted.
scope_counts = [13, 12, 7, 51, 16]
if Path("/media/levlabcukomen/USB321FD/ALL0064").is_dir():
    assert scope_counts == [traversals(measured_voltage(j)) for j in range(60, 65)]

fig = plt.figure(figsize=(10, 7.2), layout="constrained")
grid = fig.add_gridspec(3, 3, height_ratios=[1, 1, 1.05])
ax = fig.add_subplot(grid[0, :])
# Min/max preserves excursions that a point-decimated drawing would hide.
block_n = round(10e-6 * fs_hz)
starts = np.arange(0, len(e), block_n)
ends = np.minimum(starts + block_n, len(e))
t_ms = (lo + (starts + ends)/2) * 1000 / fs_hz
ax.fill_between(t_ms, np.minimum.reduceat(e, starts), np.maximum.reduceat(e, starts), color="#447c90", lw=.4)
ax.set(xlabel="Time from I/Q record start (ms)", ylabel="Phase (rad)",
       title="24.65 ms between confirmations of different phase centers · full-rate min–max in 10 µs bins")
ax2 = fig.add_subplot(grid[1, :])
ax2.plot(np.arange(n) * 1e6 / fs_hz, e[start:start+n], color="#245e72", lw=.85)
ax2.set(xlim=(0, 100), xlabel="Time in central I/Q excerpt (µs)", ylabel="Phase (rad)",
        title="Middle 100 µs of that interval · unwrapped I/Q phase relative to its original center")
for a in (ax, ax2):
    for level in [-np.pi/2, np.pi/2]:
        a.axhline(level, color="#aa4a2d", ls="--", lw=.85)
    a.set_yticks([-np.pi, -np.pi/2, 0, np.pi/2, np.pi], ["−π", "−π/2", "0", "π/2", "π"])
a = fig.add_subplot(grid[2, :2])
a.plot(np.arange(len(model)) * 1e6 / scope_fs_hz, model*1000, color="#307880", lw=.9)
for level in [-140, 140]:
    a.axhline(level, color=".5", ls=":", lw=.8)
a.set(title="Same excerpt projected through an ideal mixer", xlabel="Time in excerpt (µs)",
      ylabel="Mixer voltage (mV)", ylim=(-210, 210), xlim=(0, 100))
a = fig.add_subplot(grid[2, 2])
a.axhspan(min(counts), max(counts), color="#307880", alpha=.19, label="I/Q model range")
a.scatter(range(60,65), scope_counts, color="#865038", label="Measured CH3", zorder=3)
a.set(xlabel="Scope record (ALL00xx)", ylabel="Traversals per 100 µs",
      title="Opposite ±140 mV crossings", xticks=range(60,65), ylim=(0,57))
a.legend(frameon=False, fontsize=8)
for a in fig.axes:
    a.spines[["top", "right"]].set_visible(False)
fig.savefig(here / "mixer_dwell_audit.png", dpi=150)
