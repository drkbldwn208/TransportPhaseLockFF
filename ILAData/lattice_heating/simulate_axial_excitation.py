"""Drive a 10 Er, 741 nm Dy-162 lattice with measured detuning noise.

Usage: python simulate_axial_excitation.py capture1.npz [capture2.npz ...]
Each 2 ms segment starts in the q=0 lowest band. We quote the final excited
population divided by 2 ms, an initial excitation rate in the weak-noise limit.
The lattice is single-particle, one-dimensional, red-detuned by 10 MHz. The
measured optical beat phase is treated as the lattice laser's optical phase.
"""
from pathlib import Path
import sys

import numpy as np
from scipy.linalg import eigh
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyze_lattice_heating import frequency_record, fractional_depth, RECOIL_HZ
from ten_percent_drive import static_bands, DEPTH_ER


def propagate(depth_noise, sample_rate_hz, duration_s=0.002):
    gaps_hz, depth_operator = static_bands(9)
    depth_eigenvalues, rotations = eigh(depth_operator)
    free_half_step = np.exp(-1j*np.pi*gaps_hz/sample_rate_hz)
    drive_phase = -2j*np.pi*DEPTH_ER*RECOIL_HZ/sample_rate_hz

    steps = round(duration_s * sample_rate_hz)
    windows = depth_noise[:len(depth_noise)//steps*steps].reshape(-1, steps)
    if len(windows) == 0:
        raise ValueError("Capture is shorter than one propagation window.")
    psi = np.zeros((len(windows), len(free_half_step)), dtype=complex)
    psi[:, 0] = 1
    # Symmetric splitting: evolve in the static band basis for half a sample,
    # apply the time-dependent depth exactly in its eigenbasis, then finish
    # the static step. Each row is an independent experimental waveform.
    for noise_sample in windows.T:
        depth_basis = (psi * free_half_step) @ rotations
        depth_basis *= np.exp(drive_phase*noise_sample[:, None]*depth_eigenvalues)
        psi = (depth_basis @ rotations.T) * free_half_step
    populations = abs(psi)**2
    np.testing.assert_allclose(populations.sum(axis=1), 1, rtol=0, atol=1e-8)
    return populations[:, 1:].sum(axis=1).mean() * sample_rate_hz/steps, len(windows)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for filename in sys.argv[1:]:
        with np.load(filename) as record:
            iq = record['i_adc_counts'].astype(complex) + 1j*record['q_adc_counts']
            fs_hz = float(record['sample_rate_hz'])
        fm_hz = frequency_record(np.unwrap(np.angle(iq)), fs_hz, 1e6)
        depth_noise = fractional_depth(fm_hz, -10e6)
        print(Path(filename).name)
        for decimation in (4, 2):
            resampled = resample_poly(depth_noise, 1, decimation)[32:-32]
            rate, count = propagate(resampled, fs_hz/decimation)
            print(f"  {fs_hz/decimation/1e6:.3f} MS/s, {count} windows, {rate:.5f} excitations/s")
