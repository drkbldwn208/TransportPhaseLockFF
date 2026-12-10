"""Score fast phase locking in a saved laser I/Q record, relative to its programmed NCO.

Run on the analysis computer: python score_lock.py capture.npz [other.npz ...]
Use the same sample rate, physical LO and optical conditions when comparing settings.
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import welch


def score_lock(path):
    with np.load(path) as data:
        fs_hz = float(data["sample_rate_hz"])
        z = data["i_adc_counts"].astype("complex64")
        z.imag = data["q_adc_counts"]
        if "metadata_json" in data:
            meta = json.loads(str(data["metadata_json"]))
            if meta.get("settings_changed") or int(meta.get("monitor_status", 0)) & 0b1100:
                raise ValueError("Recorder reported a fault or a change in settings.")

    magnitude = abs(z)
    if np.min(magnitude) == 0:
        raise ValueError("Zero I/Q magnitude makes phase ambiguous.")
    increment = np.angle(z[1:] * z[:-1].conj())
    if np.max(abs(increment)) > 0.9 * np.pi:
        print("Phase increments approach Nyquist. Recheck at a higher sample rate.")
    phase = np.empty(len(z), dtype="float64")
    phase[0] = np.angle(z[0])
    phase[1:] = phase[0] + np.cumsum(increment, dtype="float64")
    # Use one preferred phase for the entire record. Do not fit away local drift.
    preferred_rad = np.angle(np.mean(z / magnitude, dtype="complex128"))
    fraction = abs(np.mean(z, dtype="complex128"))**2 / np.mean(magnitude**2, dtype="float64")
    print(f"\n{Path(path).name}   {len(z) / fs_hz:.3f} s   carrier {100*fraction:.2f}%")
    if fs_hz > 600e3:
        f, psd = welch(increment * (fs_hz / (2*np.pi)), fs_hz,
                       nperseg=min(65536, len(increment)))
        in_band = (f >= 200e3) & (f < 300e3)
        # The finite phase difference measures mean frequency over one sample.
        if in_band.any():
            rms_khz = np.sqrt(psd[in_band].sum() * (f[1] - f[0])) / 1e3
            print(f"200–300 kHz frequency noise: {rms_khz:.1f} kHz RMS")
    for window_us in (100, 1000):
        n_samples = round(fs_hz * window_us * 1e-6)
        if n_samples < 2 or len(z) < n_samples:
            continue
        windows = phase[:len(z)//n_samples*n_samples].reshape(-1, n_samples)
        center = windows.mean(axis=1)
        same_branch = preferred_rad + 2*np.pi*np.rint((center-preferred_rad)/(2*np.pi))
        rms_rad = np.sqrt(windows.var(axis=1) + (center-same_branch)**2)
        span_rad = np.ptp(windows, axis=1)
        good = (rms_rad < 0.5) & (span_rad < 2*np.pi)
        joint_best = rms_rad[span_rad < 2*np.pi]
        best = f"{joint_best.min():.3f} rad" if joint_best.size else "no bounded windows"
        print(f"{window_us:4d} µs: {good.sum()}/{len(good)} tight ({100*good.mean():.1f}%), "
              f"best RMS inside one turn = {best}")


if __name__ == "__main__":
    for file in sys.argv[1:]:
        score_lock(file)
