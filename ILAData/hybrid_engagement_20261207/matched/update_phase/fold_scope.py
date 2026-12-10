"""Test whether the real mixer stays quiet near the middle of the FPGA DAC hold.

Recover the 240 kHz edge phase solely from CH1. Compare CH3 at matching phases
in every hold of each record, without inferring a signed optical phase from CH3.
"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

out = Path(__file__).resolve().parent
source = Path("/media/levlabcukomen/USB321FD")
period_us = 1e6 / 240000
n_bins = 16
phase_frac = np.arange(n_bins) / n_bins
# Evaluate the same number of points per hold in both comparison regions.
edge = np.minimum(phase_frac, 1-phase_frac) < 0.126
mid = abs(phase_frac-.5) < 0.126


def edge_phase(t, ch1):
    dt = np.median(np.diff(t))
    n = max(1, round(0.7/dt))
    delta = np.convolve(ch1, np.r_[np.ones(n), -np.ones(n)]/n, mode="valid")
    center = t[n-1:len(t)-n] + dt/2
    harmonic = np.mean(delta**2 * np.exp(2j*np.pi*center/period_us))
    return (np.angle(harmonic)/(2*np.pi) % 1) * period_us


rows = []
profiles = []
for num in range(19,25):
    ch = {}
    for key in (1,3,4):
        t, ch[key] = np.loadtxt(source / f"ALL{num:04d}" / f"F{num:04d}CH{key}.CSV",
                                delimiter=",", usecols=(3,4), unpack=True)
    t = (t - t[0])*1e6
    origin = edge_phase(t,ch[1])
    half = len(t)//2
    half_shift = edge_phase(t[:half],ch[1][:half])-edge_phase(t[half:],ch[1][half:])
    half_shift = (half_shift+period_us/2) % period_us-period_us/2
    # Exclude incomplete edge windows. Treat a couple of successive scope points
    # as samples of one continuous trace by linear interpolation for timing.
    starts = np.arange(origin+period_us, t[-1]-1.25*period_us, period_us)
    times = starts[:,None]+period_us*phase_frac
    if_zero = np.mean(np.quantile(ch[3],[.005,.995]))
    if_v = np.interp(times,t,ch[3])-if_zero
    points = np.linspace(-.4,.4,9)
    window_v = np.interp(times[:,:,None]+points,t,ch[3])-if_zero
    quiet = np.max(abs(window_v),axis=-1)<=.04
    wider = np.interp(times[:,:,None]+np.linspace(-.8,.8,17),t,ch[3])-if_zero
    slow_gain = np.interp(times+.35,t,ch[1])-np.interp(times-.35,t,ch[1])
    mon_speed = abs(np.interp(times+.25,t,ch[4])-np.interp(times-.25,t,ch[4]))/.5
    mix_speed = abs(np.interp(times+.25,t,ch[3])-np.interp(times-.25,t,ch[3]))/.5
    stats = dict(ch1_step_mV=np.abs(slow_gain)*1000, if_abs_mV=abs(if_v)*1000,
                 mixer_mV_per_us=mix_speed*1000, mon_mV_per_us=mon_speed*1000,
                 near_zero_pct=(abs(if_v)<=.04)*100., quiet_08us_pct=100.*quiet,
                 quiet_16us_pct=(np.max(abs(wider),axis=-1)<=.04)*100.)
    profiles.append({k: v.mean(axis=0) for k,v in stats.items()})
    rows.append(dict(record=num, complete_holds=len(starts), edge_from_start_us=origin,
                     edge_difference_first_second_half_us=half_shift))
    for k,v in stats.items():
        rows[-1][k+"_edge"]=v[:,edge].mean()
        rows[-1][k+"_mid"]=v[:,mid].mean()

with (out/"fold_by_update.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)

# Each trace has its own arbitrary scope start. Random circular offsets per
# trace preserve its periodic structure and give a shifted-edge comparison.
rng = np.random.default_rng(421)
shifts = rng.integers(n_bins,size=(50000,len(rows)))
for k in ("quiet_08us_pct","quiet_16us_pct","near_zero_pct","mixer_mV_per_us","mon_mV_per_us"):
    traces = np.array([p[k] for p in profiles])
    diffs = np.array([(np.roll(traces,i,axis=1)[:,mid].mean(1)-
                       np.roll(traces,i,axis=1)[:,edge].mean(1)) for i in range(n_bins)])
    null = diffs[shifts,np.arange(len(rows))].mean(axis=1)
    print(k, "mid minus edge",np.round(diffs[0],2),"mean",round(diffs[0].mean(),2),
          "shifted 95%",np.round(np.quantile(null,[.025,.975]),2),
          "p",round((1+np.sum(abs(null)>=abs(diffs[0].mean())))/(1+len(null)),3))
print("holds", [r["complete_holds"] for r in rows], "edge reproducibility in us",
      np.round([r["edge_difference_first_second_half_us"] for r in rows],2))

fig,axes=plt.subplots(1,3,figsize=(11.5,3.7),layout="constrained")
for ax,key,title,ylabel in zip(axes,["ch1_step_mV","quiet_08us_pct","mixer_mV_per_us"],
        ["CH1 locates the updates","Does the mixer dwell near zero?","How fast does CH3 move?"],
        ["Mean absolute change over 0.7 µs (mV)","Within ±40 mV for 0.8 µs (%)","Mean |ΔV / Δt| over 0.5 µs (mV/µs)"]):
    lines = np.array([p[key] for p in profiles])
    for i,line in enumerate(lines):
        ax.plot(np.r_[phase_frac,1]*period_us,np.r_[line,line[0]],lw=.9,alpha=.48)
    avg=lines.mean(axis=0)
    ax.plot(np.r_[phase_frac,1]*period_us,np.r_[avg,avg[0]],color="#142b4b",lw=2.4,label="Six-record mean")
    ax.axvline(period_us/2,ls=":",c="#686762",lw=1)
    ax.set(title=title,xlabel="Time after inferred CH1 update (µs)",ylabel=ylabel,xlim=(0,period_us))
    ax.grid(axis="y",alpha=.2)
axes[0].legend(frameon=False,fontsize=8)
fig.savefig(out/"mixer_between_updates.png",dpi=170)
