"""Estimate phase containment if selected bands of measured optical phase were quieter."""
from pathlib import Path
import csv
import numpy as np
from scipy.fft import dct, idct
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
stamps = ["045258_091359", "045305_211015", "045312_399474"]
bands_khz = [(205,212), (10,50), (50,160), (160,500), (10,160), (10,200),
             (10,300), (10,500), (50,500)]
suppression_db = [0, 3, 6, 9, 10, 12, 18, np.inf]
windows_us = [100, 1000]
rows = []

def phase_band(phase_spectrum, f_khz, lo_khz, hi_khz):
    # Raised-cosine transitions span 1 kHz, centered at each passband edge.
    up = np.clip(f_khz - lo_khz + 0.5, 0, 1)
    down = np.clip(hi_khz - f_khz + 0.5, 0, 1)
    weight = 0.25*(1-np.cos(np.pi*up))*(1-np.cos(np.pi*down))
    return idct(phase_spectrum*weight)

def phase_windows(phase_rad, sample_rate_hz):
    # Every sample of a passing window must lie within π/2 of the same lock phase modulo 2π.
    inside = np.cos(phase_rad) > 0
    edges = np.flatnonzero(np.diff(np.r_[False, inside, False]))
    lengths = edges[1::2]-edges[::2]
    fractions = [inside.mean()]
    for duration_us in windows_us:
        n = round(duration_us*1e-6*sample_rate_hz)
        fractions.append(np.maximum(0,lengths-n+1).sum()/(len(inside)-n+1))
    return fractions

for stamp in stamps:
    path, = (Path.home()/"Downloads").glob(f"custom amplifier*{stamp}.npz")
    with np.load(path) as record:
        z = record["i_adc_counts"].astype(complex)
        z.imag = record["q_adc_counts"]
        fs_hz = float(record["sample_rate_hz"])
    center_rad = np.angle((z/abs(z)).mean())
    phase = np.unwrap(np.angle(z*np.exp(-1j*center_rad)))
    # The cosine transform makes an even extension at both ends, avoiding an artificial
    # jump between the start and end of an unwrapped record. Omit 3 ms at either end.
    phase_spectrum = dct(phase)
    f_khz = np.arange(len(z))*fs_hz/(2e3*len(z))
    margin = round(.003*fs_hz)
    doublet = phase_band(phase_spectrum, f_khz, 205, 212)
    for low, high in bands_khz:
        component = phase_band(phase_spectrum, f_khz, low, high)
        for db in suppression_db:
            adjusted = phase - (1-10**(-db/20))*component
            p, p100, p1000 = phase_windows(adjusted[margin:-margin], fs_hz)
            rows.append(dict(capture=stamp, low_khz=low, high_khz=high, suppression_db=db,
                             doublet_removed=False, fraction_inside=p, fraction_100us=p100, fraction_1ms=p1000))
            if (low,high)==(10,160):
                p, p100, p1000 = phase_windows((adjusted-doublet)[margin:-margin], fs_hz)
                rows.append(dict(capture=stamp, low_khz=low, high_khz=high, suppression_db=db,
                                 doublet_removed=True, fraction_inside=p, fraction_100us=p100, fraction_1ms=p1000))
with (out/"band_replay.csv").open("w",newline="") as fp:
    writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)

fig, axes = plt.subplots(1, 2, figsize=(10.5,4.25), layout="constrained")
colors = {(205,212):"#797e83",(50,160):"#a2512b",(10,300):"#346899",(10,500):"#007b66"}
for ax, duration, column in zip(axes,windows_us,["fraction_100us","fraction_1ms"]):
    for (lo,hi),color in colors.items():
        db_axis = [x for x in suppression_db if x<=12]
        frac = np.array([[100*r[column] for r in rows if r["low_khz"]==lo and r["high_khz"]==hi
                          and r["suppression_db"]==db and not r["doublet_removed"]] for db in db_axis])
        ax.fill_between(db_axis,frac.min(axis=1),frac.max(axis=1),alpha=.12,color=color)
        ax.plot(db_axis,np.median(frac,axis=1),label=f"{lo}–{hi} kHz",color=color,linewidth=2.1)
    ax.axhline(90,color="#777777",lw=.9,ls=":")
    ax.set(xlabel="Extra suppression in selected band (dB)",ylabel="Windows within ±π/2 throughout (%)",
           title=f"{duration} µs windows" if duration==100 else "1 ms windows",ylim=(-2,102),
           xlim=(0,12),xticks=[0,3,6,9,12])
    ax.grid(axis="y",alpha=.18)
    ax.spines[["top","right"]].set_visible(False)
axes[1].legend(frameon=False,loc="upper left",fontsize=8)
fig.savefig(out/"phase_containment.png",dpi=170)
