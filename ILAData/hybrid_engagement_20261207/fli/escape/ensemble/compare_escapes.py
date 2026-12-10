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

out = Path(__file__).resolve().parent
source = next((Path.home()/'Downloads').glob('ScopeCaptureMatchedSettings*205759*.npz'))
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
dec = 16
fout = fs/dec
# Use trailing antialias FIR with 1.04 µs group delay. Native frequency
# sample at n uses phase[n-1:n+1]; no future phase enters pre-exit features.
fir = firwin(129,1.4e6,fs=fs)
freq = upfirdn(fir,np.r_[0,step]*fs/(2*np.pi),down=dec)[:1+len(step)//dec]
signals = {}
for name,band in [('slow',(2e3,8e3)),('peak',(180e3,230e3)),('fast',(100e3,300e3))]:
    sos = butter(2,band,'bandpass',fs=fout,output='sos')
    s = sosfilt(sos,freq)
    f0 = np.sqrt(np.prod(band))
    f = np.array([f0-1,f0+1])
    h = sosfreqz(sos,worN=f,fs=fout)[1]
    delay = -np.diff(np.unwrap(np.angle(h)))[0]/(4*np.pi)
    print(name,'IIR group delay at geometric center (µs)',round(delay*1e6,2))
    signals[name] = s
windows = [(-75,-50),(-50,-25),(-25,-10),(-10,-2),(-5,-1),(-2,0)]
names=['slow_rms','signed_slow_mean','peak_rms','fast_rms']
def features(sample,d,s0,s1):
    # Both event/control timestamp and window end round toward the past.
    lo=int(np.floor((sample/fs+s0*1e-6)*fout))
    hi=int(np.floor((sample/fs+s1*1e-6)*fout))
    a=signals['slow'][lo:hi]
    return np.asarray([np.sqrt(np.mean(a*a)),d*np.mean(a),
                         np.sqrt(np.mean(signals['peak'][lo:hi]**2)),
                         np.sqrt(np.mean(signals['fast'][lo:hi]**2))])/1e3
rows=[]
for i in np.flatnonzero((residence>=100e-6) & (entry/fs>.001)):
    # Same age since previous confirmed winding in up to ten nearest-in-time
    # other dwells surviving that age by at least 15 µs. A prospective value
    # at the same absolute age avoids a simple long-vs-short comparison.
    eligible = np.flatnonzero((residence>residence[i]+15e-6)&(entry/fs>.001))
    eligible = eligible[np.argsort(abs(entry[eligible]-entry[i]))[:10]]
    if len(eligible)<3: continue
    for a,b in windows:
        v=features(onset[i], direction[i],a,b)
        controls=np.array([features(entry[j]+onset[i]-entry[i], direction[i],a,b) for j in eligible])
        # In directional controls use the upcoming case direction for each
        # member of its risk set to test association with that exit direction.
        for j,metric in enumerate(names):
            rows.append(dict(index=i,entry_ms=entry[i]/fs*1e3,residence_us=residence[i]*1e6,
                direction=direction[i],confirm_ms=ev[i+1]/fs*1e3,onset_ms=onset[i]/fs*1e3,
                start_us=a,end_us=b,controls=len(eligible),metric=metric,
                case_kHz=v[j],control_mean_kHz=controls[:,j].mean()))
with (out/'per_escape.csv').open('w',newline='') as stream:
    w=csv.DictWriter(stream,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
rng=np.random.default_rng(42)
stat=[]
for a,b in windows:
    for name in names:
        selected=[r for r in rows if r['start_us']==a and r['metric']==name]
        case=np.array([r['case_kHz'] for r in selected])
        control=np.array([r['control_mean_kHz'] for r in selected])
        difference=case-control
        # Descriptive temporal block bootstrap, 5 ms groups. Reused controls
        # and repeated correlated visits limit any population interpretation.
        block=np.array([int(r['onset_ms']//5) for r in selected])
        sums=np.bincount(block,weights=difference)
        weights=np.bincount(block)
        sample=rng.integers(0,len(sums),(6000,len(sums)))
        boot=sums[sample].sum(1)/weights[sample].sum(1)
        ci=np.percentile(boot,[2.5,97.5])
        stat.append(dict(start_us=a,end_us=b,metric=name,n=len(case),case_kHz=case.mean(),control_kHz=control.mean(),
                         difference_kHz=difference.mean(),CI_low_kHz=ci[0],CI_high_kHz=ci[1]))
with (out/'timing_by_band.csv').open('w',newline='') as stream:
    w=csv.DictWriter(stream,fieldnames=stat[0]);w.writeheader();w.writerows(stat)
for r in stat:
    print(r['start_us'],r['end_us'],r['metric'],r['n'],*[round(r[s],2) for s in ['case_kHz','control_kHz','difference_kHz','CI_low_kHz','CI_high_kHz']])
j=np.argmax(residence)
print('N, eligible',len(residence),sum(residence>=100e-6),'longest entry/onset/confirmation ms/dir',entry[j]/fs*1000,onset[j]/fs*1000,ev[j+1]/fs*1000,direction[j])
for a,b in windows:
    print('longest',a,b,*np.round(features(onset[j],direction[j],a,b),2))

# At 300 µs the 2–8 kHz filter has mostly forgotten the previous slip. Show
# disjoint windows to avoid plotting overlapping confidence intervals as data.
display_windows=[(-75,-50),(-50,-25),(-25,-10),(-10,-2),(-2,0)]
minimum_us=300
fig,axes=plt.subplots(1,3,figsize=(10.2,3.3),layout='constrained')
for ax,metric,title in zip(axes,['slow_rms','peak_rms','fast_rms'],
                           ['2–8 kHz','180–230 kHz','100–300 kHz']):
    for field,label,color in [('case_kHz','Upcoming escape','#a33f1e'),
                              ('control_mean_kHz','Still trapped','#226486')]:
        averages=[]
        for a,b in display_windows:
            vals=[r[field] for r in rows if r['start_us']==a and r['end_us']==b
                  and r['metric']==metric and r['residence_us']>=minimum_us]
            averages.append(np.mean(vals))
        x=np.array(display_windows).mean(axis=1)
        ax.plot(x, averages,'o-',label=label,color=color)
    ax.grid(alpha=.22)
    ax.set(title=title,xlabel='Time before final departure (µs)',ylim=(0,None))
axes[0].set_ylabel('Mean window frequency RMS (kHz)')
axes[-1].legend(frameon=False,fontsize=8)
fig.suptitle('120 escapes after ≥300 µs and controls at the same residence time')
fig.savefig(out/'precursors_after_long_dwells.png',dpi=165)
