"""Measure optical FM from the beat phase with the slow lock on and FALC bypassed.

Run with the I/Q directory as an optional positional argument. Each NPZ contains
only the optical beat. Gain uses the drive Vpp in its sidecar note. This gives
a magnitude relative to the nominal voltage, without an electrical phase reference.
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import fft, signal, stats


def optical_fm(path):
    note = path.with_suffix(".txt").read_text()
    match = re.search(r"([\d.]+) kHz modulation, ([\d.]+) mVpp", note)
    if not match:
        raise ValueError(f"Missing drive setting in {path.with_suffix('.txt')}")
    nominal_hz = float(match[1]) * 1000
    drive_vpp = float(match[2]) / 1000
    with np.load(path) as record:
        fs_hz = float(record["sample_rate_hz"])
        z = record["i_adc_counts"].astype(complex)
        z.imag = record["q_adc_counts"]
        metadata = json.loads(str(record["metadata_json"]))
    if metadata["settings_changed"] or metadata["monitor_status"] & 0b1100:
        raise ValueError(f"Settings changed or recorder reported data loss in {path}")
    magnitude = abs(z)
    step_rad = np.angle(z[1:] * z[:-1].conj())

    # Search the native 4 Hz bins near the drive. The Hann taper suppresses
    # leakage from the large low-frequency detuning in this partially locked beat.
    window = signal.windows.hann(len(step_rad), sym=False)
    spectrum = abs(fft.rfft(window * (step_rad - step_rad.mean()), n=len(z)))
    freq_hz = fft.rfftfreq(len(z), 1 / fs_hz)
    near = np.flatnonzero(abs(freq_hz - nominal_hz) <= 100)
    peak_bin = near[np.argmax(spectrum[near])]
    coarse_hz = freq_hz[peak_bin]
    separation_hz = abs(freq_hz - coarse_hz)
    background = np.median(spectrum[(separation_hz > 100) & (separation_hz <= 2000)])
    line_above_background_db = 20 * np.log10(spectrum[peak_bin] / background)

    # Split into 10 ms blocks. Their phase slope (against one common clock) gives
    # the sub-bin frequency correction. Each block uses every phase increment.
    ns = round(0.010 * fs_hz)
    block_slices = [slice(a, min(a + ns, len(step_rad))) for a in range(0, len(step_rad), ns)
                    if min(ns, len(step_rad) - a) >= ns // 2]
    centers_s = np.array([(s.start + s.stop) / (2 * fs_hz) for s in block_slices])

    def block_phasors(f_hz):
        # Column of unit phasors at increment midpoints. For these thousands of
        # cycles per block, the counter-rotating sinusoid averages away.
        rotation = np.exp(-2j * np.pi * f_hz * (np.arange(ns) + 0.5) / fs_hz)
        values = []
        for s in block_slices:
            block = step_rad[s]
            peak = 2 * np.mean((block - block.mean()) * rotation[:len(block)])
            values.append(peak * np.exp(-2j * np.pi * f_hz * s.start / fs_hz))
        return np.asarray(values)

    phase_rad = np.unwrap(np.angle(block_phasors(coarse_hz)))
    slope = stats.linregress(centers_s, phase_rad)
    fitted_hz = coarse_hz + slope.slope / (2 * np.pi)
    # A phase sinusoid beta*cos(2*pi*f*t) has FM peak f*beta in Hz. Divide
    # the measured increments by the exact discrete difference magnitude.
    fm_scale_hz_per_rad = fitted_hz / (2 * np.sin(np.pi * fitted_hz / fs_hz))
    fm_blocks_hz = block_phasors(fitted_hz) * fm_scale_hz_per_rad
    block_sizes = np.array([s.stop - s.start for s in block_slices])
    fm_peak_hz = abs(np.average(fm_blocks_hz, weights=block_sizes))
    gain_scale = 2 / (drive_vpp * 1e6)
    return dict(
        file=path.name, capture_start_utc=metadata["capture_start_utc"], nominal_hz=nominal_hz,
        fitted_hz=fitted_hz, fitted_frequency_slope_se_hz=slope.stderr / (2 * np.pi),
        drive_nominal_vpp=drive_vpp, phase_peak_rad=fm_peak_hz / fitted_hz, fm_peak_hz=fm_peak_hz,
        gain_nominal_mhz_per_v=fm_peak_hz * gain_scale,
        block_gain_sd_mhz_per_v=np.std(abs(fm_blocks_hz), ddof=1) * gain_scale,
        block_count=len(block_slices), block_duration_s=ns / fs_hz,
        line_to_nearby_median_bin_db=line_above_background_db,
        iq_min_adc_counts=magnitude.min(), iq_median_adc_counts=np.median(magnitude),
        max_abs_step_rad=np.max(abs(step_rad)), fs_hz=fs_hz, duration_s=len(z) / fs_hz,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?",
                        default=Path.home() / "Downloads" / "laser_iq_records")
    args = parser.parse_args()
    paths = sorted(args.directory.glob("slow lock only with * kHz EOM mode*20261208_*.npz"))
    if not paths:
        parser.error(f"No December 8 EOM sweep files in {args.directory}")
    rows = pd.DataFrame([optical_fm(path) for path in paths])
    out = Path(__file__).resolve().parent
    rows.to_csv(out / "iq_drive_per_record.csv", index=False)
    summary = rows.groupby("nominal_hz").agg(
        records=("file", "size"), mean_fitted_hz=("fitted_hz", "mean"),
        mean_fm_peak_hz=("fm_peak_hz", "mean"), mean_phase_peak_rad=("phase_peak_rad", "mean"),
        mean_gain_nominal_mhz_per_v=("gain_nominal_mhz_per_v", "mean"),
        repeat_gain_sd_mhz_per_v=("gain_nominal_mhz_per_v", "std"),
        mean_block_gain_sd_mhz_per_v=("block_gain_sd_mhz_per_v", "mean"),
    )
    summary["ratio_to_historical_1p464_mhz_per_v"] = summary.mean_gain_nominal_mhz_per_v / 1.464
    summary.to_csv(out / "iq_drive_per_frequency.csv")
    print(summary.to_string(float_format=lambda value: f"{value:.4f}"))


if __name__ == "__main__":
    main()
