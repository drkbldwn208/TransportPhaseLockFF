"""Resolve the loss of the longest one-turn dwell in the FLI-9 optical beat.

Phase is that of I+jQ, with the preferred angle of the complete record as zero.
Time zero is the endpoint in longest_dwells.csv. Finite differences are shown
at the END of their averaging intervals. No fitted detuning is removed.
"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, sosfilt, sosfiltfilt

out = Path(__file__).resolve().parent
source = next((Path.home() / "Downloads").glob("ScopeCaptureMatchedSettings*205759*.npz"))
with np.load(source) as data:
    z = data["i_adc_counts"].astype("complex64")
    z.imag = data["q_adc_counts"]
    fs_hz = float(data["sample_rate_hz"])
with (out.parent/"iq/longest_dwells.csv").open() as stream:
    dwell = next(row for row in csv.DictReader(stream)
                 if row["label"].startswith("FLI") and float(row["limit_turns"]) == 1)
start = round(float(dwell["start_ms"])*1e-3*fs_hz)
end = round(float(dwell["end_ms"])*1e-3*fs_hz)
preferred = np.angle(np.mean(z/abs(z), dtype="complex128"))/(2*np.pi)
# Include several milliseconds of filter history at both ends of the displayed data.
first = start - round(3e-3*fs_hz)
last = min(len(z), end + round(3e-3*fs_hz))
beat = z[first:last]
steps = np.angle(beat[1:]*beat[:-1].conj())
assert abs(steps).max() < np.pi/2
turns = np.r_[0.,np.cumsum(steps,dtype=float)]/(2*np.pi) + np.angle(beat[0])/(2*np.pi)
i0, i1 = start-first, end-first
turns -= preferred + np.rint(turns[i0:i1+1].mean()-preferred)
t_us = (np.arange(len(turns))-i1)*1e6/fs_hz


def mean_detuning_khz(width_us):
    n = round(width_us*1e-6*fs_hz)
    return t_us[n:], (turns[n:]-turns[:-n])*(fs_hz/n/1e3)


def selection(times, left, right):
    return (times>=left) & (times<right)


red, blue, gold = "#953d26", "#156780", "#ad7023"
fig,ax = plt.subplots(2,2,figsize=(11,6.0),layout="constrained",sharex="col")
for col,(left,right,title) in enumerate([(-95,55,"From phase trapping into repeated windings"),
                                          (-10,9,"The first winding")]):
    a,b = ax[:,col]
    show = selection(t_us,left,right)
    a.plot(t_us[show],turns[show],color=blue,lw=1.4)
    for level in ([0,-3,-6,-9] if col==0 else [0,-.5,-1]):
        a.axhline(level,c="#c7cccc",lw=.7,zorder=-3)
    a.set(title=title,ylabel="Unwrapped phase (turns)")
    for width,color,weight in [(1,blue,1.25),(5,red,1.85)]:
        t,freq = mean_detuning_khz(width)
        inside = selection(t,left,right)
        b.plot(t[inside],freq[inside],lw=weight,color=color,
               label=f"{width} µs trailing mean")
    b.axhline(0,c="#8c9191",lw=.7,zorder=-3)
    b.set(ylabel="Beat − reference (kHz)",xlabel="Time from dwell endpoint (µs)")
    for panel in [a,b]:
        panel.axvline(0,color="#5b5862",lw=.9,ls="--")
        panel.set_xlim(left,right)
        panel.grid(alpha=.14)
        panel.spines[["right","top"]].set_visible(False)
    b.legend(loc="lower left",frameon=False,fontsize=8.5)
exact = np.flatnonzero((t_us>=0)&(turns<=-1))[0]
ax[0,1].plot(t_us[exact],turns[exact],"o",color=red,ms=5)
ax[0,1].annotate("−1 turn",xy=(t_us[exact],turns[exact]),xytext=(4.7,-.70),
                 arrowprops=dict(arrowstyle="-",color=red),color=red)
fig.savefig(out/"phase_and_frequency_at_escape.png",dpi=170)

# Phase endpoints in native data preserve net winding. A signed mean over any
# interval is the actual change in turns divided by the interval duration.
rows=[]
for left,right in [(-100,0),(-50,0),(-10,-5),(-5,0),(0,3.2063802083),(0,20),
                   (20,40),(0,40)]:
    a,b = i1+round(left*fs_hz/1e6), i1+round(right*fs_hz/1e6)
    rows.append([t_us[a],t_us[b],turns[a],turns[b],(turns[b]-turns[a])*fs_hz/(b-a)/1e3])
with (out/"signed_detuning_windows.csv").open("w",newline="") as f:
    w=csv.writer(f);w.writerow(["from_us","to_us","phase_start_turns","phase_end_turns","mean_detuning_kHz"]);w.writerows(rows)

# Nonoverlapping 16-sample phase differences, timestamped at their endpoints.
# This boxcar's first null (3.84 MHz) is well above both bands of interest.
stride=16
nu_khz=np.diff(turns[::stride])*(fs_hz/stride/1e3)
t=t_us[stride::stride]
fb=fs_hz/stride
def band_filter(low,high):
    return butter(2,[low,high],btype="bandpass",fs=fb,output="sos")

slow_sos=band_filter(2e3,8e3)
slow=sosfilt(slow_sos,nu_khz)
both=sosfiltfilt(slow_sos,nu_khz)
# Counterfactual only for the filter leakage diagnostic: freeze the phase
# after the saved endpoint while retaining all of the real earlier data.
future_removed=sosfiltfilt(slow_sos,np.where(t<=0,nu_khz,0.))
fast=sosfilt(band_filter(180e3,230e3),nu_khz)
def trailing_rms(x,width_us):
    n=round(width_us*1e-6*fb)
    s=np.r_[0.,np.cumsum(x*x,dtype=float)]
    return t[n-1:],np.sqrt(np.maximum(0,s[n:]-s[:-n])/n)

tf,env=trailing_rms(fast,20)
fig,ax=plt.subplots(2,1,figsize=(9.4,5.6),sharex=True,layout="constrained")
inside=selection(t,-160,65)
for values,label,color,style in [(both,"Two-sided filter",red,"--"),
                                  (future_removed,"Two-sided, with phase held fixed after 0 µs",gold,":"),
                                  (slow,"Past-only filter",blue,"-")]:
    ax[0].plot(t[inside],values[inside],style,color=color,lw=1.8,label=label)
ax[0].set(ylabel="2–8 kHz component\nof detuning (kHz)")
ax[0].legend(frameon=False,fontsize=8.5,ncol=1,loc="lower left")
band_ref = selection(tf,t_us[i0]+300,-30)
q10,q50,q90=np.percentile(env[band_ref],[10,50,90])
ax[1].axhspan(q10,q90,color=blue,alpha=.12,label="10th–90th percentile earlier in this dwell")
inside=selection(tf,-160,65)
ax[1].plot(tf[inside],env[inside],color=blue,lw=1.7,label="180–230 kHz band, trailing 20 µs RMS")
ax[1].set(ylabel="Fast-band detuning\n(kHz RMS)", xlabel="Time from dwell endpoint (µs)",ylim=(0,None))
ax[1].legend(loc="upper left",frameon=False,fontsize=8.5)
for panel in ax:
    panel.set_xlim(-160,65)
    panel.axvline(0,color="#504a52",lw=.9,ls="--")
    panel.grid(alpha=.15)
    panel.spines[["right","top"]].set_visible(False)
fig.savefig(out/"bands_around_escape.png",dpi=170)
print("At −10 µs: two-sided, frozen after zero, causal [kHz]",
      [round(np.interp(-10,t,x),3) for x in [both,future_removed,slow]])
recent=selection(t,-20,0)
print("Causal RMS in final 20 µs [kHz]: slow,fast",
      [round(np.sqrt(np.mean(x[recent]**2)),2) for x in [slow,fast]])
print("Fast-band RMS baseline percentiles",np.round([q10,q50,q90],1))
print("Radius median/min in ±5 µs",np.median(abs(beat[abs(t_us)<5])),min(abs(beat[abs(t_us)<5])))
print("Crossing times [µs]", [(limit,round(t_us[np.flatnonzero((t_us>-3.0)&(turns<=limit))[0]],3))
                              for limit in [-.5,-1,-3,-6,-9]])
