"""Measure coherent beat power, resolved turns, tight-phase intervals, and phase noise from undriven I/Q."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import welch

out = Path(__file__).resolve().parent
captures = [
    ("024401_956011", "Sirah 02:44:01", "#314453"),
    ("045258_091359", "Custom 04:52:58", "#148277"),
    ("045305_211015", "Custom 04:53:05", "#7363a4"),
    ("045312_399474", "Custom 04:53:12", "#b55c29"),
]
summary = []
fig, axes = plt.subplots(2, 2, figsize=(11.8, 7.1), layout="constrained")
bands = [(1,10), (10,30), (30,50), (50,160), (160,300), (205,212), (300,500), (500,1000)]
for stamp, label, color in captures:
    path, = (Path.home() / "Downloads").glob(f"*20261208_{stamp}.npz")
    with np.load(path) as capture:
        z = capture["i_adc_counts"].astype("complex128")
        z.imag = capture["q_adc_counts"]
        fs_hz = float(capture["sample_rate_hz"])
    amplitude = abs(z)
    center = np.angle((z/amplitude).mean())
    wrapped_rad = np.angle(z*np.exp(-1j*center))
    phase_turns = np.unwrap(wrapped_rad)/(2*np.pi)
    nearest = np.rint(phase_turns)
    # Confirm each winding by entry into the central ±0.1 turns of a different well.
    visits = np.flatnonzero(abs(phase_turns-nearest) < .1)
    changes = np.diff(nearest[visits]).astype(int)
    pos, neg = changes[changes>0].sum(), -changes[changes<0].sum()
    event = changes!=0
    event_t = visits[1:][event]/fs_hz
    row = dict(capture=label, file=path.name, seconds=len(z)/fs_hz,
               carrier_fraction=abs(z.mean())**2/np.mean(amplitude**2),
               wrapped_rms_rad=np.sqrt(np.mean(wrapped_rad**2)), positive_turns=pos,
               negative_turns=neg, mean_adc_magnitude=amplitude.mean(),
               minimum_adc_magnitude=amplitude.min())
    for tol,name in [(.5,"0p5"),(1,"1"),(np.pi/2,"pi_over_2")]:
        inside = abs(wrapped_rad)<tol
        edges = np.flatnonzero(np.diff(np.r_[False,inside,False]))
        durations = edges[1::2]-edges[::2]
        row["longest_"+name+"_us"]=durations.max()*1e6/fs_hz
        n100=round(100e-6*fs_hz)
        row["fraction_100us_inside_"+name]=np.maximum(durations-n100+1,0).sum()/(len(z)-n100+1)
    step = np.angle(z[1:]*z[:-1].conj())
    f_hz, step_psd = welch(step, fs_hz, nperseg=65536)
    f_hz=f_hz[1:]
    # Divide by the exact finite-difference power response; PSD includes slips.
    psd = step_psd[1:]/(2*np.sin(np.pi*f_hz/fs_hz))**2
    df_hz=f_hz[1]-f_hz[0]
    for low,high in bands:
        use=(f_hz>=1000*low)&(f_hz<1000*high)
        row[f"rms_{low}_{high}_khz_rad"]=np.sqrt(df_hz*psd[use].sum())
    summary.append(row)
    edges=np.geomspace(1e3,1e6,180); idx=np.digitize(f_hz,edges)-1
    use=(idx>=0)&(idx<len(edges)-1); n=np.bincount(idx[use],minlength=len(edges)-1)
    total=np.bincount(idx[use],weights=psd[use],minlength=len(edges)-1)
    axes[0,0].semilogx(np.sqrt(edges[:-1]*edges[1:])[n>0]/1000,10*np.log10(total[n>0]/n[n>0]),
                        color=color,label=label,linewidth=1.4)
    use=(f_hz>=201e3)&(f_hz<=215e3)
    axes[0,1].plot(f_hz[use]/1000,10*np.log10(psd[use]),color=color,linewidth=1.2)
    axes[1,0].step(np.r_[0,event_t*1000,len(z)/fs_hz*1000],np.r_[0,np.cumsum(changes[event]),changes.sum()],
                   where="post",color=color,linewidth=1.3)
    # Each point is a 100 us window; sampling all possible starts via run lengths avoids alignment bias.
    index=len(summary)-1
    axes[1,1].bar(index,100*row["fraction_100us_inside_pi_over_2"],color=color,width=.6)
axes[0,0].set(xlabel="Fourier frequency (kHz)",ylabel="Phase PSD (dB re 1 rad²/Hz)",xlim=(1,1000),title="Residual beat phase including completed turns")
axes[0,0].legend(frameon=False,fontsize=8)
axes[0,1].set(xlabel="Fourier frequency (kHz)",ylabel="Phase PSD (dB re 1 rad²/Hz)",xlim=(201,215),title="The 207–210 kHz peaks")
axes[1,0].set(xlabel="Time within record (ms)",ylabel="Net completed turns (I/Q sign)",xlim=(0,136.54),title="Most custom-chain windings go in one direction")
axes[1,1].set(ylabel="100 µs windows inside ±π/2 (%)",xticks=range(4),xticklabels=["Sirah","04:52:58","04:53:05","04:53:12"],title="Time near the preferred phase",ylim=(0,13))
for a in axes.flat:
    a.grid(axis="y",alpha=.2)
    a.spines[["top","right"]].set_visible(False)
fig.savefig(out/"phase_dynamics.png",dpi=170)
pd.DataFrame(summary).to_csv(out/"phase_metrics.csv",index=False)
