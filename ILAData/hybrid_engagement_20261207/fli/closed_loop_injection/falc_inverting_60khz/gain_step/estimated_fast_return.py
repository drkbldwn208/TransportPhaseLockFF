"""Estimate the local fast optical return from MON/electrical response and the 60 kHz injection."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, ScalarFormatter
import numpy as np
import pandas as pd

dest = Path(__file__).resolve().parent
elec = pd.read_csv(dest / "ALL0108_electrical.csv").set_index("frequency_hz")
# Widely spaced electrical points limit scatter from the 0.5 ms ALL0108 scope record.
anchors_hz = np.array([20, 30, 40, 50, 60, 80, 100, 125, 160, 200, 275, 350, 400, 500])*1000
measured = elec.loc[anchors_hz]
f_hz = np.geomspace(20e3, 500e3, 850)
def interp(y):
    return np.interp(np.log(f_hz), np.log(anchors_hz), y)
c_gain = 10**(interp(measured.gain_db)/20)
c_phase_deg = interp(measured.phase_deg)
c_rel = c_gain / elec.at[60000, "gain_v_per_v"] * np.exp(1j * np.deg2rad(c_phase_deg))

def fast_return(gain_60, delay_s):
    # Flat MON-to-frequency sensitivity, followed by integration into optical phase.
    # Sign convention uses S=1/(1+L). The lag is lumped and phenomenological.
    return gain_60 * c_rel * (60e3 / (1j*f_hz)) * np.exp(-2j*np.pi*f_hz*delay_s)

def lead(f):
    return (1+1j*f/42e3)/(1+1j*f/230e3)

def db(z):
    return 20*np.log10(abs(z))

def curves(z):
    return (db(z), np.rad2deg(np.unwrap(np.angle(z))), db(1/(1+z)))

nominal = fast_return(1.35, .55e-6)
# The direct-drive calibration rose by 3.84 dB from 50 to 500 kHz. Test that
# magnitude tilt as well as a flat effective plant; its phase is unmeasured.
tuning_db = 3.84*np.log10(np.clip(f_hz, 50e3, 500e3)/60e3)
alternatives = [fast_return(gain, delay)*10**(tilt*tuning_db/20)
                for gain in (1.30, 1.83) for delay in (.25e-6, .80e-6) for tilt in (0, 1)]
settings = [
    ("FLI 9 now", "FLI9", nominal, "#263f59", "-"),
    ("+ FLD 9, match at 160 kHz", "FLD9_match160", nominal*lead(f_hz)/abs(lead(160e3)), "#007f77", "-"),
    ("+ FLD 9, match at 100 kHz", "FLD9_match100", nominal*lead(f_hz)/abs(lead(100e3)), "#bf631f", "--"),
]
fig, axes = plt.subplots(3, 1, figsize=(9, 8.7), sharex=True, layout="constrained")
data = {"frequency_hz": f_hz}
for ax, key in zip(axes, range(3)):
    variations = np.array([curves(z)[key] for z in alternatives])
    ax.fill_between(f_hz/1e3, variations.min(axis=0), variations.max(axis=0),
                    color="#607991", alpha=.16, lw=0, label="FLI 9 model range")
for label, name, z, color, style in settings:
    ys = curves(z)
    for ax, y, units in zip(axes, ys, ("L_db","phase_deg","S_db")):
        ax.semilogx(f_hz/1000, y, style, lw=2.1, color=color, label=label)
        data[f"{name}_{units}"] = y
    cross_hz = np.exp(np.interp(0, ys[0][::-1], np.log(f_hz)[::-1]))
    print(name, "unity kHz", round(cross_hz/1000,1), "margin deg",round(180+np.interp(cross_hz,f_hz,ys[1]),1),
          "S in dB at 30/60/100/160/200/275 kHz", np.round(np.interp(np.array([30,60,100,160,200,275])*1000,f_hz,ys[2]),1))

# Two reductions of the same driven data. They share systematics and are not independent shots.
for vals, marker, label in [((db(1.83), -138., db(.782)),"o","60 kHz injection"),
                             ((db(1.32), -133., db(1.03)),"s","60 kHz using MON")]:
    for ax,y in zip(axes,vals):
        ax.plot(60,y,marker,color="#211b17",mfc="white" if marker=="s" else "#211b17",ms=6,
                ls="none",label=label, zorder=5)
axes[0].set(title="Estimated fast optical loop for the current FALC setting", ylabel="Return gain |L| (dB)")
axes[1].set(ylabel="Return phase (degrees)", yticks=[-60,-90,-120,-150,-180,-210,-240,-270])
axes[2].set(ylabel="Residual |1/(1+L)| (dB)",xlabel="Fourier frequency (kHz)")
for ax,level in zip(axes,(0,-180,0)):
    ax.axhline(level,color="#555",lw=.85)
    ax.set_xlim(20,500)
    ax.grid(which="major",alpha=.23)
    ax.spines[["top","right"]].set_visible(False)
axes[2].xaxis.set_major_locator(FixedLocator([20,30,40,60,100,160,200,275,400,500]))
axes[2].xaxis.set_major_formatter(ScalarFormatter())
axes[0].legend(ncol=2, fontsize=8.5,frameon=False)
axes[2].text(.99,.06,"Below 0 dB = less incident phase noise",ha="right",
             transform=axes[2].transAxes,fontsize=9,color="#434955")
pd.DataFrame(data).to_csv(dest / "estimated_fast_return.csv", index=False)
fig.savefig(dest/"estimated_fast_return.png", dpi=165)
