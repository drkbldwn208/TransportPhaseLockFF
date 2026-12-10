"""Compare the same eight shots with 1 and 3 MHz frequency-noise bandwidth.

The centre detunings are varied independently of the noise extraction. All
runs use the same 15.36 MS/s optical-frequency and cavity integration grid.
Reproduce with python bandwidth_check.py after running cavity_ramp.py.
For the original -10 MHz cavity and 5–10% checkerboard release, run
python bandwidth_check.py --bragg. Its outputs use separate filenames.
"""
from pathlib import Path
import argparse
import numpy as np
from scipy.signal import butter, sosfiltfilt
from numba import set_num_threads

from cavity_ramp import (ATOM_HZ, RAMP_S, HOLD_S, ER_HZ, batch,
                         momentum_operators, threshold_hz)
from noise_input import capture_paths


ROOT = Path(__file__).resolve().parent
FS_HZ = 15_360_000
LP_HZ = (0, 1_000_000, 3_000_000)
DETUNINGS_HZ = (-1_000_000., -2_000_000.)


def read_shots(saved_starts, shot_length):
    # The original analysis removed 512 samples AFTER 4:1 decimation.
    starts = 4*saved_starts + 4*512
    drives = np.zeros((3, 2*len(starts), shot_length))
    for file_index, path in enumerate(capture_paths()):
        with np.load(path) as capture:
            assert float(capture["sample_rate_hz"]) == FS_HZ
            iq = capture["i_adc_counts"].astype(complex) + 1j*capture["q_adc_counts"]
        step_rad = np.angle(iq[1:]*iq[:-1].conj())
        assert abs(step_rad).max() < .95*np.pi
        fm_hz = step_rad * (FS_HZ/(2*np.pi))
        for band, cutoff in enumerate(LP_HZ[1:], 1):
            smooth = sosfiltfilt(butter(6, cutoff, fs=FS_HZ, output="sos"), fm_hz)
            smooth -= smooth[2048:-2048].mean()
            for n, start in enumerate(starts):
                j = file_index*len(starts)+n
                drives[band,j] = smooth[start:start+shot_length]
    return drives


def main(detunings_hz, pump_ratio, output_name):
    set_num_threads(3)
    with np.load(ROOT/"results.npz") as nominal:
        choose = np.array([0, 5, 10, 15])  # four disjoint shots per recording
        starts = nominal["start_indices"][choose]
        seed = nominal["seed"][np.r_[choose, choose+16]]
    t_s = np.arange(round((RAMP_S+HOLD_S)*FS_HZ)+1)/FS_HZ
    drives = read_shots(starts, len(t_s))
    print("RMS FM (Hz), clean / narrow / wide", np.sqrt(np.mean(drives**2,axis=(1,2))))
    hold = t_s >= RAMP_S
    middle_hold = (t_s>RAMP_S+30e-6) & (t_s<t_s[-1]-30e-6)
    ops = momentum_operators(6)
    no_vacuum = np.empty((len(seed),0))
    metrics = np.zeros((len(detunings_hz),len(drives),len(seed),6))
    for d, detuning in enumerate(detunings_hz):
        depth = pump_ratio*threshold_hz(6,ATOM_HZ,detuning)
        print(f"shifted detuning {detuning/1e6:+g} MHz, full pump depth {depth/ER_HZ:.4f} Er",flush=True)
        for b, drive in enumerate(drives):
            traces, photon, drift = batch(drive,no_vacuum,seed,FS_HZ,32,
                                         depth,RAMP_S,*ops,ATOM_HZ,detuning)
            assert drift.max()<2.e-5
            out = metrics[d,b]
            out[:,0] = photon[:,hold].mean(axis=1)
            out[:,1] = photon[:,-1]
            out[:,2] = 100*traces[:,-1,2]  # four checkerboard peaks, population %
            out[:,3] = traces[:,-1,4]       # release kinetic energy / Er
            for j, detect_hz in enumerate(LP_HZ[1:],4):
                # Normalize each shot's band-limited photon RMS to the same
                # shot's average photon number during the retained hold.
                bp = butter(3,(30e3,detect_hz),fs=FS_HZ,btype="bandpass",output="sos")
                fast = sosfiltfilt(bp,photon,axis=1)[:,middle_hold]
                out[:,j] = 100*np.sqrt(np.mean(fast**2,axis=1))/photon[:,middle_hold].mean(axis=1)
            print(f"FM cutoff {LP_HZ[b]/1e6:g} MHz, medians", np.median(out,axis=0), flush=True)
        print("paired wide minus narrow (10th, median, 90th percentiles in rows)")
        print(np.percentile(metrics[d,2]-metrics[d,1],[10,50,90],axis=0))
    np.savez(ROOT/output_name,detuning_hz=detunings_hz,pump_power_ratio=pump_ratio,
             fm_cutoff_hz=LP_HZ,shot_ids=np.r_[choose,choose+16],metrics=metrics,
             quantity=("hold_mean_photons","release_photons","release_checkerboard_percent",
                       "release_kinetic_Er","photon_rms_30k_1M_percent","photon_rms_30k_3M_percent"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bragg", action="store_true", help="Test 1.05, 1.06 and 1.20 times threshold at −10 MHz.")
    if parser.parse_args().bragg:
        for power_ratio in (1.05,1.06,1.20):
            main((-10e6,), power_ratio, f"bandwidth_bragg_{power_ratio:.2f}.npz")
    else:
        main(DETUNINGS_HZ, 1.1, "bandwidth_check.npz")
