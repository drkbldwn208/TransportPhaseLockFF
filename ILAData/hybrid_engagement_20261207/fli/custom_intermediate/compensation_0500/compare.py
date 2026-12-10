"""Compare optical phase and winding across the custom EOM offload settings."""
from pathlib import Path
import csv
import numpy as np
from scipy.signal import welch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
downloads = Path.home() / "Downloads"
runs = [("045258_091359", "Original P"), ("045305_211015", "Original P"),
        ("045312_399474", "Original P"), ("050042_185294", "P off"),
        ("050325_769568", "Reduced P")]
control = ("234633_861003", "Frequency lock only")
colors = {"Original P": "#16695c", "P off": "#ba5424", "Reduced P": "#5e55a4",
          "Frequency lock only": "#73797d"}
fig, (detail, dwell) = plt.subplots(1, 2, figsize=(10.8, 4.25), layout="constrained")
rows = []
psds = {}
for stamp, label in [*runs, control]:
    path, = downloads.glob(f"*_{stamp}.npz")
    with np.load(path) as record:
        z = record["i_adc_counts"].astype(complex)
        z.imag = record["q_adc_counts"]
        fs_hz = float(record["sample_rate_hz"])
    step_rad = np.angle(z[1:] * z[:-1].conj())
    f_hz, step_psd = welch(step_rad, fs_hz, nperseg=65536)
    f_hz = f_hz[1:]
    # Invert the exact first difference to recover the one-sided phase PSD.
    psd = step_psd[1:] / (2 * np.sin(np.pi*f_hz/fs_hz))**2
    psds.setdefault(label, []).append(psd)
    if label == control[1]:
        continue
    center_rad = np.angle(np.mean(z / abs(z)))
    wrapped = np.angle(z * np.exp(-1j * center_rad))
    turns = np.unwrap(wrapped) / (2*np.pi)
    near_center = abs(turns - np.rint(turns)) < 0.1
    completed = np.diff(np.rint(turns[near_center]))
    row = dict(file=path.name, setting=label, duration_s=len(z)/fs_hz,
               carrier_fraction=abs(z.mean())**2 / np.mean(abs(z)**2),
               wrapped_rms_rad=np.sqrt(np.mean(wrapped**2)),
               positive_turns=int(completed[completed>0].sum()),
               negative_turns=int(-completed[completed<0].sum()))
    for lo, hi in [(50, 160), (160, 300), (205, 212)]:
        band = (f_hz >= lo*1000) & (f_hz < hi*1000)
        row[f"rms_{lo}_{hi}_khz_rad"] = np.sqrt(psd[band].sum() * (f_hz[1]-f_hz[0]))
    # Probability that a window placed anywhere stays inside the specified phase interval.
    edges = np.flatnonzero(np.diff(np.r_[False, abs(wrapped)<np.pi/2, False]))
    lengths = edges[1::2]-edges[::2]
    durations_us = np.geomspace(1, 430, 120)
    def window_fraction(n):
        return np.maximum(lengths-n+1,0).sum() / (len(z)-n+1)
    row["fraction_100us_inside_pi_over_2"] = window_fraction(round(1e-4*fs_hz))
    dwell.plot(durations_us, [100*window_fraction(n) for n in
               np.rint(durations_us*1e-6*fs_hz).astype(int)], color=colors[label],
               lw=1.3, alpha=0.73 if label=="Original P" else 1)
    rows.append(row)

for label, spectra in psds.items():
    # Average repeated spectra in linear power units.
    band = (f_hz >= 201e3) & (f_hz <= 216e3)
    detail.plot(f_hz[band]/1e3,10*np.log10(np.mean(spectra,axis=0)[band]),
                color=colors[label], label=label+(" (3 records)" if label=="Original P" else ""),
                lw=1.65, ls="--" if label==control[1] else "-")
detail.set(xlabel="Fourier frequency (kHz)", ylabel="Phase PSD (dB re 1 rad²/Hz)",
           title="Two peaks persist with offload disabled", xlim=(201,216))
detail.legend(fontsize=8, frameon=False, loc="upper right")
dwell.axvline(100,color="#999999",ls=":",lw=.9)
dwell.set(xlabel="Window duration (µs)", ylabel="Windows staying inside ±π/2 (%)",
          title="Time spent near the lock phase", xscale="log", xlim=(1,430),ylim=(-1,101))
for ax in (detail,dwell):
    ax.spines[["right","top"]].set_visible(False)
    ax.grid(axis="y",alpha=.22)
fig.savefig(out/"offload_comparison.png", dpi=170)
with (out/"offload_metrics.csv").open("w", newline="") as fp:
    writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
