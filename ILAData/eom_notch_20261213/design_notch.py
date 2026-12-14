"""Shape the custom 150 V electrode loop with FLI 9 and the parallel RP IIR.

The stop band is defined on the total return L. Outside it, minimize the
measured slow-lock phase-noise power passed by 1/(1+L). Fit on the Dec 11
repeats 1–3 and the first noise recording. The remaining data are checks.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "eom_inverse_20261211/noise_optimized"
sys.path.insert(0, str(OLD))
from optimize_loop import SCAN, GAIN_ERROR, edge_rows, gain_limit, sweep_rows
from wideband.optimize_wide import broad_filter, frequency_variable, PARAMETERS


def guarded_gain(shape, x, plant, protected, phase_error_rad):
    loop = plant * broad_filter(x, shape)
    stability_ceiling = gain_limit(loop, phase_error_rad=phase_error_rad)
    stop_ceiling = 0.25 / (GAIN_ERROR * np.max(np.abs(loop[protected])))
    return min(stability_ceiling, stop_ceiling)


def design(seed, iterations, target=""):
    model = pd.read_csv(OLD / "balanced/optimized_return.csv")
    f_model = model.frequency_hz.to_numpy()
    plant = ((model.loop_real+1j*model.loop_imag) /
             ((model.rp_real+1j*model.rp_imag)*model.falc_gain_200_V_V)).to_numpy()
    f_raw, h_raw = sweep_rows(next((SCAN/"raw").glob("*.csv")), (1, 2, 3))
    f_edge, h_edge = edge_rows((1, 2, 3))
    # Move the cluster +/-500 Hz with the electrical frequencies held fixed.
    from nyquist_bandwidth import unit_return
    cluster = (f_model >=195e3) & (f_model <=235e3)
    fc = f_model[cluster]
    fm = plant[cluster]/unit_return(fc, np.ones_like(fc), None)
    f_full = np.r_[f_model, f_raw, f_edge, fc-500, fc+500]
    h_full = np.r_[plant, h_raw, h_edge, unit_return(fc-500,fm,None), unit_return(fc+500,fm,None)]
    stop = (f_full >= 205e3) & (f_full <= 225e3)
    # Preserve maxima along each direction when thinning redundant measurements.
    table = pd.DataFrame(dict(f=f_full, h=h_full, mag=np.abs(h_full), stop=stop,
                              f_bin=np.rint(f_full / 600.),
                              phase_bin=np.rint(np.angle(h_full, deg=True)/8)))
    ids = table.groupby(["f_bin", "phase_bin","stop"]).mag.idxmax()
    thin = table.loc[ids]
    x, h, protected = frequency_variable(thin.f), thin.h.to_numpy(), thin.stop.to_numpy()
    phi_thin = np.deg2rad(10.) + 2*np.pi*thin.f.to_numpy()*20e-9
    phi_full = np.deg2rad(10.) + 2*np.pi*f_full*20e-9

    noise = pd.read_csv(OLD / "measured_phase_psd.csv")
    # Equalize the emphasis across the bands so the 30 kHz end cannot dominate
    # the entire optimization. Keep the actual PSD shape within each band.
    bands_khz = [(30, 50), (50, 100), (100, 175), (175, 205),
                 (225, 300), (300, 450), (450, 575)]
    # Most of the measured 50–300 kHz phase power is at 50–100 kHz.
    emphasis = [0.15, 0.59, 0.13, 0.035, 0.055, 0.025, 0.015]
    frequencies, weights = [], []
    for (lo, hi), amount in zip(bands_khz, emphasis):
        part = noise[noise.frequency_hz.between(1000*lo, 1000*hi)].copy()
        part["bin"] = np.rint(part.frequency_hz / 650.)
        groups = part.groupby("bin")
        power = groups.slow_train.sum().to_numpy()
        frequencies.extend(groups.frequency_hz.mean())
        weights.extend(amount * power/power.sum())
    fn = np.array(frequencies)
    hn, xn = np.interp(fn, f_model, plant), frequency_variable(fn)
    xl = frequency_variable(1000*np.array([0.,5.,10.,20.,30.]))
    min_authority = np.array([.13,.11,.09,.065,.055])

    def score(shape, gain):
        low = gain*broad_filter(xl,shape)
        phase_power = np.abs(1 + gain*hn*broad_filter(xn, shape))**-2
        return (np.dot(weights,phase_power) +
                4*np.maximum(0.,min_authority-abs(low)).sum() +
                2*max(0.,abs(low[0])-.43) +
                .003*max(0.,-25.-np.min(np.angle(low,deg=True))))

    def cost(p):
        gain = min(4., .98*guarded_gain(p,x,h,protected,phi_thin)) * p[-1]
        return score(p, gain)

    bounds = [(205,220),(25,330),(18,55),(4,80),(2,55),(160,3100),
              (1.5,28),(1.05,17),(160,410),(3,190),(4,48),(.50,1.)]
    initial = np.array([212,125,32,13.5,24.4,1909.,9.8,3.2,336,78,18,.90])
    if (HERE/"controller_settings.csv").exists():
        initial[:-1] = pd.read_csv(HERE/"controller_settings.csv").iloc[0,:11]
    if target == "--aux175":
        bounds[8:11] = [(171,181), (1.,56.), (3.,40.)]
        initial[8:11] = [175.4, 8., 15.]
    elif target == "--double":
        bounds[:3] = [(206,214), (8,115), (8,45)]
        bounds[8:11] = [(217,228), (5,100), (8,45)]
        initial[:3] = [209.5, 52., 20.]
        initial[8:11] = [224., 18., 20.]
    elif target == "--boost":
        # Raise loop gain specifically where measured disturbance power is high.
        # A negative depth is a stable peaking EQ with unity gain far away.
        bounds[8:11] = [(40,150), (2,115), (-26.,-1.)]
        initial[8:11] = [66., 24., -7.]
    result = differential_evolution(cost,bounds,x0=initial,seed=seed,popsize=6,
                                    maxiter=iterations,polish=True,tol=.0004)
    shape = np.round(result.x[:11], 3)
    gain = result.x[-1]*min(4.,.98*guarded_gain(shape,frequency_variable(f_full),h_full,stop,phi_full))
    gain = np.floor(gain*1000)/1000
    p = np.r_[shape, gain]
    print("outside weighted noise variance / open; settings:", score(shape,gain), p, flush=True)
    dst = HERE/"controller_settings.csv"
    if dst.exists():
        prev = pd.read_csv(dst).iloc[0].to_numpy()
        prev[-1] = min(prev[-1],np.floor(980*guarded_gain(prev,frequency_variable(f_full),h_full,stop,phi_full))/1000)
        if score(prev[:11],prev[-1]) <= score(shape,gain):
            p=prev
    pd.DataFrame([p], columns=PARAMETERS).to_csv(dst,index=False)


if __name__ == "__main__":
    design(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "")
