"""Compare beat phase RMS by band and locate jitter during one long phase residence."""
import csv
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parent / "gain_scan"))
from free_running_comparison import frequency_noise

bands_khz = [(10, 30), (30, 50), (50, 75), (75, 100), (100, 160), (160, 300), (300, 500)]
records = [("Frequency only 1", "FreqLockOnly*234521*.npz"),
           ("Frequency only 2", "FreqLockOnly*234633*.npz"),
           ("Mixer + intermediate offload", "intermediate p gain_ch0_D2*.npz")]
rms_by_band = {}
for label, pattern in records:
    path, = (Path.home() / "Downloads").glob(pattern)
    f_hz, _, psd = frequency_noise(path)
    rms_by_band[label] = []
    for low, high in bands_khz:
        use = (f_hz >= 1000*low) & (f_hz < 1000*high)
        rms_by_band[label].append(np.sqrt(psd[use].sum() * (f_hz[1] - f_hz[0])))

    if label == "Mixer + intermediate offload":
        # Take the previously audited interval, trim 350 µs at both ends.
        with np.load(path) as data:
            fs_hz = float(data["sample_rate_hz"])
            cut = slice(round(.086883822*fs_hz), round(.110836865*fs_hz))
            iq = data["i_adc_counts"][cut].astype(float) + 1j*data["q_adc_counts"][cut]
        phase = np.unwrap(np.angle(iq))
        variance_rad2 = np.var(phase)
        phase = signal.resample_poly(phase - phase.mean(), 1, 16)[250:-250]
        f_hz, psd = signal.welch(phase, fs=fs_hz/16, nperseg=8192)
        fractions = []
        for low, high in [(0,10)] + bands_khz:
            use = (f_hz >= 1000*low) & (f_hz < 1000*high)
            fractions.append(psd[use].sum() * f_hz[1] / variance_rad2)

with (out / "fast_branch_bands.csv").open("w", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["low_kHz", "high_kHz"] + [s+" RMS_rad" for s in rms_by_band])
    for idx, (low, high) in enumerate(bands_khz):
        writer.writerow([low, high] + [v[idx] for v in rms_by_band.values()])

fig, axes = plt.subplots(2, 1, figsize=(8, 6.5), layout="constrained")
labels = [f"{a}–{b}" for a,b in bands_khz]
for (name, values), color in zip(rms_by_band.items(), ["#49596a","#8491a0","#067e79"]):
    axes[0].semilogy(labels, values, "o-", label=name, color=color)
axes[0].set(title="Beat phase measured with two loop configurations on different runs",
            ylabel="Band-integrated phase RMS (rad)")
axes[0].legend(frameon=False, fontsize=9)
axes[1].bar(["<10"]+labels, 100*np.array(fractions), color="#067e79")
axes[1].set(title="Where the phase moves during the 23.95 ms interior of the long residence",
            ylabel="Share of phase variance (%)", xlabel="Fourier frequency band (kHz)")
for ax in axes:
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="y", alpha=.2)
fig.savefig(out / "fast_branch_bands.png", dpi=160)
