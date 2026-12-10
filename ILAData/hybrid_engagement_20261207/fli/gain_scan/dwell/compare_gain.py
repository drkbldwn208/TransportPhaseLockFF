"""Measure time spent near the optical lock point at two EOM amplifier gain settings."""
from collections import deque
from pathlib import Path
import csv
import json

import matplotlib.pyplot as plt
import numpy as np

out = Path(__file__).resolve().parent


def longest_span(low, high, width):
    """Longest interval bounded by a peak-to-peak phase width; work with 16-sample extrema."""
    minima, maxima = deque(), deque()
    start = 0
    best = (0, 0)
    for end in range(len(low)):
        while minima and low[minima[-1]] >= low[end]:
            minima.pop()
        while maxima and high[maxima[-1]] <= high[end]:
            maxima.pop()
        minima.append(end)
        maxima.append(end)
        while maxima and minima and high[maxima[0]] - low[minima[0]] >= width:
            if minima[0] == start:
                minima.popleft()
            if maxima[0] == start:
                maxima.popleft()
            start += 1
        if end+1-start > best[1]-best[0]:
            best = (start, end+1)
    return best


def write_csv(name, rows):
    with (out / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


rows, dwell_rows, window_rows, chunk_rows = [], [], [], []
fig, axes = plt.subplots(2,2,figsize=(10.3,6.2),layout="constrained")
for tag, condition, color in [("210903","Prior reference","#67737c"),("211835","X-box 50.6","#076b9b"),("212032","X-box 60.6","#ab5026")]:
    path = next((Path.home()/"Downloads").glob(f"ScopeCaptureMatchedSettings*{tag}*.npz"))
    with np.load(path) as archive:
        z = archive["i_adc_counts"].astype("complex64")
        z.imag = archive["q_adc_counts"]
        fs_hz = float(archive["sample_rate_hz"])
        meta = json.loads(str(archive["metadata_json"]))
    assert not meta["settings_changed"] and (meta["monitor_status"] & 12) == 0
    amp = abs(z)
    step = np.angle(z[1:]*z[:-1].conj())
    assert amp.min() > 0 and abs(step).max() < np.pi/2
    phase_rad = np.r_[np.angle(z[0]), np.angle(z[0])+np.cumsum(step, dtype=float)]
    pref = np.angle(np.mean(z/amp, dtype=np.complex128))
    phase_turns = (phase_rad-pref)/(2*np.pi)
    nearest = np.rint(phase_turns).astype(int)
    visits = np.flatnonzero(abs(phase_turns-nearest)<0.1)
    jumps = np.diff(nearest[visits])
    events = visits[1:][jumps != 0]
    direction = jumps[jumps != 0]
    assert (abs(direction)==1).all()
    dur_s=(len(z)-1)/fs_hz
    carrier = abs(np.mean(z,dtype=np.complex128))**2 / np.mean(amp**2,dtype=float)
    rows.append(dict(setting=condition, total_ms=dur_s*1e3, coherent_fraction=carrier,
                     mean_offset_khz=(phase_turns[-1]-phase_turns[0])/dur_s/1e3,
                     positive_slips=np.sum(direction==1),negative_slips=np.sum(direction==-1),
                     slips_per_ms=len(events)/(dur_s*1e3), avg_amplitude_counts=amp.mean(),
                     min_amplitude_counts=amp.min(), median_amplitude_counts=np.median(amp),
                     slip_median_amplitude_counts=np.median(amp[events]), max_phase_step_rad=abs(step).max()))
    small = phase_turns[:(len(z)//16)*16].reshape(-1,16)
    for width in [.25,.50,1.]:
        start, end = longest_span(small.min(axis=1),small.max(axis=1),width)
        a,b=16*start,16*end
        dwell_rows.append(dict(setting=condition,width_turns=width,start_ms=a/fs_hz*1e3,
                               end_ms=(b-1)/fs_hz*1e3,longest_us=(b-a-1)/fs_hz*1e6,
                               rms_about_mean_rad=phase_rad[a:b].std()))
        if width == 1 and tag != "210903":
            ax=axes[1,int(tag=="212032")]
            i=np.arange(max(0,a-round(25e-6*fs_hz)),min(len(z),b+round(25e-6*fs_hz)),8)
            ax.plot((i-a)/fs_hz*1e3,phase_turns[i]-np.rint(phase_turns[a:b].mean()),color=color,lw=.65)
            ax.axvspan(0,(b-a)/fs_hz*1e3,color=color,alpha=.12)
            ax.set(title=f"Longest bounded interval · {condition}",xlabel="Time from interval start (ms)",ylabel="Optical phase (turns)")

    for window_us in [100,1000]:
        n=round(window_us*1e-6*fs_hz)
        w=phase_turns[:(len(z)//n)*n].reshape(-1,n)
        span=np.ptp(w,axis=1)
        mean=w.mean(axis=1)
        rms=2*np.pi*np.sqrt(w.var(axis=1)+(mean-np.rint(mean))**2)
        window_rows.append(dict(setting=condition,window_us=window_us,windows=len(w),
                                bounded=int(sum(span<1)), tight_05=int(sum((rms<.5)&(span<1))),
                                tight_07=int(sum((rms<.7)&(span<1))), tight_10=int(sum((rms<1)&(span<1))),
                                median_bounded_rms_rad=np.median(rms[span<1]) if np.any(span<1) else np.nan,
                                median_local_bounded_rms_rad=np.median(2*np.pi*np.std(w[span<1],axis=1)) if np.any(span<1) else np.nan,
                                best_bounded_rms_rad=np.min(rms[span<1],initial=np.inf)))
        if window_us==100:
            limits=np.linspace(.4,2.,81)
            axes[0,0].plot(limits,[100*np.mean((rms<x)&(span<1)) for x in limits],color=color,label=condition)

    # Look at 16 non-overlapping groups to see how strongly each metric varies within a shot.
    for i,chunk in enumerate(np.array_split(np.arange(len(z)),16)):
        a,b=chunk[0],chunk[-1]+1
        piece=z[a:b]
        slips=np.sum((events>=a)&(events<b))
        chunk_rows.append(dict(setting=condition,start_ms=a/fs_hz*1e3,stop_ms=b/fs_hz*1e3,
                               coherent_fraction=abs(np.mean(piece,dtype=np.complex128))**2/np.mean(abs(piece)**2,dtype=float),
                               slip_rate_per_ms=slips/(len(piece)/fs_hz*1e3)))
    axes[0,1].plot([x["start_ms"] for x in chunk_rows[-16:]], [x["slip_rate_per_ms"] for x in chunk_rows[-16:]],
                   "o-",ms=3,lw=1.3,color=color,label=condition)
    print(rows[-1],dwell_rows[-3:],window_rows[-2:],flush=True)

axes[0,0].set(title="100 µs windows confined within one turn",xlabel="RMS threshold about preferred phase (rad)",ylabel="Windows passing (%)",ylim=(0,100))
axes[0,1].set(title="Full-turn windings in 8.53 ms sections",xlabel="Start of section (ms)",ylabel="Transitions per millisecond")
for ax in axes.flat:
    ax.grid(alpha=.2)
    ax.spines[["right","top"]].set_visible(False)
axes[0,0].legend(frameon=False)
axes[0,1].legend(frameon=False)
for ax in axes[1]:
    ax.set(ylim=(-2,2))
fig.savefig(out/"dwell_comparison.png",dpi=175)
write_csv("summary.csv",rows)
write_csv("dwells.csv",dwell_rows)
write_csv("windows.csv",window_rows)
write_csv("sections.csv",chunk_rows)
