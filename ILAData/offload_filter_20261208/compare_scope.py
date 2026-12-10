"""Measure the electrical change when bypassing the MON-to-piezo input filter."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def transfer(x, y):
    """Complex voltage ratio from simultaneous windowed Fourier coefficients."""
    return np.vdot(x, y) / np.vdot(x, x)


root = Path("/media/levlabcukomen/0123-4567")
fig, axes = plt.subplots(1, 2, figsize=(10, 4.1), layout="constrained")
measurements = {}
bands_khz = [(2, 6), (8, 12), (14, 22), (24, 38), (40, 58), (62, 78),
             (82, 98), (104, 128), (136, 160), (172, 194), (202, 218),
             (224, 248), (258, 294), (310, 344), (350, 384)]

for records, label, color in ((range(18, 22), "Filter in", "#17669a"),
                              (range(22, 26), "Bypassed", "#c25a2c")):
    spectra = []
    for k in records:
        folder = root / f"ALL{k:04d}"
        channels = [np.loadtxt(folder / f"F{k:04d}CH{ch}.CSV", delimiter=",",
                               usecols=(3, 4)) for ch in range(1, 5)]
        t_s = channels[0][:, 0]
        assert all(np.array_equal(v[:, 0], t_s) for v in channels)
        dt_s = np.mean(np.diff(t_s))
        assert len(t_s) == 2500 and np.isclose(dt_s, 2e-7, atol=1e-12)
        voltage = np.stack([v[:, 1] for v in channels])
        window = np.hanning(len(t_s))
        spectra.append(np.fft.rfft((voltage - voltage.mean(axis=1, keepdims=True))*window))

    spectra = np.stack(spectra)
    f_khz = np.fft.rfftfreq(len(t_s), dt_s) / 1e3
    for (output, drive), ax in zip(((2, 4), (4, 3)), axes):
        ratios, centers, coherences = [], [], []
        for low, high in bands_khz:
            select = (f_khz >= low-1e-6) & (f_khz <= high+1e-6)
            x, y = spectra[:, drive-1, select], spectra[:, output-1, select]
            h = transfer(x, y)
            ratios.append(abs(h))
            coherences.append(abs(np.vdot(x, y))**2 /
                              (np.vdot(x, x).real * np.vdot(y, y).real))
            centers.append(np.mean(f_khz[select]))
            if (low, high) == (202, 218):
                print(label, f"CH{output}/CH{drive}", abs(h), np.angle(h, deg=True))
        measurements[label, output] = np.array(ratios), np.array(coherences)

# High controller input impedance, capacitor removed by the bypass switch.
# The two probes measure opposite sides of the filter's series resistor.
frequency_khz = np.geomspace(3, 400, 500)
omega = 2 * np.pi * frequency_khz * 1e3
r_ohm, c_f, source_ohm = 121, 100e-9, 50
pole_rc = 1 + 1j * omega * r_ohm * c_f
pole_total = 1 + 1j * omega * (r_ohm + source_ohm) * c_f
for ax, output, model in zip(axes, [2, 4], [1/pole_rc, pole_rc/pole_total]):
    filtered, coh_in = measurements["Filter in", output]
    bypassed, coh_out = measurements["Bypassed", output]
    keep = np.minimum(coh_in, coh_out) > .25  # Filtered CH2 is near the ADC floor.
    ax.semilogx(frequency_khz, 20*np.log10(abs(model)), color="#17669a",
                label="121 Ω, 100 nF, 50 Ω source")
    ax.semilogx(np.asarray(centers)[keep], 20*np.log10((filtered/bypassed)[keep]), "o",
                ms=5, color="#af4c22", label="Scope, filter in / bypassed")
axes[0].set(title="Compensation output relative to MON", ylabel="Change with filter inserted (dB)")
axes[1].set(title="MON relative to mixer", ylim=(-4.0,.5))
for ax in axes:
    ax.set(xlabel="Frequency (kHz)")
    ax.axvline(210, color=".5", ls=":", lw=1)
    ax.legend(frameon=False)
    ax.grid(which="both", alpha=.19)
fig.savefig(Path(__file__).with_name("scope_filter_ratios.png"), dpi=175)
