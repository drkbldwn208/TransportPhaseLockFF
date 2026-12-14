"""Compare relative beat stability in RFSoC laser_iq_capture NPZ records.

Run on the analysis computer with NumPy and SciPy, e.g.
    python beat_metrics.py "legacy.npz" "restored.npz" > comparison.csv

The RFSoC DDC already represents the programmed reference as DC. No fitted
frequency, de-rotation or DC subtraction is applied to the coherent fraction.
This is a finite-record projection, including amplitude noise and receiver DC
leakage. Compare matched record lengths, sample rates, reference settings and
optical powers. A narrow carrier at a different frequency scores poorly here.

Phase spectra use every sample, including windings. The slip proxy ignores
ambiguous increments and fades. See flags before using the phase metrics.
"""
import csv
import json
from pathlib import Path
import sys

import numpy as np
from scipy import signal


BANDS_KHZ = [(10, 30), (30, 50), (50, 100), (100, 200), (205, 225),
             (300, 380), (380, 580), (30, 300), (300, 580), (30, 580)]


def windings(phase_rad, reliable):
    """Count moves between lock centers, with ±π/2 entry zones spaced by 2π.

    For example, going past +π and back is insufficient. The next count
    requires reaching +3π/2, and reversal then requires returning to +π/2.
    No transition is inferred across a gap of unreliable I/Q.
    """
    turns = phase_rad / (2*np.pi)
    center = np.rint(turns)
    core = reliable & (abs(turns - center) <= 0.25)
    change = np.diff(center[core])
    if not reliable.all():
        segment = np.cumsum(~reliable, dtype=np.int64)
        change = change[np.diff(segment[core]) == 0]
    return int(np.sum(abs(change)))


def analyze(path):
    """Return one flat dictionary of power, phase and dropout diagnostics."""
    with np.load(path, allow_pickle=False) as record:
        z = record["i_adc_counts"].astype(np.complex64)
        z.imag = record["q_adc_counts"]
        fs_hz = float(record["sample_rate_hz"])
        meta = json.loads(record["metadata_json"].item()) if "metadata_json" in record else {}
    if z.ndim != 1 or len(z) < 128 or not np.isfinite(z).all() or not np.isfinite(fs_hz) or fs_hz <= 0:
        raise ValueError(f"{path} needs finite 1D I/Q, ≥128 samples and a positive sample rate.")
    amplitude = abs(z)
    median = float(np.median(amplitude))
    if median <= 0:
        raise ValueError(f"No usable beat amplitude in {path}")
    mean_z = np.mean(z, dtype=np.complex128)
    coherent = abs(mean_z)**2 / np.mean(amplitude.astype(float)**2)
    # Recenter the angle only. Cumulative phase uses float64 to retain
    # precision even for records containing many thousands of turns.
    angle = np.angle(z * np.exp(-1j*np.angle(mean_z))).astype(float)
    phase = np.unwrap(angle)
    del angle, z
    faded = amplitude < 0.2 * median
    ambiguous = np.r_[False, abs(np.diff(phase)) > 0.8*np.pi]
    valid = ~(faded | ambiguous)
    flags = []
    if meta.get("settings_changed"):
        flags.append("settings_changed")
    if np.any(faded):
        flags.append("amplitude_fades")
    if np.any(ambiguous):
        flags.append("near_pi_step")
    # A nearly vanishing mean leaves no reproducible lock center. 1% is
    # a reporting threshold, not proof of a phase lock above this fraction.
    if coherent < .01:
        flags.append("weak_center")
        wrapped_rms = count = np.nan
    else:
        wrapped = (phase + np.pi) % (2*np.pi) - np.pi
        wrapped_rms = np.sqrt(np.mean(wrapped**2))
        del wrapped
        count = windings(phase, valid)

    # About 8.53 ms per Hann window (117 Hz spectral bins). Remove only
    # each window's linear trend for PSD estimation. Slips contribute power.
    nperseg = min(len(phase), max(128, round(fs_hz / 117.1875)))
    f_hz, psd = signal.welch(phase, fs=fs_hz, nperseg=nperseg, window="hann",
                            detrend="linear", scaling="density")
    df_hz = f_hz[1]
    if df_hz > 1000:
        flags.append("short_record")
    duration_s = len(phase)/fs_hz
    row = dict(file=Path(path).name, reference_alias_hz=meta.get("reference_alias_hz", np.nan),
               duration_s=duration_s, sample_rate_hz=fs_hz, median_iq_counts=median,
               fade_fraction=np.mean(faded), near_pi_steps=int(ambiguous.sum()),
               carrier_fraction=coherent, wrapped_rms_rad=wrapped_rms,
               winding_count=count, windings_per_s=count/duration_s, bin_width_hz=df_hz)
    for low, high in BANDS_KHZ:
        use = (f_hz >= low*1e3) & (f_hz < high*1e3)
        resolved = high*1e3 <= fs_hz/2 and use.sum() >= 3
        row[f"rms_{low}_{high}_kHz_rad"] = np.sqrt(psd[use].sum()*df_hz) if resolved else np.nan
        if not resolved and "incomplete_band" not in flags:
            flags.append("incomplete_band")
    row["flags"] = "|".join(flags) or "ok"
    return row


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python beat_metrics.py record1.npz [record2.npz ...]")
    for index, path in enumerate(sys.argv[1:]):
        result = analyze(path)
        if index == 0:
            writer = csv.DictWriter(sys.stdout, fieldnames=result)
            writer.writeheader()
        writer.writerow(result)
