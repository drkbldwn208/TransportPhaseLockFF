"""Measure how much of the wide beat comes from slow drift and from 340 kHz FM.

Signed frequency is in the recorded complex baseband convention. D=6 aliases
the frequency excursions, so the optical frequency analysis uses D=4 and D=5.
Run with the original captures in ~/Downloads.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d


def beat_spectrum(iq, fs_hz):
    # Equal 1 kHz bins across capture rates. Keep DC to include carrier power.
    f, s = signal.welch(iq, fs_hz, nperseg=round(fs_hz / 1000),
                         return_onesided=False, detrend=False)
    f, s = np.fft.fftshift(f), np.fft.fftshift(s).astype(float)
    s /= s.sum() * (f[1] - f[0])
    cumulative = np.cumsum(s)
    edges = np.interp([0.05, 0.95], cumulative / cumulative[-1], f)
    return f, s, np.diff(edges)[0]


def remove_fm(iq, frequency_hz, component_hz, fs_hz, kind):
    sos = signal.butter(4, component_hz, fs=fs_hz, btype=kind, output="sos")
    selected_hz = signal.sosfiltfilt(sos, frequency_hz)
    phase_rad = np.r_[0, np.cumsum(selected_hz)] * (2 * np.pi / fs_hz)
    return iq * np.exp(-1j * phase_rad)


folder = Path.home() / "Downloads"
fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
ax_time, ax_rf, ax_fm, ax_windows = axes.flat
colors = {4: "#175c8b", 5: "#cc5627"}

for d in (4, 5):
    path, = folder.glob(f"slow lock flat top beat*_D{d}_*.npz")
    with np.load(path) as record:
        fs = float(record["sample_rate_hz"])
        iq = record["i_adc_counts"] + 1j * record["q_adc_counts"]
    frequency = np.angle(iq[1:] * iq[:-1].conj()).astype(float) * fs / (2*np.pi)
    # Exclude 2 ms at both ends from all spectral comparisons to avoid
    # forward/backward filter transients. No phase or frequency detrending.
    trim = slice(round(.002 * fs), -round(.002 * fs))
    for label, band, kind, color in (
            ("Measured", None, None, "#175c8b"),
            ("Remove FM below 10 kHz", 10e3, "lowpass", "#cc5627"),
            ("Remove FM at 320–360 kHz", [320e3, 360e3], "bandpass", "#00846d")):
        corrected = iq if band is None else remove_fm(iq, frequency, band, fs, kind)
        f, s, width = beat_spectrum(corrected[trim], fs)
        print(f"D={d}   {label:30}   central 90% width {width/1e6:.3f} MHz")
        if d == 4:
            smooth = gaussian_filter1d(s, 12)  # 12 kHz for display only
            ax_rf.plot(f/1e6, 10*np.log10(smooth*1e6), color=color, label=label)
        del corrected

    if d == 4:
        start = round(0.100 * fs)
        n = round(20e-6 * fs)
        t_us = (np.arange(n) + .5) * 1e6 / fs
        ax_time.plot(t_us, frequency[start:start+n]/1e6, color=colors[d], lw=1.6)

    # Resolve low frequencies with long windows on an anti-aliased copy.
    fs_low = 120_000
    low = signal.resample_poly(frequency, 1, round(fs/fs_low))
    f, s = signal.welch(low, fs_low, nperseg=12000)
    sel = (f >= 10) & (f < 6e3)
    ax_fm.loglog(f[sel], np.sqrt(s[sel]), color=colors[d], alpha=.84, label=f"D={d}")
    f, s = signal.welch(frequency, fs, nperseg=round(.008*fs))
    sel = (f >= 6e3) & (f <= 1.2e6)
    ax_fm.loglog(f[sel], np.sqrt(s[sel]), color=colors[d], alpha=.84)
    total = np.sum(s)
    print(f"D={d}   330–350 kHz FM variance fraction "
          f"{s[(f >= 330e3) & (f < 350e3)].sum()/total:.4f}")

    # Optical bandwidth per millisecond, using 32 kHz Fourier bins inside it.
    n = round(fs * 1e-3)
    seg = round(fs / 32e3)
    windows = iq.reshape(-1, n)
    f, s = signal.welch(windows, fs, nperseg=seg, noverlap=0,
                        return_onesided=False, detrend=False, axis=1)
    f, s = np.fft.fftshift(f), np.fft.fftshift(s, axes=1)
    widths_mhz = []
    for spectrum in s:
        cum = np.cumsum(spectrum, dtype=float)
        edges = np.interp([.05, .95], cum/cum[-1], f)
        widths_mhz.append((edges[1] - edges[0])/1e6)
    ax_windows.plot(np.arange(len(s)) + .5, widths_mhz, color=colors[d], lw=.9,
                    label=f"D={d}, separate record")

ax_time.set(xlabel="Time from 100 ms into D=4 record (µs)",
            ylabel="Baseband frequency offset (MHz)", title="The beat reverses direction every ~1.47 µs")
ax_rf.set(xlim=(-3.5, 3.5), ylim=(-39, 3), xlabel="Beat offset (MHz)",
          ylabel="Power density (dB re 1/MHz)", title="Measured beat and offline removal of selected FM")
ax_rf.legend(fontsize=9)
ax_fm.set(xlabel="FM Fourier frequency (Hz)", ylabel="Frequency noise (Hz/√Hz)",
          title="A 340 kHz oscillation dominates both records")
ax_fm.legend(fontsize=9)
ax_windows.set(xlabel="Time within each record (ms)", ylabel="90%-power beat width (MHz)",
               ylim=(0, 5.1), title="The beat remains broad in every 1 ms window")
ax_windows.legend(fontsize=9, loc="lower left")
for ax in axes.flat:
    ax.grid(True, alpha=.23)
fig.savefig(Path(__file__).with_name("flat_top_fm.png"), dpi=170)
