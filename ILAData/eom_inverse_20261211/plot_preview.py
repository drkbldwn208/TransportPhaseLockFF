"""Compare optical data, the floating-point inverse, and measured clocked-simulation gain."""
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import signal

from design_inverse import ROOT, FS_HZ, scan, background
from sys import path
path.insert(0, str(ROOT.parents[1] / "red_pitaya_eom_iir"))
from design import response as old_response


def db(gain):
    return 20 * np.log10(np.abs(gain))


def float_response(frequency_hz, sos):
    _, gain = signal.sosfreqz(sos, worN=frequency_hz, fs=FS_HZ)
    box = (np.sinc(frequency_hz / FS_HZ) / np.sinc(frequency_hz / (4*FS_HZ)))**2
    return 1 + box * (gain - 1)


def nearest_branch(angle_deg, anchor_deg):
    """Attach an independently sampled phase to the turn followed by the model."""
    return angle_deg + 360 * np.round((anchor_deg - angle_deg) / 360)


def plot():
    train, test = scan()
    baseline, _, _ = background(train.index.to_numpy(), train.to_numpy())
    sos_file = ROOT / "inverse_sos.csv"
    sos = np.loadtxt(sos_file, delimiter=",", skiprows=1)
    sim = pd.read_csv(ROOT / "rtl/rtl_response.csv")
    metrics = json.loads((ROOT / "rtl/rtl_metrics.json").read_text())
    assert metrics["inverse_sos_sha256"] == hashlib.sha256(sos_file.read_bytes()).hexdigest()
    f_rtl = sim.frequency_hz.to_numpy()
    h_rtl = (sim.simulated_real + 1j * sim.simulated_imag).to_numpy()
    fits = pd.read_csv(ROOT / "fit/local_fit_curves.csv")
    gray, blue, orange, purple = "#505768", "#006daf", "#d16c1c", "#8c70aa"

    # Use one independently fitted optical response for all three projections.
    # Simulated markers are evaluations of the new digital hardware only.
    cluster = fits[fits.band == "cluster"]
    f = cluster.frequency_hz.to_numpy()
    z = (cluster.fit_real_MHz_V + 1j * cluster.fit_imag_MHz_V).to_numpy() / baseline(f)
    q = float_response(f, sos)
    old = old_response(f)
    keep = (f_rtl >= 196e3) & (f_rtl <= 242e3)
    fr = f_rtl[keep]
    simulated = h_rtl[keep] * np.interp(fr, f, z)
    fig, axes = plt.subplots(2,1,figsize=(10.8,6.9),sharex=True,layout="constrained")
    for i, ax in enumerate(axes):
        def ordinate(x):
            return db(x) if i==0 else np.rad2deg(np.unwrap(np.angle(x)))
        ax.axhline(0,color="#9aa0a9",lw=.85,ls="--")
        ax.plot(f/1e3,ordinate(z),color=gray,lw=1.8,label="Bypass · fit to optical FRA")
        ax.plot(f/1e3,ordinate(z*old),color=purple,lw=1.4,ls="--",label="Previous 3-mode filter")
        ax.plot(f/1e3,ordinate(z*q),color=blue,lw=2.1,label="New filter · floating point")
        yy = db(simulated) if i==0 else nearest_branch(np.angle(simulated,deg=True),np.interp(fr,f,ordinate(z*q)))
        ix=np.arange(0,len(fr),3)
        ax.scatter(fr[ix]/1e3,yy[ix],s=23,facecolors="none",edgecolors=orange,lw=1.15,
                   zorder=4,label="New filter · clocked RTL")
        ax.set_xlim(196,242)
        ax.axvspan(218.9,221.,color="#e5d6b7",alpha=.5,zorder=-2)
        ax.grid(alpha=.20)
    axes[0].set_ylabel("Gain relative to background (dB)")
    axes[1].set_ylabel("Unwrapped phase relative\nto background (degrees)")
    axes[1].set_xlabel("Modulation frequency (kHz)")
    axes[1].set_yticks([-450,-360,-270,-180,-90,0,90])
    axes[0].set_title("The 208–213 kHz peaks fall, but the phase still winds near 220 kHz",fontsize=14)
    axes[0].legend(fontsize=8.3,ncol=2,loc="lower left")
    fig.savefig(ROOT/"central_cancellation.png",dpi=160); plt.close(fig)

    # Show real repeat-4 optical data in four independent frequency windows.
    # Each RTL marker uses the measured (complex interpolated) same-repeat plant.
    fig, axes = plt.subplots(2,2,figsize=(11.1,6.4),layout="constrained")
    summary = []
    common = test.index.intersection(train.index).to_numpy()
    plant = test.loc[common].to_numpy() / baseline(common)
    for ax,(lo,hi,title) in zip(axes.flat, [(30,105,"Low-frequency structure"),(155,185,"172 and 174 kHz"),
                    (288,305,"298 kHz"),(515,570,"Upper resonances")]):
        use=(common>=lo*1000)&(common<=hi*1000)
        fx=common[use]; raw=plant[use]; eq=float_response(fx,sos)
        ax.axhline(0,color="0.65",ls="--",lw=.8)
        ax.plot(fx/1e3,db(raw),'.-',ms=3,color=gray,lw=1.1,label="Measured bypass")
        ax.plot(fx/1e3,db(raw*eq),'.-',ms=3,color=blue,lw=1.3,label="Predicted with inverse")
        sim_use=(f_rtl>=fx.min()) & (f_rtl<=fx.max())
        freq=f_rtl[sim_use]; simulated = np.interp(freq,fx,raw)*h_rtl[sim_use]
        ax.scatter(freq/1e3,db(simulated),s=17,facecolors="none",edgecolors=orange,lw=.95,label="Clocked RTL × optical data")
        ax.set(title=title,xlim=(lo,hi),xlabel="Frequency (kHz)",ylabel="Relative gain (dB)")
        ax.grid(alpha=.2)
    axes[0,0].legend(fontsize=8)
    fig.suptitle("Residual optical gain on the fourth repeat, excluded from coefficient fitting",fontsize=14)
    fig.savefig(ROOT/"other_bands_cancellation.png",dpi=155); plt.close(fig)

    for lo,hi in [(30,105),(155,185),(207,214),(215,230),(288,305),(515,570),(580,900)]:
        use=(common>=lo*1000)&(common<=hi*1000); fx=common[use]; raw=plant[use]
        for name, v in [("bypass",raw),("old",raw*old_response(fx)),("new",raw*float_response(fx,sos))]:
            a=np.angle(v,deg=True); g=db(v)
            summary.append((lo,hi,len(fx),name,g.max(),g.min(),np.sqrt(np.mean(a*a))))
    pd.DataFrame(summary,columns=["low_kHz","high_kHz","point_count","filter","max_relative_gain_dB",
        "min_relative_gain_dB","rms_principal_phase_deg"]).to_csv(ROOT/"fourth_repeat_metrics.csv",index=False)


if __name__ == "__main__":
    plot()
