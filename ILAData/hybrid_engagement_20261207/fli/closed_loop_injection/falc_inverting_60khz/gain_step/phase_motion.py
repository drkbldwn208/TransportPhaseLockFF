"""Compare undriven optical phase increments before and after increasing the FALC gain."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import welch


captures = {
    "Earlier A": "224012_264593",
    "Earlier B": "233556_076937",
    "Higher gain": "024401_956011",
}
destination = Path(__file__).resolve().parent
fs_hz = 7.68e6
band_edges_hz = np.array([0, 10e3, 50e3, 100e3, 160e3, 300e3, 1e6, fs_hz/2 + 1])
band_labels = ["<10 kHz", "10–50 kHz", "50–100 kHz", "100–160 kHz",
               "160–300 kHz", "0.3–1 MHz", ">1 MHz"]
rows = []
fig, (spectrum, bars) = plt.subplots(1, 2, figsize=(12, 4.9), gridspec_kw={"width_ratios": [1.25, 1]})
colors = ["#7e8991", "#adb4bb", "#166b89"]
for (label, stamp), color in zip(captures.items(), colors):
    source, = (Path.home() / "Downloads").glob(f"*{stamp}.npz")
    with np.load(source) as data:
        factor = int(round(float(data["sample_rate_hz"]) / fs_hz))
        assert np.isclose(float(data["sample_rate_hz"]), factor * fs_hz)
        z = data["i_adc_counts"] + 1j * data["q_adc_counts"]
    # Match the longer hardware averaging window of the D5 record on the older D2 records.
    z = z[:(len(z)//factor)*factor].reshape(-1, factor).mean(axis=1)
    dphi = np.angle(z[1:] * z[:-1].conj()).astype(float)
    phase_rad = np.r_[0.0, np.cumsum(dphi - dphi.mean())]
    f_hz, diff_psd = welch(dphi, fs=fs_hz, nperseg=32768, detrend="constant")
    # Exact discrete difference response: |exp(i 2 pi f / fs) - 1| squared.
    f_hz, diff_psd = f_hz[1:], diff_psd[1:]
    phase_psd = diff_psd / (2*np.sin(np.pi*f_hz/fs_hz))**2
    df_hz = f_hz[1] - f_hz[0]
    edges = np.geomspace(1e3, 1e6, 155)
    mid, psd = [], []
    for left, right in zip(edges[:-1], edges[1:]):
        select = (f_hz >= left) & (f_hz < right)
        if select.any():
            mid.append(f_hz[select].mean())
            psd.append(phase_psd[select].mean())
    spectrum.loglog(np.asarray(mid)/1000, psd, label=label, color=color, lw=1.75)
    for lag_us in (1, 2, 5, 10):
        n = round(lag_us*1e-6*fs_hz)
        delay_s = n/fs_hz
        variance_spectrum = 4*np.sin(np.pi*f_hz*delay_s)**2 * phase_psd
        band_variance = np.array([variance_spectrum[(f_hz >= low) & (f_hz < high)].sum()*df_hz
                                  for low, high in zip(band_edges_hz[:-1], band_edges_hz[1:])])
        direct_rms = np.std(phase_rad[n:] - phase_rad[:-n])
        assert np.isclose(np.sqrt(band_variance.sum()), direct_rms, rtol=0.025)
        rows.append(dict(capture=label, source=source.name, lag_us=delay_s*1e6, rms_rad=direct_rms,
                         **dict(zip(band_labels, band_variance/band_variance.sum()))))
data = pd.DataFrame(rows)
data.to_csv(destination / "phase_increment_band_fractions.csv", index=False)
print(data[data.capture == "Higher gain"].drop(columns=["source"]).round(3).to_string(index=False))
print(data.pivot(index="lag_us", columns="capture", values="rms_rad").round(3))
spectrum.set(title="Undriven beat at two gain settings", xlabel="Fourier frequency (kHz)",
             ylabel="One-sided phase PSD (rad²/Hz)", xlim=(1, 1000))
spectrum.legend(frameon=False)
spectrum.grid(alpha=.2, which="both")
latest = data[data.capture == "Higher gain"]
bottom = np.zeros(len(latest))
x = np.arange(len(latest))
palette = ["#bac9b7","#80b8ac","#3e9b96","#277aa2","#41558c","#cb7448","#e4b76d"]
for label, color in zip(band_labels, palette):
    values = latest[label].to_numpy()*100
    bars.bar(x, values, bottom=bottom, label=label, color=color, width=.7)
    bottom += values
bars.set(title="Where the higher-gain phase motion comes from", ylabel="Fraction of phase-change variance (%)",
         xlabel="Time between phase readings (µs)", ylim=(0, 101), xticks=x,
         xticklabels=[f"{v:.2f}" for v in latest.lag_us])
bars.legend(frameon=False, fontsize=8.5, loc="upper left", bbox_to_anchor=(1,1))
fig.tight_layout()
fig.savefig(destination / "optical_phase_motion.png", dpi=170, bbox_inches="tight")
