"""Show the electrical IF voltage implied by published optical phase noise on a 25 µs scope record.

Use the solid out-of-loop curve of Müller et al. Fig. 4. The example has random Fourier phases,
shares the scope's sample interval and length, and represents the equivalent signal at mixer
quadrature. The initial DC operating voltage, phase history and instrumentation noise are unknown.
"""
from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
curve_path = out.parents[1] / "matched/paper_compare/muller_equivalent_mixer_voltage.csv"
usb = Path("/media/levlabcukomen/USB321FD")
record_ids = [25, 27, 28]  # The waveforms for 25 and 26 are identical.
records = []
for num in record_ids:
    path = usb / f"ALL{num:04d}/F{num:04d}CH3.CSV"
    t_s, v = np.loadtxt(path, delimiter=",", usecols=(3, 4), unpack=True)
    records.append(v)
records = np.array(records)
n = len(t_s)
dt_s = np.median(np.diff(t_s))
bin_hz = 1 / (n * dt_s)
f_hz = np.fft.rfftfreq(n, dt_s)

# Require complete DFT bins inside a single measured segment. The gaps from range changes
# contribute no bins. This gives 20–100 kHz, 140–980 kHz and 2.02–9.30 MHz.
segments = {}
with curve_path.open() as stream:
    for row in csv.DictReader(stream):
        if row["trace"] == "main optical lock":
            segments.setdefault(row["vector_segment"], []).append(
                (float(row["offset_hz"]), float(row["if_v_per_sqrt_hz"])**2))
power_v2 = np.zeros(len(f_hz))
for vertices in segments.values():
    fx, psd_v2_hz = np.asarray(vertices).T
    for j in np.flatnonzero((f_hz-bin_hz/2 >= fx.min()) & (f_hz+bin_hz/2 <= fx.max())):
        left, right = f_hz[j] - bin_hz/2, f_hz[j] + bin_hz/2
        samples_hz = np.r_[left, fx[(fx>left) & (fx<right)], right]
        power_v2[j] = np.trapz(np.interp(samples_hz, fx, psd_v2_hz), samples_hz)

mask = power_v2 > 0
phase = np.random.default_rng(215).uniform(0, 2*np.pi, size=len(f_hz))
paper_if = np.fft.irfft(n*np.sqrt(power_v2/2) * np.exp(1j*phase), n)
paper_rms_v = np.sqrt(power_v2.sum())
assert np.isclose(paper_if.std(), paper_rms_v, rtol=1e-10)
measured = np.fft.irfft(np.fft.rfft(records-records.mean(axis=1,keepdims=True)) * mask, n)
scope_step_v = np.min(np.diff(np.unique(records[-1])))
fig, (ax, bx) = plt.subplots(2, 1, figsize=(9.5, 5.6), sharex=True, layout="constrained")
t_us = (t_s-t_s[0])*1e6
ax.plot(t_us, measured[-1]*1e3, color="#366c80", lw=1.45, label="Measured FLI 9 · ALL0028, shared bands")
ax.plot(t_us, paper_if*1e3, color="#bd4929", lw=1.5, label="Paper · simulated IF voltage, shared bands")
ax.set(title="A 25 µs mixer capture at the bench voltage scale", ylabel="Mixer IF variation (mV)", ylim=(-245,245))
ax.legend(loc="upper right", frameon=True, fontsize=8)
bx.plot(t_us, paper_if*1e6, color="#bd4929", lw=1.05, label="Simulated analog voltage at 0.19 V/rad")
# This centered ideal digitizer illustrates one extreme of ADC-code alignment. Real noise and
# DC position can also make a small signal toggle between adjacent scope codes.
quantized_v = scope_step_v*np.rint(paper_if/scope_step_v)
bx.plot(t_us, quantized_v*1e6, color="#505663", lw=1.2, ls="--", label="After ideal 8 mV quantization, centered on a code")
bx.set(title=f"Paper trace enlarged · {paper_rms_v*1e6:.0f} µV RMS in the shared bands",
       xlabel="Time into scope record (µs)", ylabel="Mixer IF variation (µV)")
bx.legend(loc="upper right",frameon=True,fontsize=8)
for panel in (ax,bx):
    panel.spines[["top","right"]].set_visible(False)
    panel.set_xlim(0,25)
    panel.grid(alpha=.18)
fig.savefig(out/"paper_scope_time.png",dpi=180)
with (out/"scope_voltage_metrics.csv").open("w") as stream:
    writer=csv.writer(stream)
    writer.writerow(["record","raw_demeaned_rms_V","shared_band_rms_V","shared_band_pp_V"])
    for num,raw,bandpassed in zip(record_ids,records,measured):
        writer.writerow([f"ALL{num:04d}",raw.std(),bandpassed.std(),np.ptp(bandpassed)])
    writer.writerow(["Paper random-phase example","",paper_rms_v,np.ptp(paper_if)])
runs = np.split(np.where(mask)[0],np.flatnonzero(np.diff(np.where(mask)[0])>1)+1)
print("Bands (MHz):",[(round((f_hz[r[0]]-bin_hz/2)/1e6,3),round((f_hz[r[-1]]+bin_hz/2)/1e6,3)) for r in runs])
print("Shared RMS mV:",measured.std(axis=1)*1e3, "paper µV:",paper_rms_v*1e6, "example pp µV:",np.ptp(paper_if)*1e6)
