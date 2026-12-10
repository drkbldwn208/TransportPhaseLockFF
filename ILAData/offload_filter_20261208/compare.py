"""Compare residual Matisse beat phase with the 10 kHz compensation-input RC in/out."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal


def translated_coherence(fm_hz, fs_hz, high_hz, partner_hz, mirrored):
    # Each 4 ms interval provides an independent pair of complex tone amplitudes.
    # Global time retains inter-block phase; subtract means to test shared changes.
    n = round(.004 * fs_hz)
    n_used = (len(fm_hz) // n) * n
    t_s = np.arange(n_used) / fs_hz
    window = signal.windows.hann(n, sym=False)

    def amplitudes(f_hz):
        mixed = fm_hz[:n_used] * np.exp(-2j * np.pi * f_hz * t_s)
        values = (mixed.reshape(-1, n) * window).sum(axis=1)
        return values - values.mean()

    a, b = amplitudes(high_hz), amplitudes(partner_hz)
    if mirrored:
        b = b.conj()
    return abs(np.vdot(a, b))**2 / (np.vdot(a, a).real * np.vdot(b, b).real)


folder = Path.home() / "Downloads"
fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), layout="constrained")
spectra = {True: [], False: []}
for path in sorted(folder.glob("FLI 9 compensation PI low-passed*_20261208_*.npz")):
    note = path.with_suffix(".txt").read_text()
    filtered = "with a 10kHz low-pass" in note
    assert filtered or "without a 10kHz low-pass" in note
    with np.load(path) as record:
        fs_hz = float(record["sample_rate_hz"])
        z = record["i_adc_counts"].astype(complex)
        z.imag = record["q_adc_counts"]

    step_rad = np.angle(z[1:] * z[:-1].conj())
    f_hz, ps = signal.welch(step_rad, fs_hz, nperseg=round(fs_hz * .016))
    # Invert the exact discrete phase-difference response, excluding DC.
    f_hz = f_hz[1:]
    phase_psd = ps[1:] / (2 * np.sin(np.pi * f_hz / fs_hz))**2
    spectra[filtered].append(phase_psd)
    # Anti-alias before reducing the rate for the cross-frequency measurement.
    fm_hz = signal.resample_poly(step_rad * fs_hz / (2*np.pi), 1, 16)
    f0_hz = 209750
    f1_hz = 240000 - f0_hz
    f2_hz = 100001.65 - f1_hz
    print(path.stem, "carrier fraction", round(abs(z.mean())**2/np.mean(abs(z)**2), 4),
          "squared coherence (30.25, 69.75 kHz)",
          round(translated_coherence(fm_hz, fs_hz/16, f0_hz, f1_hz, True), 3),
          round(translated_coherence(fm_hz, fs_hz/16, f0_hz, f2_hz, False), 3))

for filtered, label, color in ((False, "Bypassed", "#c25a2c"), (True, "10 kHz filter", "#17669a")):
    assert len(spectra[filtered]) == 2
    ps = np.mean(spectra[filtered], axis=0)
    # Average power in 1 kHz intervals for the wide view; show native bins at right.
    f_khz = f_hz / 1e3
    edges = np.arange(5, 502)
    summed, _ = np.histogram(f_khz, edges, weights=ps)
    count, _ = np.histogram(f_khz, edges)
    axes[0].semilogx(edges[:-1]+.5, 10*np.log10(summed/count), color=color, label=label)
    sel = (f_khz > 205) & (f_khz < 213)
    axes[1].plot(f_khz[sel], 10*np.log10(ps[sel]), color=color, label=label)
axes[0].set(title="Residual beat phase with FLI 9", xlim=(10, 500), ylim=(-66, -24),
            xlabel="Fourier frequency (kHz)", ylabel="Phase PSD (dB re 1 rad²/Hz)")
axes[1].set(title="The 209.75 kHz line persists", xlim=(205, 213), ylim=(-62, -21),
            xlabel="Fourier frequency (kHz)")
for ax in axes:
    ax.grid(alpha=.22)
    ax.legend(frameon=False)
fig.savefig(Path(__file__).with_name("phase_psd.png"), dpi=165)
