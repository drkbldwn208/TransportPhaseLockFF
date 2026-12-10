"""Test whether a persistent optical phase displacement predicts full-turn escapes."""
from pathlib import Path
import csv
import matplotlib.pyplot as plt
import numpy as np

out = Path(__file__).resolve().parent
fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.8), layout='constrained')
rows = []
for ax, tag, setting in zip(axes, ('211835', '212032'), ('50.6', '60.6')):
    path = next((Path.home()/'Downloads').glob(f'ScopeCaptureMatchedSettings*{tag}*.npz'))
    with np.load(path) as a:
        fs_hz = float(a['sample_rate_hz'])
        z = a['i_adc_counts'].astype('complex64')
        z.imag = a['q_adc_counts']
    preferred_rad = np.angle(np.mean(z/abs(z), dtype=np.complex128))
    phase_rad = np.unwrap(np.angle(z).astype(float)) - preferred_rad
    turns = phase_rad/(2*np.pi)
    winding = np.rint(turns).astype(int)
    visits = np.flatnonzero(abs(turns-winding) < .1)
    jumps = np.flatnonzero(np.diff(winding[visits]) != 0)
    left = visits[jumps]
    arrived = visits[jumps+1]
    step = winding[arrived] - winding[left]
    isolated = np.r_[False, (left[1:]-arrived[:-1]) > fs_hz*100e-6]
    # Use prospective, fixed 100 us grid. Require 100 us clear before every grid time.
    dt = round(fs_hz*100e-6)
    anchor = np.arange(dt, len(z)-dt, dt)
    previous = np.searchsorted(arrived, anchor)-1
    good = (previous >= 0) & (previous < len(arrived)-1)
    good &= anchor-arrived[previous] > dt
    anchor, previous = anchor[good], previous[good]
    avg = np.array([phase_rad[i-round(fs_hz*30e-6):i].mean()-2*np.pi*winding[arrived[k]]
                    for i,k in zip(anchor, previous)])
    # A transition is counted at arrival at new phase branch, avoiding future-based labels at the predictor time.
    escaped = (arrived[previous+1] - anchor) < round(fs_hz*50e-6)
    for lo,hi in zip((0,.2,.4,.6,.8),(.2,.4,.6,.8,np.inf)):
        b = (abs(avg)>=lo)&(abs(avg)<hi)
        rows.append(dict(setting=setting,bias_min_rad=lo,bias_max_rad=hi,
                         eligible_windows=sum(b),escapes_within_50us=sum(escaped&b)))
    print(setting, 'prospective counts and events by |phase|', [(r['eligible_windows'],r['escapes_within_50us']) for r in rows[-5:]])
    print(setting, 'median phase bias, escaping vs surviving',np.median(abs(avg[escaped])),np.median(abs(avg[~escaped])))
    print(setting, 'prospective agreement of bias with completed slip sign', np.mean(np.sign(avg[escaped])==step[previous[escaped]+1]))
    for sgn, color in [(-1,'#b24a27'),(1,'#1b7192')]:
        selection = isolated & (step==sgn) & (left>dt)
        event = left[selection]
        # Average in 5 us bins to show sustained offsets rather than optical-frequency-scale fluctuations.
        times_us = np.arange(-97.5,0,5)
        average_rad = np.array([[np.mean(phase_rad[i+round((t-2.5)*1e-6*fs_hz):i+round((t+2.5)*1e-6*fs_hz)])-2*np.pi*winding[i]
                                 for i in event] for t in times_us])
        ax.fill_between(times_us,*np.percentile(average_rad,[10,90],axis=1),color=color,alpha=.16)
        ax.plot(times_us,average_rad.mean(axis=1),color=color,label=f'{"Increasing" if sgn>0 else "Decreasing"} winding (n={len(event)})')
    ax.axhline(0,color='0.4',lw=.6)
    ax.set(title=f'X-box {setting}', xlabel='Time before leaving original phase center (µs)',ylim=(-1.4,1.4))
    ax.legend(frameon=False,fontsize=8)
axes[0].set_ylabel('Phase relative to preferred lock point (rad)')
fig.savefig(out/'pre_escape_phase.png', dpi=160)
with (out/'prospective_escape.csv').open('w') as f:
    writer = csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
