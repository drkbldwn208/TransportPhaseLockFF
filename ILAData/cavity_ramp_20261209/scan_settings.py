"""Sensitivity of a 1 ms superradiant hold to measured laser frequency noise.

Recompute the clean threshold separately at each pair of detunings. Compare
identical atomic seeds in the same 5 ms ramp and 1 ms hold at each setting.
One row of the output per seed and setting, so expose the released populations
and their paired differences directly. absolute frequency sign as in noise_input.
"""
import argparse
import csv
import numpy as np
from scipy.signal import butter, sosfiltfilt, resample_poly
from numba import get_num_threads, set_num_threads
from cavity_ramp import (OUT, HOLD_S, RAMP_S, ER_HZ, SAMPLE_RATE_HZ, batch,
                         threshold_hz, momentum_operators, propagate)
from noise_input import frequency_noise_hz, capture_paths


# MHz, MHz, pump power / static threshold for the given configuration.
SETTINGS = [(-20,-10,1.10),(-20,-10,1.02),(-20,-10,.99),(-20,-5,1.10),
            (-20,-2,1.10),(-20,-1,1.10),(-20,-2,1.02),(-20,-1,1.02),
            (-5,-10,1.10)]


def run_scan(include_vacuum=False, power_ratios=None):
    base_fs = SAMPLE_RATE_HZ
    base_steps = round((RAMP_S+HOLD_S)*base_fs)
    set_num_threads(min(8,get_num_threads()))
    with np.load(OUT/'results.npz') as ref:
        seeds = ref['seed']
        starts = ref['start_indices']
        baseline = ref['obs'][:2,:,:,:]
    records = [frequency_noise_hz(path) for path in capture_paths()]
    # Matched vacuum kicks optional as a sensitivity test.
    empty_vacuum = np.empty((len(seeds),0))
    settings = [s for s in SETTINGS if s[2]==1.10 and s[1] in (-10,-2,-1)] if include_vacuum else SETTINGS
    rows = []
    if power_ratios:
        settings = [(-20,-10,r) for r in power_ratios]
    for atom_mhz,cavity_mhz,power_ratio in settings:
        da,dc = atom_mhz*1e6,cavity_mhz*1e6
        # Resolve the frequency waveform well within a cycle of a near-resonant
        # sideband. Interpolation adds time resolution without adding noise above 1 MHz.
        up = 4 if abs(dc)<=2e6 else 1
        fs = base_fs*up
        steps = base_steps*up
        stride = 8*up
        sampled = [resample_poly(r,up,1) if up>1 else r for r in records]
        drives = np.array([r[s*up:s*up+steps+1] for r in sampled for s in starts])
        vacuum = np.random.default_rng(9071).normal(size=(len(seeds),steps)) if include_vacuum else empty_vacuum
        band = butter(3,(30e3,1e6),btype='bandpass',fs=fs,output='sos')
        hold_start = round(RAMP_S*fs)
        inner_hold = slice(hold_start+round(30e-6*fs),steps-round(30e-6*fs))
        depth = threshold_hz(6,da,dc)*power_ratio
        setting_rows = [dict(da_mhz=atom_mhz,dc_mhz=cavity_mhz,power_ratio=power_ratio,
                             depth_Er=depth/ER_HZ,fs_hz=fs,shot=j,source=1+j//len(starts)) for j in range(len(seeds))]
        for condition,fm in [('clean',np.zeros_like(drives)),('replay',drives)]:
            obs,photons,norm_error = batch(fm,vacuum,seeds,fs,stride,depth,RAMP_S,*momentum_operators(6),da,dc)
            assert max(norm_error)<2e-5
            if (atom_mhz,cavity_mhz,power_ratio)==SETTINGS[0] and not include_vacuum:
                idx = int(condition=='replay')
                np.testing.assert_allclose(obs,baseline[idx],rtol=1e-10,atol=2e-10)
            if dc in (-1e6,-2e6) and power_ratio==1.10 and condition=='replay' and not include_vacuum:
                # Higher time resolution for the narrow cavity; preserve the band-limited drive.
                j=12
                fine = resample_poly(np.pad(fm[j],128,mode='reflect'),2,1)[256:256+2*steps+1]
                check,_,_=propagate(fine,np.empty(0),seeds[j],2*fs,2*stride,depth,RAMP_S,*momentum_operators(7),da,dc)
                print('Resolution check delta P11 (pp)',dc,100*(obs[j,-1,2]-check[-1,2]),flush=True)
            mean_n = np.trapz(photons[:,hold_start:],dx=1/fs,axis=-1)/HOLD_S
            photon_fast = sosfiltfilt(band,photons,axis=-1)[:,inner_hold]
            frac_rms = np.sqrt(np.mean(photon_fast**2,axis=-1))/photons[:,inner_hold].mean(axis=-1)
            for j,row in enumerate(setting_rows):
                row['mean_n_'+condition] = mean_n[j]
                row['fast_photon_percent_'+condition] = 100*frac_rms[j]
                row['end_P11_percent_'+condition] = 100*obs[j,-1,2]
                row['mean_P11_percent_'+condition] = 100*np.trapz(obs[j,hold_start//stride:,2],dx=stride/fs)/HOLD_S
                row['end_kinetic_Er_'+condition] = obs[j,-1,4]
                row['peak_P11_percent_'+condition] = 100*obs[j,:,2].max()
                row['end_P00_percent_'+condition] = 100*obs[j,-1,5]
                row['peak_n_'+condition] = photons[j].max()
        rows.extend(setting_rows)
        stem = 'power' if power_ratios else 'settings'
        name = stem + ('_vacuum.csv' if include_vacuum else '_scan.csv')
        with (OUT/name).open('w',newline='') as file:
            writer=csv.DictWriter(file,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        print(atom_mhz,cavity_mhz,power_ratio,'finished',flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vacuum',action='store_true')
    parser.add_argument('--power',type=float,nargs='+',help='Scan power ratios at the original detunings')
    args=parser.parse_args()
    run_scan(args.vacuum,args.power)
