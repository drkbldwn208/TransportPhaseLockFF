"""Drive a delayed sinusoidal phase loop with previously measured slow-lock frequency noise.

Test whether the available EOM frequency pull suffices under realistic forcing.
The baseline traces were recorded on a different day and the slow-loop settings
differed. Treat them as illustrative forcing, without fitting a plant delay.
"""
import csv
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
from numba import njit
from scipy.signal import welch

out=Path(__file__).resolve().parent
source=Path.home()/'Downloads'
fs=7.68e6
n=1048575
pull_hz=.93e6*1.8*.190  # Hz/V at Sirah times MON/IF slope times IF peak voltage

@njit
def evolve(input_turns, gain_hz, delay_s, substeps):
    dt=1/(fs*substeps)
    delay_steps=round(delay_s/dt)
    ring=np.zeros(delay_steps+1)
    phase=np.zeros(len(input_turns)+1)
    i=0
    for n,increment in enumerate(input_turns):
        x=phase[n]
        for j in range(substeps):
            past=ring[(i-delay_steps) % len(ring)]
            x += increment/substeps - dt*gain_hz*np.sin(2*np.pi*past)
            i=(i+1) % len(ring)
            ring[i]=x
        phase[n+1]=x
    return phase

def measured_phase(path):
    with np.load(path) as a:
        group=round(float(a['sample_rate_hz'])/fs)
        z=a['i_adc_counts'][:n*group].astype('complex64')
        z.imag=a['q_adc_counts'][:len(z)]
        z=z.reshape(-1,group).mean(axis=1)
    angle=np.angle(z[1:]*z[:-1].conj())
    assert abs(angle).max()<np.pi*.95
    return np.r_[0,np.cumsum(angle,dtype='f8')/(2*np.pi)]

def metrics(turns):
    # Omit 1.3 ms for startup. Count arrivals at neighboring equivalent phases.
    w=turns[10000:]
    resultant=np.mean(np.exp(2j*np.pi*w))
    y=w-np.angle(resultant)/(2*np.pi)
    level=np.rint(y)
    visited=level[abs(y-level)<.1]
    rate=abs(np.diff(visited)).sum()*fs/(len(w)-1)
    f,p=welch(np.diff(w)*fs,fs,nperseg=16384)
    band=(f>=200e3)&(f<300e3)
    return [abs(resultant)**2,rate,np.sqrt(p[band].sum()*(f[1]-f[0]))]

if __name__=='__main__':
    files=sorted(source.glob('FreqLockOnly_ch0_D5_20261206_*.npz'))
    delays_us=[0,.15,.3,.6,.85,1.05,1.2]
    obs=metrics(measured_phase(next(source.glob('ScopeCaptureMatchedSettings*202558*.npz'))))
    rows=[]
    for path in files:
        inc=np.diff(measured_phase(path))
        for d in delays_us:
            m=metrics(evolve(inc,pull_hz,d*1e-6,4))
            rows.append([path.stem.split('_')[-2],d,4,*m])
        for d in [0,.6,1.2]:
            rows.append([path.stem.split('_')[-2],d,8,*metrics(evolve(inc,pull_hz,d*1e-6,8))])
    with (out/'noise_driven_loop.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['forcing_or_observation','assumed_delay_us','substeps',
            'unit_phasor_coherent_fraction','completed_turn_transitions_per_s','FM_rms_200_to_300kHz_Hz'])
        w.writerows(rows);w.writerow(['EOM on measurement','','',*obs])
    fig,axes=plt.subplots(1,3,figsize=(11.3,3.4),layout='constrained')
    for j,(ax,factor,title,units) in enumerate(zip(axes,[100,1e-3,1e-3],
                    ['Phase-only carrier','Completed windings','200–300 kHz frequency noise'],
                    ['Power fraction (%)','Transitions / ms','RMS detuning (kHz)'])):
        for p in files:
            name=p.stem.split('_')[-2]
            r=np.array([z[1:] for z in rows if z[0]==name and z[2]==4])
            ax.plot(r[:,0],r[:,2+j]*factor,'o-',lw=1.4,ms=4,label=f'Drive {name}')
        ax.axhline(obs[j]*factor,color='#702f36',lw=1.6,ls='--',label='EOM on measurement')
        ax.set(xlabel='Assumed total delay (µs)',ylabel=units,title=title)
        ax.grid(axis='y',alpha=.2)
        ax.spines[['top','right']].set_visible(False)
    axes[0].legend(fontsize=8)
    fig.savefig(out/'noise_driven_loop.png',dpi=165)
    print('Observed',obs)
    for r in rows:
        if r[2]==4 and r[1] in (0,.6,1.2): print(r)
