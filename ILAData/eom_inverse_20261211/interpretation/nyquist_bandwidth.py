"""Project the intermediate-electrode phase loop using the archived FLI 9 electrical shape."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SCAN = HERE.parent
sys.path.insert(0, str(SCAN / "rtl"))
from modal_design import make_modes, response

MIXER_V_PER_RAD = 0.18
RP_BYPASS_V_PER_V = 1.036
RP_DELAY_S = 219.65e-9


def falc_shape(f_hz):
    """Match the Dec 10 MON/error calibration method. Assume MAIN has the same phase."""
    file = (SCAN.parent / "hybrid_engagement_20261207/fli/closed_loop_injection"
            / "falc_inverting_60khz/gain_step/ALL0108_electrical.csv")
    cal = pd.read_csv(file)
    centers_hz = np.array([50, 60, 80, 100, 125, 160, 200, 250, 300, 350, 400, 450, 500, 550, 580])*1e3
    gain_db, phase_deg = [], []
    for fc in centers_hz:
        near = cal[abs(cal.frequency_hz - fc) <= 10e3]
        reliable = near[near.coherence >= .6]
        use = reliable if len(reliable) else near
        gain_db.append(use.gain_db.median())
        phase_deg.append(use.phase_deg.median())
    gain = np.interp(np.log(f_hz), np.log(centers_hz), gain_db) - gain_db[6]
    phase = np.interp(np.log(f_hz), np.log(centers_hz), phase_deg)
    return 10**(gain/20) * np.exp(1j*np.deg2rad(phase))


def unit_return(f_hz, fm_hz_per_v, coeff_file):
    q = np.ones(len(f_hz)) if coeff_file is None else response(f_hz, *make_modes(pd.read_csv(coeff_file).to_numpy()))
    ph_rad_per_v = fm_hz_per_v/(1j*f_hz)
    return MIXER_V_PER_RAD * falc_shape(f_hz) * RP_BYPASS_V_PER_V * np.exp(-2j*np.pi*f_hz*RP_DELAY_S) * q * ph_rad_per_v


def first_gain_at_minus_one(f_hz, loop):
    crosses = np.where(loop.imag[:-1] * loop.imag[1:] < 0)[0]
    candidates = []
    for i in crosses:
        frac = -loop.imag[i] / (loop.imag[i+1] - loop.imag[i])
        real = loop[i].real + frac * (loop[i+1].real - loop[i].real)
        if real < 0:
            candidates.append((-1/real, f_hz[i] + frac * (f_hz[i+1]-f_hz[i])))
    # First means lowest gain on increasing the knob from zero within this band.
    return min(candidates)


if __name__ == "__main__":
    tab = pd.read_csv(SCAN / "fit/local_fit_curves.csv")
    local = tab[(tab.band=="cluster") & tab.frequency_hz.between(195e3,245e3)]
    f = local.frequency_hz.to_numpy()
    h = (local.fit_real_MHz_V + 1j*local.fit_imag_MHz_V).to_numpy()*1e6
    raw = pd.read_csv(next((SCAN/"raw").glob("*.csv")))
    raw = raw[raw.valid & (raw["repeat"]<4)].copy()
    raw["f_hz"] = raw.frequency_hz.round().astype(int)
    raw["h"] = raw.fm_real_hz_per_v + 1j*raw.fm_imag_hz_per_v
    baseline = raw[raw.f_hz.between(395000,405000)].groupby("f_hz").h.mean()
    assert len(baseline) >= 3
    f_400 = baseline.index.to_numpy()
    for name,coefs in [("bypass",None),("18 modes",SCAN/"inverse_sos.csv"),
                       ("six modes",HERE/"cluster_only_limited_sos.csv")]:
        l = unit_return(f,h,coefs)
        kcrit, fc = first_gain_at_minus_one(f,l)
        l400 = np.median(abs(unit_return(f_400,baseline.to_numpy(),coefs)))
        print(name, "critical gain V/V, freq kHz, median |L| near 400 kHz at that gain:",
              round(kcrit,4), round(fc/1e3,3),round(kcrit*l400,3))
    # Two scalar gains to illustrate the motion across the critical point.
    fig,ax = plt.subplots(1,2,figsize=(10.2,4.35),layout="constrained")
    th = np.linspace(0,2*np.pi,241)
    ax[0].plot(np.cos(th),np.sin(th),ls=":",lw=1,color=".65")
    ax[0].axhline(0,color=".82",lw=.8)
    ax[0].axvline(0,color=".82",lw=.8)
    for scale,col in [(.5,"#20748b"),(1.15,"#a24a1d")]:
        gain=scale*kcrit
        path=gain*l
        lab=f"FLI 9 shape · {gain:.2f} V/V at 200 kHz"
        ax[0].plot(path.real,path.imag,c=col,label=lab,lw=1.8)
        ax[0].scatter([-scale],[0],s=22,color=col,zorder=3)
        for freq_khz in (204,220,227):
            i=np.argmin(abs(f-freq_khz*1e3))
            ax[0].annotate("",xy=(path[i+1].real,path[i+1].imag),xytext=(path[i-1].real,path[i-1].imag),
                            arrowprops={"arrowstyle":"->","color":col,"lw":1.4,"mutation_scale":10})
        ax[1].plot(f/1e3,20*np.log10(abs(path)),c=col,lw=1.8)
    ax[0].scatter([-1],[0],marker="x",c="#202632",s=72,lw=2.2,zorder=4)
    ax[0].set(aspect="equal",xlabel="Real part of return gain L",ylabel="Imaginary part of L",
              title="Nyquist trace from 195 to 245 kHz")
    ax[0].legend(fontsize=8,loc="upper left")
    ax[1].axhline(0,ls="--",color=".45",lw=1)
    ax[1].axvline(fc/1e3,ls=":",color=".35",lw=1.2,label=f"−180° at {fc/1e3:.2f} kHz")
    ax[1].set(xlabel="Modulation frequency (kHz)",ylabel="Return gain (dB)",title="Gain where feedback changes sign")
    ax[1].legend(fontsize=9)
    for a in ax:
        a.grid(color=".92",lw=.65)
    fig.suptitle("Six-mode inverse and intermediate EOM with archived FLI 9 settings",fontsize=13)
    fig.savefig(HERE/"nyquist_bandwidth.png",dpi=165)
