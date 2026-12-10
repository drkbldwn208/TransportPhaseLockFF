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

# At regular times in occupied wells compute the mean phase over preceding
# 25 µs. Quantify how much it predicts a confirmed slip in the NEXT 50 µs.
# Only the next confirmation and event direction use future samples.
stride=16
cumsum=np.r_[0.,np.cumsum(r[::stride])]
t=np.arange(int(fs*.001),len(r)-int(fs*50e-6),round(fs*5e-6))
j=np.searchsorted(ev,t,side="right")
valid=(j>0)&(j<len(ev))
t=t[valid];j=j[valid]
age=(t-ev[j-1])/fs
visit=level[ev[j-1]]
valid=(age>=100e-6)&(abs(r[t]-visit)<=.25)
t=t[valid];j=j[valid];visit=visit[valid]
hi=t//stride
lo=(t-int(25e-6*fs))//stride
p=((cumsum[hi]-cumsum[lo])/(hi-lo)-visit)*2*np.pi
f=(ev[j]-t)/fs
y=f<=50e-6
for low,high in [(0,.25),(.25,.5),(.5,.75),(.75,2.5),(0,2.5)]:
    b=(abs(p)>=low)&(abs(p)<high)
    print(low,high,b.sum(), 'future slip probability',round(y[b].mean(),3), 'direction match amongst future slips',round(np.mean(np.sign(p[b&y])==direction[j[b&y]]),3))
