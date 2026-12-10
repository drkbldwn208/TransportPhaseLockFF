"""Relate slow signed detuning to earlier/later optical windings in one I/Q record.

A 20.83 µs block spans five nominal 1024-clock frequency-estimator windows.
Use raw measured phase increments. Reconstruct averaged detuning only; the
Matisse piezo actuator voltage and Tek time origin are unknown.
"""
from pathlib import Path
import csv
import numpy as np
out=Path(__file__).resolve().parent
with np.load(next((Path.home()/'Downloads').glob('ScopeCaptureMatchedSettings*202558*.npz'))) as a:
    z=a['i_adc_counts'].astype('complex64')
    z.imag=a['q_adc_counts'];fs=float(a['sample_rate_hz'])
dphi=np.angle(z[1:]*z[:-1].conj())
phase=np.r_[0,np.cumsum(dphi,dtype='f8')/(2*np.pi)]
preferred=(np.angle(np.mean(z/abs(z),dtype='complex128'))-np.angle(z[0]))/(2*np.pi)
rel=phase-preferred
lvl=np.rint(rel).astype('int32')
touch=np.flatnonzero(abs(rel-lvl)<.1)
arrivals=touch[1:][np.diff(lvl[touch])!=0]
span=5*256
dt_s=span/fs
freq_khz=abs(np.diff(phase[::span]))/(dt_s*1e3)
num=len(freq_khz)
slips=np.bincount(arrivals//span,minlength=num)[:num]
ix=np.arange(4,num-4)
q1,q3=np.quantile(freq_khz[ix],[.25,.75])
rows=[]
for lag in [-3,-2,-1,1,2,3]:
    for label,mask in [('bottom',freq_khz[ix]<=q1),('top',freq_khz[ix]>=q3)]:
        rate=slips[ix[mask]+lag].mean()/dt_s
        rows.append((lag*dt_s*1e6,label,q1,q3,rate))
with (out/'iq_detuning_before_after.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['winding_bin_center_minus_detuning_bin_center_us','detuning_quartile','p25_abs_detuning_kHz','p75_abs_detuning_kHz','mean_windings_per_s'])
    w.writerows(rows)
print(rows[4:8])
