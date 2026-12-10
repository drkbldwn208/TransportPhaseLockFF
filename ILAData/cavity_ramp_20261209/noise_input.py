"""Replay the measured Matisse–reference beat FM in the cavity simulation.

The optical sign assumes that raising the beat raises the pump frequency.
The RFDC captures contain no independent reference-laser noise measurement.
Both detunings should receive the *same* frequency-noise sample in Hz.
"""
from pathlib import Path

import numpy as np
from scipy.signal import butter, resample_poly, sosfiltfilt, welch


SAMPLE_RATE_HZ = 3_840_000
LOWPASS_HZ = 1_000_000
STEMS = (
    "FLI 6 FLD 7 with RP_ch0_D4_20261209_035038_601927",
    "FLI 6 FLD 7 with RP_ch0_D4_20261209_035418_728182",
)


def capture_paths(directory=None):
    if directory is None:
        directory = Path.home() / "Downloads" / "laser_iq_records"
    return [Path(directory) / (stem + ".npz") for stem in STEMS]


def frequency_noise_hz(path):
    """One contiguous, zero-mean, band-limited record at SAMPLE_RATE_HZ."""
    with np.load(path) as record:
        iq = record["i_adc_counts"].astype(complex) + 1j*record["q_adc_counts"]
        fs_hz = float(record["sample_rate_hz"])
    if fs_hz != 4*SAMPLE_RATE_HZ:
        raise ValueError(f"Expected these D4 I/Q captures at 15.36 MS/s, got {fs_hz:g} Hz.")
    phase_steps_rad = np.angle(iq[1:] * iq[:-1].conj())
    if np.max(np.abs(phase_steps_rad)) > .95*np.pi:
        raise ValueError("Phase steps approach Nyquist; check beat aliasing or signal loss.")
    freq_hz = phase_steps_rad * fs_hz / (2*np.pi)
    sos = butter(6, LOWPASS_HZ, fs=fs_hz, output="sos")
    filtered_hz = sosfiltfilt(sos, freq_hz)
    reduced_hz = resample_poly(filtered_hz, 1, 4)[512:-512]
    # Specify the experimental mean detuning externally. Keep measured drifts,
    # phase slips and all correlations between samples inside each record.
    return reduced_hz - reduced_hz.mean()


if __name__ == "__main__":
    for path in capture_paths():
        noise_hz = frequency_noise_hz(path)
        f_hz, psd = welch(noise_hz, SAMPLE_RATE_HZ, nperseg=65536)
        print(path.name, f"{len(noise_hz)/SAMPLE_RATE_HZ:.5f} s, "
              f"{np.std(noise_hz)/1e3:.2f} kHz RMS")
        for lo_hz, hi_hz in [(0, 1e4), (1e4, 5e4), (5e4, 3e5), (3e5, 1e6)]:
            band = (f_hz >= lo_hz) & (f_hz < hi_hz)
            rms_hz = np.sqrt(psd[band].sum()*(f_hz[1]-f_hz[0]))
            print(f"  {lo_hz/1e3:g}–{hi_hz/1e3:g} kHz: {rms_hz/1e3:.2f} kHz RMS")
