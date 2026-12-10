"""Compare completed windings with the prominent low-frequency beat fluctuation.

The 250–500 Hz feature has a changing phase. A zero-phase bandpass plus Hilbert
phase tracks its cycle; this is an association within one signal, not an independent drive.
"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

out = Path(__file__).resolve().parent
fig,(ax1,ax2)=plt.subplots(1,2,figsize=(10,3.7),layout='constrained')
rows=[]
for tag,label,col in [('202558','P only','#7b8088'),('205759','FLI 9 + gain increase','#136a87')]:
    with np.load(next((Path.home()/'Downloads').glob(f'ScopeCaptureMatchedSettings*{tag}*.npz'))) as d:
        fs=float(d['sample_rate_hz']); z=d['i_adc_counts'].astype('complex64'); z.imag=d['q_adc_counts']
    turns=np.r_[np.angle(z[0]),np.angle(z[0])+np.cumsum(np.angle(z[1:]*z[:-1].conj()),dtype=float)]/(2*np.pi)
    center=np.angle(np.mean(z/abs(z),dtype='complex128'))/(2*np.pi)
    n=round(10e-6*fs)
    nu=np.diff(turns[::n])*fs/n
    t=(np.arange(len(nu))+0.5)*n/fs
    slow=sosfiltfilt(butter(3,[250,500],fs=fs/n,btype='bandpass',output='sos'),nu)
    # Discard 20 ms at each boundary where the bandpass and Hilbert transform can ring.
    analytic=hilbert(slow)
    phase_grid=np.unwrap(np.angle(analytic))
    tmin,tmax=t[0]+.02,t[-1]-.02
    use=(t>=tmin)&(t<tmax)
    print(tag, 'band 250–500 Hz RMS detuning kHz', round(np.std(slow[use])/1e3,1))
    rel=turns-center; close=np.rint(rel)
    v=np.flatnonzero(abs(rel-close)<.1)
    dc=np.diff(close[v]); event=v[1:][dc!=0]
    arrow=dc[dc!=0]
    retained=(event/fs>=tmin)&(event/fs<tmax)
    event=event[retained]; arrow=arrow[retained]
    # Phase zero is maximum positive detuning of the fitted fundamental.
    def cycle(time_s):return (np.interp(time_s,t,phase_grid)/(2*np.pi))%1
    h=np.linspace(0,1,17); mid=(h[1:]+h[:-1])/2
    exposure=np.histogram(cycle(t[use]),h)[0]*n/fs
    rates=[np.histogram(cycle(event[arrow==s]/fs),h)[0]/exposure for s in (1,-1)]
    avg=np.histogram(cycle(t[use]),h,weights=nu[use])[0]/(exposure*fs/n)
    ax1.plot(mid,avg/1e3,'o-',ms=3,color=col,label=label)
    ax2.plot(mid,(rates[0]+rates[1])/1e3,'o-',ms=3,color=col,label=label)
    print('range rate k/s',np.round((rates[0]+rates[1])/1e3,1),'positive',np.round(rates[0]/1e3,1))
    for i,x in enumerate(mid):
        rows.append(dict(setting=label,band_low_hz=250,band_high_hz=500,cycle_fraction=x,folded_mean_nu_hz=avg[i],
            positive_transitions_per_s=rates[0][i],negative_transitions_per_s=rates[1][i],total_time_s=exposure[i]))
for ax,title,unit in zip((ax1,ax2),('Signed mean beat detuning','Completed windings in both directions'),('Frequency offset (kHz)','Transitions per millisecond')):
    ax.set(title=title,xlabel='Phase of 250–500 Hz beat fluctuation (cycles)',ylabel=unit)
    ax.spines[['right','top']].set_visible(False);ax.grid(alpha=.22)
ax2.legend()
fig.savefig(out/'slips_vs_slow_line.png',dpi=170)
with (out/'slips_vs_slow_line.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
