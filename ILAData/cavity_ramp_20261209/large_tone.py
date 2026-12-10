"""Repeat the coherent-tone test with ±2 MHz FM, the earlier 10% depth example.

This is the small-signal 10% depth scale at 20 MHz red atomic detuning.
The optical response still uses the full inverse detuning in the equations.
Run cavity_ramp.py before this script so the same initial seeds can be used.
"""
import numpy as np
from numba import set_num_threads, get_num_threads
from cavity_ramp import OUT, RAMP_S, HOLD_S, momentum_operators, batch, TONE_HZ

if __name__ == '__main__':
    set_num_threads(min(8,get_num_threads()))
    with np.load(OUT/'results.npz') as baseline:
        fs = float(baseline['sample_rate_hz'])
        phases, seeds = baseline['tone_phase'], baseline['seed']
        final_depth = 1.1*float(baseline['threshold_hz'])
    t = np.arange(round((RAMP_S+HOLD_S)*fs)+1)/fs
    drive = 2e6*np.sin(2*np.pi*TONE_HZ*t+phases[:,None])
    obs, photons, err = batch(drive, np.empty((len(seeds),0)), seeds, fs, 8, final_depth, RAMP_S, *momentum_operators(6))
    assert np.max(err)<2e-5
    np.savez_compressed(OUT/'large_tone.npz', obs=obs, t_s=t[::8], full_photon=photons.astype('f4'), sample_rate_hz=fs)
