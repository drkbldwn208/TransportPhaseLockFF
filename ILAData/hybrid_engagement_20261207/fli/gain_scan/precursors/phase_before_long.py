"""Test if phase or frequency motion in selected bands warns of later optical slips.

The escape clock is the last exit from the original phase neighborhood (±0.2
turn) on the way to the next (±0.1 turn). Its identification uses the future
path; all predictor signals use samples strictly before that selected exit.
"""
from pathlib import Path
import csv

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, firwin, sosfilt, sosfreqz, upfirdn

import sys
stamp = sys.argv[1]
out = Path(__file__).resolve().parent / stamp
out.mkdir(exist_ok=True)
source = next((Path.home()/'Downloads').glob(f'ScopeCaptureMatchedSettings*{stamp}*.npz'))
with np.load(source) as data:
    z = data['i_adc_counts'].astype('complex64')
    z.imag = data['q_adc_counts']
    fs = float(data['sample_rate_hz'])
step = np.angle(z[1:] * z[:-1].conj())
assert np.max(abs(step))<np.pi/2 and abs(z).min()>0
turns = np.r_[np.angle(z[0]), np.angle(z[0])+np.cumsum(step,dtype='float64')]/(2*np.pi)
center_turn = np.angle(np.mean(z/abs(z),dtype='complex128'))/(2*np.pi)
r = turns-center_turn
level = np.rint(r).astype('int32')
visited = np.flatnonzero(abs(r-level)<.1)
k = np.flatnonzero(np.diff(level[visited]))
ev = visited[k+1]
direction = np.diff(level[visited])[k]
starts = [0]
for i in range(1,len(ev)):
    level_i = level[ev[i-1]]
    seg = abs(r[ev[i-1]:ev[i]]-level_i)<.2
    starts.append(ev[i-1]+np.flatnonzero(seg)[-1]+1)
onset = np.asarray(starts[1:])
entry = ev[:-1]
direction = direction[1:]
residence = (onset-entry)/fs
assert (abs(direction)==1).all()

# Phase displacement about the occupied winding number. Controls match time
# since previous confirmed winding and use the upcoming case direction for sign.
rows=[]
wins=[(-500,-400),(-300,-250),(-200,-150),(-150,-100),(-100,-75),(-50,-25)]
def directed_phase(end, base, direction, window):
    a,b=window
    sl=slice(end + int(a*fs*1e-6),end+int(b*fs*1e-6),32)
    return float(np.mean(r[sl] - level[base]) * (2*np.pi)*direction)
for j in np.flatnonzero((residence>=550e-6) & (entry/fs>.001)):
    eligible=np.flatnonzero((residence>residence[j]+15e-6) & (entry/fs>.001))
    eligible=eligible[np.argsort(abs(entry[eligible]-entry[j]))[:10]]
    if len(eligible)<3: continue
    for window in wins:
        case=directed_phase(onset[j], entry[j], direction[j], window)
        control=np.array([directed_phase(entry[h]+onset[j]-entry[j], entry[h], direction[j],window) for h in eligible])
        rows.append([*window,j,(onset[j]-entry[j])/fs*1e6,case,control.mean(),direction[j],entry[j]/fs*1e3])
np.savetxt(out/'directed_phase_long_before.csv',rows,delimiter=',',header='start_us,stop_us,id,duration_us,phase_along_exit_rad,control_along_case_exit_rad,direction,entry_ms',comments='')
rows=np.asarray(rows)
for a,b in wins:
    v=rows[rows[:,0]==a,:]
    print(a, b, 'case mean, control mean, fraction case towards winding, controls towards winding',np.round([v[:,4].mean(),v[:,5].mean(),np.mean(v[:,4]>0),np.mean(v[:,5]>0)],3))
    for sign in [-1,1]:
        u=v[v[:,6]==sign,:]
        print(sign,len(u),np.round([u[:,4].mean(),u[:,5].mean(),np.mean(u[:,4]>0)],3))
