"""Compare the motion before large phase excursions that returned or completed a winding."""
from pathlib import Path
import csv

import numpy as np

out = Path(__file__).resolve().parent
path, = (Path.home() / "Downloads").glob("intermediate p gain_ch0*20261207*.npz")
with np.load(path) as archive:
    z = archive["i_adc_counts"].astype("complex64")
    z.imag = archive["q_adc_counts"]
    fs_hz = float(archive["sample_rate_hz"])
phase = np.unwrap(np.angle(z).astype(float))
phase -= np.angle(np.mean(z / abs(z), dtype="complex128"))
turns = phase / (2*np.pi)
well = np.rint(turns).astype(int)
visits = np.flatnonzero(abs(turns-well)<.1)
events = visits[1:][np.diff(well[visits])!=0]
rows = []
# Within each confirmed well identify *every* outward crossing past 0.2 turn.
# Keep only those that ultimately traveled at least 0.4 turn. Large returns
# provide a control for imposing a phase threshold and a crossing direction.
for first,last in zip(events[:-1],events[1:]):
    delta = turns[first:last+1] - well[first]
    outside = abs(delta)>=.2
    starts = np.flatnonzero(outside[1:] & ~outside[:-1])+1
    ends = np.flatnonzero(outside[:-1] & ~outside[1:])+1
    if outside[-1]:
        ends = np.r_[ends, len(delta)]
    assert len(starts)==len(ends)
    for begin,end in zip(starts,ends):
        if begin/fs_hz<100e-6:
            continue
        peak = abs(delta[begin:end]).max()
        if peak<.4:
            continue
        outcome = "winding" if end==len(delta) else "return"
        direction = np.sign(delta[begin])
        row = dict(outcome=outcome,peak_turns=peak,age_us=begin/fs_hz*1e6)
        for a,b in [(-80,-60),(-50,-25),(-25,-10),(-10,-5),(-5,-2),(-2,-.5)]:
            row[f"mean_{a}_{b}_rad"] = (delta[begin+round(a*1e-6*fs_hz):begin+round(b*1e-6*fs_hz)].mean()*
                                          direction*2*np.pi)
        rows.append(row)
with (out/"large_phase_excursions.csv").open("w",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
for lo,hi in [(.4,.5),(.5,.6),(.6,.7),(.7,.9),(.9,2)]:
    selected=[r for r in rows if lo<=r["peak_turns"]<hi]
    if not len(selected):
        continue
    v=np.array([r['mean_-5_-2_rad'] for r in selected])
    print(lo,hi,len(v),sum(r['outcome']=='winding' for r in selected),np.percentile(v,[25,50,75]),(v<0).mean())
