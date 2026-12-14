"""Illustrate a stable all-pass factor using the measured complex zero frequency."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

here = Path(__file__).resolve().parent
roots = pd.read_csv(here.parent / "fit/cluster_zero_sign_test.csv").query("model == 'signed'")
row = roots.iloc[(roots.zero_kHz - 219.44).abs().argmin()]
f0_khz = row.zero_kHz
growth_khz = -row.signed_zero_width_kHz/2  # real part s/(2π) in kHz
p = roots.iloc[(roots.pole_kHz - f0_khz).abs().argmin()]
f = np.linspace(160,285,2500)
s = 1j*f  # Work in s/(2π·1000) throughout, so both axes have units of kHz.
allpass = ((s-growth_khz)**2+f0_khz**2)/((s+growth_khz)**2+f0_khz**2)
assert np.max(abs(abs(allpass)-1)) < 1e-12
fig, axes = plt.subplots(1,2,figsize=(9.7,3.9),layout="constrained")
ax = axes[0]
ax.axvline(0,color=".5",lw=1)
ax.scatter(-p.pole_width_kHz/2,p.pole_kHz,marker="x",s=90,lw=2.1,color="#313f50",label="Nearest fitted pole")
ax.scatter(growth_khz,f0_khz,facecolors="none",edgecolors="#b24624",s=90,lw=2,label="Fitted zero")
ax.scatter(-growth_khz,f0_khz,marker="+",s=110,lw=2,color="#087a64",label="Stable mirror of zero")
ax.set(xlim=(-6,6),ylim=(219.35,219.56),xlabel="Growth / decay rate Re(s)/(2π)  (kHz)",
       ylabel="Oscillation frequency Im(s)/(2π)  (kHz)",title="Positive-frequency roots near 219.44 kHz")
ax.legend(loc="upper left",fontsize=8)
ax=axes[1]
ax.plot(f,np.rad2deg(np.unwrap(np.angle(allpass))),color="#087a64",lw=2.2)
ax.axvline(f0_khz,color=".5",ls=":",lw=1)
ax.text(.04,.12,"|A| = 1 at every frequency",transform=ax.transAxes)
ax.set(xlabel="Frequency (kHz)",ylabel="Unwrapped phase (deg)",title="Zero paired with its stable mirror",yticks=[-360,-270,-180,-90,0],ylim=(-375,12))
for ax in axes: ax.grid(color=".88",lw=.6)
fig.savefig(here/"zero_and_stable_mirror.png",dpi=160)
