"""Plot the FRA, plant fit, physical RP inverse and predicted compensated FM response."""
import hashlib
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter
import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
sys.path.insert(0, str(ROOT / "rtl"))
from modal_design import make_modes, response

RP_BYPASS_DELAY_S = 220e-9
LO_HZ, HI_HZ = 195_000, 245_000


def bypass_delay(frequency_hz):
    return np.exp(-2j * np.pi * frequency_hz * RP_BYPASS_DELAY_S)


def phase_deg(gain):
    return np.rad2deg(np.unwrap(np.angle(gain)))


def make_figure(name, title, sos_path, simulation_dir):
    rows = pd.read_csv(next((ROOT / "raw").glob("optical*.csv")))
    good = rows.valid & rows["flags"].fillna("").eq("") & (rows["repeat"] == 4)
    measured = rows[good].sort_values("frequency_hz")
    # Round away sub-hertz DDS offsets before selecting sweep endpoints.
    measured = measured[measured.frequency_hz.round().between(LO_HZ, HI_HZ)]
    f_meas = measured.frequency_hz.to_numpy()
    h_meas = (measured.fm_real_hz_per_v + 1j * measured.fm_imag_hz_per_v).to_numpy()/1e6

    fits = pd.read_csv(ROOT / "fit/local_fit_curves.csv")
    band = fits[fits.band.eq("cluster")].sort_values("frequency_hz")
    plant = (band.fit_real_MHz_V + 1j * band.fit_imag_MHz_V).to_numpy()
    f_hz = np.linspace(LO_HZ, HI_HZ, 2501)
    h_fit = np.interp(f_hz, band.frequency_hz, plant)

    metrics = json.loads((simulation_dir / "rtl_metrics.json").read_text())
    assert metrics["inverse_sos_sha256"] == hashlib.sha256(sos_path.read_bytes()).hexdigest()
    params = make_modes(pd.read_csv(sos_path).to_numpy())
    q = response(f_hz, *params) * bypass_delay(f_hz)
    h_net = h_fit*q
    rtl = pd.read_csv(simulation_dir / "rtl_response.csv")
    rtl = rtl[rtl.frequency_hz.between(LO_HZ,HI_HZ)]
    f_sim = rtl.frequency_hz.to_numpy()
    q_sim = (rtl.simulated_real + 1j*rtl.simulated_imag).to_numpy() * bypass_delay(f_sim)
    net_sim = np.interp(f_sim,band.frequency_hz,plant) * q_sim

    fig, axes = plt.subplots(2,3,figsize=(13.3,6.65),sharex=True,layout="constrained")
    gray, blue, purple, green = "#344054", "#1379b1", "#834a94", "#087a64"
    titles = ["Measured plant and complex fit", "Red Pitaya inverse", "Simulated compensated plant"]
    for ax, panel in zip(axes[0], titles):
        ax.set_title(panel, fontsize=12, fontweight="semibold", pad=9)
    fig.suptitle(title, fontsize=17, fontweight="semibold")

    for i, data in enumerate([h_fit,q,h_net]):
        color = (blue,purple,green)[i]
        axes[0,i].plot(f_hz/1e3,abs(data),color=color,lw=2,
                       label=("Fit to repeats 1–3","Fixed-point response","Plant fit × inverse")[i])
        axes[1,i].plot(f_hz/1e3,phase_deg(data),color=color,lw=2)
        axes[0,i].set_yscale("log")
        axes[0,i].set_ylim(.06,4.9)
        axes[0,i].yaxis.set_major_locator(FixedLocator([.1,.2,.5,1,2,4]))
        axes[0,i].yaxis.set_major_formatter(FuncFormatter(lambda y, _:f"{y:g}"))
        axes[0,i].minorticks_off()
        axes[0,i].set_ylabel("RP gain (V/V)" if i==1 else "Optical FM gain (MHz/V)")
        axes[1,i].set(xlabel="Modulation frequency (kHz)",ylabel="Unwrapped phase (deg)")
        if i==1:
            axes[1,i].set_ylim(-145,92)
            axes[1,i].set_yticks([-135,-90,-45,0,45,90])
        else:
            axes[1,i].set_ylim(-465,35)
            axes[1,i].set_yticks([-450,-360,-270,-180,-90,0])
        for ax in axes[:,i]:
            ax.set_xlim(195,245)
            ax.set_xticks([195,205,215,225,235,245])
            ax.grid(color="#d9dee4",alpha=.8,lw=.7)
            ax.spines[["top","right"]].set_visible(False)
    # This independent record is unwrapped directly in increasing frequency.
    for row, ordinate in enumerate([abs(h_meas),phase_deg(h_meas)]):
        axes[row,0].scatter(f_meas/1e3,ordinate,s=6,color=gray,alpha=.55,
                           zorder=3,label="Measured · repeat 4")
    # Indicate actual simulation tones. On the plot the dense response is the
    # quantized linear prediction; the complex simulation has arbitrary 360° branch.
    for i,sim,analytic in [(1,q_sim,q),(2,net_sim,h_net)]:
        guide = np.interp(f_sim,f_hz,phase_deg(analytic))
        sim_phase = guide + np.angle(sim*np.exp(-1j*np.deg2rad(guide)),deg=True)
        for row, ordinate in enumerate([abs(sim),sim_phase]):
            axes[row,i].scatter(f_sim[::3]/1e3,ordinate[::3],s=20,facecolors="white",
                    edgecolors=("#633470" if i==1 else "#075c4c"),lw=.95,zorder=3,
                    label="Clocked RTL" if i==1 else "Plant fit × clocked RTL")
    for ax in axes[0]:
        ax.legend(loc="lower left",fontsize=8,framealpha=.94)
    fig.savefig(OUT / f"{name}.png",dpi=157)
    plt.close(fig)


if __name__ == "__main__":
    make_figure("four_responses_original",
                "208–220 kHz structure  |  Original 18-mode design",
                ROOT/"inverse_sos.csv", ROOT/"rtl")
    make_figure("four_responses_magnitude",
                "208–220 kHz structure  |  Six-mode magnitude inverse",
                OUT/"cluster_only_limited_sos.csv", OUT/"cluster_rtl")
