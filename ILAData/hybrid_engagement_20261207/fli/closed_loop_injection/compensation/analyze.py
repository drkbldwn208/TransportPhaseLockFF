"""Measure optical frequency modulation from compensation injection and compare it with FALC injection."""
import csv
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
scope_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/media/levlabcukomen/USB321FD")
downloads = Path.home() / "Downloads"


def tone(t_s, y, f_hz):
    angle = 2 * np.pi * f_hz * t_s
    x = np.column_stack((np.cos(angle), np.sin(angle), np.ones(len(t_s)), t_s / np.ptp(t_s)))
    b = np.linalg.lstsq(x, y, rcond=None)[0]
    return b[0] - 1j * b[1]


def write_data(filename, rows):
    with (out / filename).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


# CH2 contains both the applied drive and the response fed back from MON.
# Fit its MON contribution outside the drive bin and interpolate to the carrier.
scope = []
for number in range(82, 91):
    path = scope_dir / f"ALL{number:04d}"
    data = [np.loadtxt(path / f"F{number:04d}CH{ch}.CSV", delimiter=",", usecols=(3, 4))
            for ch in range(1, 5)]
    t_s = data[0][:, 0]
    assert all(np.array_equal(t_s, channel[:, 0]) for channel in data)
    volts = np.column_stack([channel[:, 1] for channel in data])
    scope.append((t_s, volts))
drive = np.array([tone(t, v, 60e3) for t, v in scope])
neighbors = np.array([tone(t, v, f) for t, v in scope
                      for f in 1e3 * np.r_[46:58:2, 64:76:2]])
b_mon = np.vdot(neighbors[:, 3], neighbors[:, 1]) / np.vdot(neighbors[:, 3], neighbors[:, 3])
j_inj = np.vdot(drive[:, 0], drive[:, 1] - b_mon * drive[:, 3]) / np.vdot(drive[:, 0], drive[:, 0])
records = []
for n, ((t, v), phasors) in enumerate(zip(scope, drive), start=82):
    image = tone(t, v, 40e3)
    row = dict(record=f"ALL{n:04d}")
    for c in range(4):
        row[f"CH{c+1}_60k_V_peak"] = abs(phasors[c])
        row[f"CH{c+1}_60k_deg_rel_CH1"] = np.angle(phasors[c] / phasors[0], deg=True)
        row[f"CH{c+1}_40k_V_peak"] = abs(image[c])
    records.append(row)
write_data("scope_fits.csv", records)
drive_v = [np.mean(abs(drive[:5, 0])), np.mean(abs(drive[5:, 0]))]
print("CH2/CH4 background, CH2/CH1 injected term:", b_mon, j_inj)

groups = [
    ("No injection", "233556_076937", 0.0),
    ("FALC input", "235239_684355", 0.00896),
    ("Compensation, lower", "012422_755660", drive_v[0]),
    ("Compensation, higher", "012855_495156", drive_v[1]),
]
results = []
spec = []
for name, stamp, drive_peak in groups:
    filename, = downloads.glob(f"*{stamp}.npz")
    with np.load(filename, allow_pickle=False) as capture:
        fs = float(capture["sample_rate_hz"])
        z = capture["i_adc_counts"].astype("complex64")
        z.imag = capture["q_adc_counts"]
    # The Nyquist-zone sign affects signed phase, but leaves modulation magnitudes unchanged.
    assert np.min(abs(z)) > 0
    fm_hz = np.angle(z[1:] * z[:-1].conj()) * fs / (2 * np.pi)
    rate_hz = fs / 32
    y = signal.resample_poly(fm_hz, 1, 32)[32:-32].astype(float)
    t_s = np.arange(len(y)) / rate_hz
    f, psd = signal.welch(y, rate_hz, nperseg=32768)
    spec.append((f, psd))
    for line_hz in (40000, 40002, 60000):
        sections = np.array_split(np.arange(len(y)), 16)
        phasors = np.array([tone(t_s[s], y[s], line_hz) for s in sections])
        mean = phasors.mean()
        sem = np.sqrt(np.sum(abs(phasors - mean)**2) / (16 * 15))
        # A slow rotation of a well-resolved tone across the record refines its frequency.
        drift_hz = None
        if abs(mean) > 6 * sem:
            centers = [t_s[s].mean() for s in sections]
            drift_hz = np.polyfit(centers, np.unwrap(np.angle(phasors)), 1)[0] / (2*np.pi)
        results.append(dict(input=name, file=filename.name, CH1_V_peak=drive_peak,
                            analysis_Hz=line_hz, line_center_Hz=line_hz+drift_hz if drift_hz is not None else None,
                            optical_FM_kHz_peak=abs(mean) / 1000,
                            FM_complex_SEM_kHz=sem / 1000,
                            phase_rad_peak=abs(mean) / (line_hz * np.sinc(line_hz / fs))))
write_data("optical_lines.csv", results)

fig, (a, b) = plt.subplots(1, 2, figsize=(10.8, 4.0), gridspec_kw={"width_ratios":[1.5, 1]}, layout="constrained")
colors = ["#767676", "#487aaa", "#ce8533", "#8b3f67"]
for (name, stamp, volts), (f, psd), color in zip(groups, spec, colors):
    a.semilogy(f / 1000, np.sqrt(psd) / 1000, color=color, lw=0.95, alpha=0.9, label=name)
a.set(xlim=(35,65), xlabel="Frequency (kHz)", ylabel="Optical frequency noise (kHz/√Hz)",
      title="Optical response with feedback engaged")
a.set_ylim(.08, 2.2)
a.legend(frameon=False, fontsize=9, loc="upper center")
for freq, color, mark in [(40002,"#397b71","s"), (60000,"#7e4364","o")]:
    take = [r for r in results if r["analysis_Hz"] == freq and r["input"] != "FALC input"]
    b.errorbar([r["CH1_V_peak"] for r in take], [r["optical_FM_kHz_peak"] for r in take],
               yerr=[r["FM_complex_SEM_kHz"] for r in take], fmt=mark+"-", color=color,
               capsize=3, label=f"{round(freq/1000)} kHz response")
b.set(xlabel="Drive at compensation input (V peak)", ylabel="Optical frequency deviation (kHz peak)",
      title="Response versus measured drive", ylim=(0,19), xlim=(-.02,.43))
b.legend(frameon=False, fontsize=9)
for ax in [a,b]:
    ax.spines[["right","top"]].set_visible(False)
    ax.grid(axis="y",alpha=.17,which="both")
fig.savefig(out / "compensation_response.png", dpi=175)
