"""Inspect the mixer/FALC acquisition captures ALL0022--24.

Keep the scope's recorded voltage/probe calibration. Each record spans only
100 us: spectra describe fast waveform content, not long-term lock stability.
Single mixer quadrature cannot uniquely recover signed/unwrapped phase.
No source CSVs, FPGA code, notebooks, or hardware settings are modified.
"""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

SOURCE = Path("/media/levlabcukomen/3FB4-E9C2")
OUTPUT = Path(__file__).resolve().parent
LABELS = ["CH1: FPGA frequency error", "CH2: compensation output",
          "CH3: mixer IF", "CH4: FALC MON"]
COLORS = ["#b07800", "#087f9a", "#ad368d", "#268342"]


def read_capture(number):
    channels, metadata, sources = [], [], []
    for ch in range(1, 5):
        path = SOURCE / f"ALL{number:04d}" / f"F{number:04d}CH{ch}.CSV"
        with path.open() as handle:
            rows = list(csv.reader(handle))
        meta = {r[0]: r[1] for r in rows if r[0]}
        data = np.array([[float(r[3]), float(r[4])] for r in rows])
        assert len(data) == int(float(meta["Record Length"])) == 2500
        assert np.isfinite(data).all()
        np.testing.assert_allclose(np.diff(data[:, 0]), float(meta["Sample Interval"]),
                                   rtol=1e-7, atol=1e-12)
        if channels:
            np.testing.assert_allclose(data[:, 0], channels[0][:, 0], atol=1e-12)
        channels.append(data)
        metadata.append(meta)
        sources.append(dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    return channels[0][:, 0], np.column_stack([c[:, 1] for c in channels]), metadata, sources


def affine_fit(x, y):
    gain, offset = np.polyfit(x, y, 1)
    residual = y - gain*x - offset
    return dict(gain=float(gain), offset_V=float(offset),
                residual_rms_V=float(np.std(residual)),
                r_squared=float(1-np.var(residual)/np.var(y)))


def lag_fit(x, y, dt_s, maximum_lag_s=2e-6):
    """Positive lag means y follows x. A correlation lag is NOT loop delay."""
    fits = []
    for lag in range(-round(maximum_lag_s/dt_s), round(maximum_lag_s/dt_s)+1):
        if lag > 0:
            xx, yy = x[:-lag], y[lag:]
        elif lag < 0:
            xx, yy = x[-lag:], y[:lag]
        else:
            xx, yy = x, y
        fits.append(dict(lag_s=lag*dt_s, **affine_fit(xx, yy)))
    return max(fits, key=lambda a: a["r_squared"]), fits


def main():
    captures = {n: read_capture(n) for n in (22, 23, 24)}
    results = []
    plt.rcParams.update({"font.size": 10, "axes.grid": True, "grid.alpha": .22})

    for number, (time_s, voltage, metadata, sources) in captures.items():
        dt_s = float(metadata[0]["Sample Interval"])
        fs_hz = 1/dt_s
        channels = []
        for ch, y in enumerate(voltage.T):
            levels, counts = np.unique(y, return_counts=True)
            frequency_hz, psd = signal.periodogram(y, fs_hz, window="hann", scaling="density")
            peaks, _ = signal.find_peaks(psd)
            useful = peaks[(frequency_hz[peaks] >= 20e3) & (frequency_hz[peaks] <= 2e6)]
            useful = sorted(useful, key=lambda p: psd[p], reverse=True)[:5]
            channels.append(dict(channel=ch+1, mean_V=float(y.mean()), rms_about_mean_V=float(y.std()),
                                 min_V=float(y.min()), max_V=float(y.max()),
                                 quantization_V=float(np.min(np.diff(levels))),
                                 probe_factor=float(metadata[ch]["Probe Atten"]),
                                 minimum_fraction=float(np.mean(y == y.min())),
                                 maximum_fraction=float(np.mean(y == y.max())),
                                 largest_bin_fraction=float(counts.max()/len(y)),
                                 prominent_features_Hz=[float(frequency_hz[p]) for p in useful]))
        mixer, mon, compensation = voltage[:, 2], voltage[:, 3], voltage[:, 1]
        falc_fit, _ = lag_fit(mixer, mon, dt_s)
        compensation_fit, _ = lag_fit(mon, compensation, dt_s)
        f, spectrum = signal.periodogram(mixer, fs_hz, window="hann")
        mask = (f >= 20e3) & (f <= 2e6)
        index = np.flatnonzero(mask)[np.argmax(spectrum[mask])]
        window = signal.windows.hann(len(time_s), sym=False)
        fourier = np.fft.rfft((voltage-voltage.mean(axis=0))*window[:, None], axis=0)
        ratios = [fourier[index, 3]/fourier[index, 2], fourier[index, 1]/fourier[index, 3]]
        results.append(dict(capture=number, samples=len(time_s), dt_s=dt_s,
                            duration_s=float(len(time_s)*dt_s), channels=channels, sources=sources,
                            falc_affine_fit=affine_fit(mixer, mon), falc_best_lag_fit=falc_fit,
                            compensation_affine_fit=affine_fit(mon, compensation),
                            compensation_best_lag_fit=compensation_fit,
                            dominant_fast_feature_hz=float(f[index]),
                            at_fast_feature=dict(mon_per_mixer_magnitude=float(abs(ratios[0])),
                                                 mon_per_mixer_phase_deg=float(np.angle(ratios[0], deg=True)),
                                                 compensation_per_mon_magnitude=float(abs(ratios[1])),
                                                 compensation_per_mon_phase_deg=float(np.angle(ratios[1], deg=True)))))

    # Identical axes across records make the relative signal sizes visible.
    for name, xlimit in [("overview", (0, 100)), ("fast_detail", (20, 40))]:
        fig, axes = plt.subplots(4, 3, figsize=(14, 9), sharex=True, sharey="row", layout="constrained")
        for col, (number, (t, v, _, _)) in enumerate(captures.items()):
            t_us = (t-t[0])*1e6
            for ch in range(4):
                ax = axes[ch, col]
                scale = 1000 if ch in (0, 2) else 1
                ax.plot(t_us, v[:, ch]*scale, color=COLORS[ch], lw=.85)
                ax.set_xlim(*xlimit)
                if col == 0:
                    ax.set_ylabel(LABELS[ch]+("\nVoltage (mV)" if scale == 1000 else "\nVoltage (V)"))
                if ch == 0:
                    ax.set_title(f"ALL{number:04d}")
                if ch == 3:
                    ax.set_xlabel("Time from start of saved record (us)")
        fig.suptitle("Mixer/FALC capture, FPGA gain 0.05; both analog controllers set to P\n"
                     "25 MS/s, 100 us records; scope quantization: CH1 4 mV, CH2/4 200 mV, CH3 8 mV", fontsize=13)
        fig.savefig(OUTPUT/f"{name}.png", dpi=170, bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(2, 3, figsize=(13, 6), sharex=True, sharey="row", layout="constrained")
    for col, (number, (t, v, _, _)) in enumerate(captures.items()):
        for row, ch in enumerate((2, 3)):
            axes[row, col].plot((t-t[0])*1e6, v[:, ch], color=COLORS[ch], lw=.9)
            axes[row, col].set_xlim(20, 40)
            if col == 0:
                axes[row, col].set_ylabel(LABELS[ch]+" (V)")
            if row == 0:
                axes[row, col].set_title(f"ALL{number:04d}")
            else:
                axes[row, col].set_xlabel("Time in saved record (us)")
    fig.suptitle("Fast phase-detector motion: MON follows mixer IF, without an obvious hard voltage limit\n"
                 "Recorded voltages; CH4 quantization is 0.2 V/sample", fontsize=13)
    fig.savefig(OUTPUT/"mixer_mon_time.png", dpi=170, bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(2, 3, figsize=(14, 7), sharex=True, sharey="row", layout="constrained")
    for col, (number, (_, v, meta, _)) in enumerate(captures.items()):
        fs_hz = 1/float(meta[0]["Sample Interval"])
        for row, ch in enumerate((2, 3)):
            f, psd = signal.periodogram(v[:, ch], fs_hz, window="hann", scaling="density")
            axes[row, col].semilogx(f[1:]/1e3, 10*np.log10(np.maximum(psd[1:], 1e-30)), color=COLORS[ch])
            axes[row, col].set_xlim(10, 3000)
            if col == 0:
                axes[row, col].set_ylabel(LABELS[ch]+"\nPSD [dB re 1 V^2/Hz]")
            if row == 0:
                axes[row, col].set_title(f"ALL{number:04d}")
            else:
                axes[row, col].set_xlabel("Fourier frequency (kHz)")
    fig.suptitle("Matching fast structure in mixer IF and FALC MON\n"
                 "100 us Hann periodograms, 10 kHz bin spacing; not phase PSDs or loop transfer functions", fontsize=13)
    fig.savefig(OUTPUT/"spectra.png", dpi=170)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5), sharex=True, sharey=True, layout="constrained")
    for ax, (number, (_, v, _, _)), result in zip(axes, captures.items(), results):
        ax.scatter(v[:, 2]*1000, v[:, 3], s=6, alpha=.12, color=COLORS[3])
        fit = result["falc_affine_fit"]
        x = np.linspace(-.18, .18, 100)
        ax.plot(x*1000, fit["gain"]*x+fit["offset_V"], color="black", lw=1)
        ax.set(xlabel="Mixer IF (mV)", title=f"ALL{number:04d}: zero-lag slope {fit['gain']:.2f} V/V")
    axes[0].set_ylabel("FALC MON (V)")
    fig.suptitle("FALC MON versus mixer: broadly proportional, without clear clipping plateaus\n"
                 "Quantization and channel delay broaden the relationship; MON-to-EOM calibration is unknown", fontsize=12)
    fig.savefig(OUTPUT/"mixer_mon.png", dpi=170)
    plt.close(fig)

    # A normalized illustration, not an estimate of the actual laser frequency.
    # Large phase motion at high frequency can be attenuated strongly by the
    # 4.1667 us frequency-estimation aperture and sampled sparsely by Python.
    aperture_s = 1024/245.76e6
    for result in results:
        f = result["dominant_fast_feature_hz"]
        result["ideal_frequency_boxcar_magnitude_at_feature"] = float(abs(np.sinc(f*aperture_s)))
    document = dict(user_settings="FPGA gain 0.05; FALC flat filters; compensation enabled, P branch only; settings unchanged between records.",
                    limitations=["Only 100 us per trace; no slow frequency distribution or hold-duration estimate.",
                                 "All probe factors are 1 in these files; yesterday CH3 was configured as 10.",
                                 "The MON waveform alone does not establish the actual EOM drive limit or Hz/V tuning.",
                                 "A scalar sinusoidal mixer output does not uniquely encode signed phase/frequency.",
                                 "Spectral peaks may be phase slips, modulation, ringing, or a mixture; no injected excitation here.",
                                 "CH1 has 4 mV sample quantization; analog zero and current volts/Hz are not independently measured.",
                                 "ALL0022 scope setup says acquisition running; ALL0023/24 stopped. Cross-channel simultaneity of ALL0022 is not guaranteed."],
                    captures=results)
    (OUTPUT/"metrics.json").write_text(json.dumps(document, indent=2)+"\n")
    for r in results:
        print(json.dumps({k: v for k, v in r.items() if k not in ("sources", "channels")}, indent=2))


if __name__ == "__main__":
    main()
