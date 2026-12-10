"""Compare consecutive P-only and FLI-9 optical beat records in signed phase and frequency."""
from collections import deque
from pathlib import Path
import csv
import json

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import periodogram, resample_poly, welch


def longest_bounded_span(lows, highs, limit_turns):
    """Keep the sliding minimum and maximum of 16-sample blocks; <=0.49 µs timing uncertainty."""
    a, b = deque(), deque()
    left = 0
    best = (0, 0)
    for right, (lo, hi) in enumerate(zip(lows, highs)):
        while a and lows[a[-1]] >= lo:
            a.pop()
        while b and highs[b[-1]] <= hi:
            b.pop()
        a.append(right)
        b.append(right)
        while a and b and highs[b[0]] - lows[a[0]] >= limit_turns:
            if a[0] == left:
                a.popleft()
            if b[0] == left:
                b.popleft()
            left += 1
        if right + 1 - left > best[1]-best[0]:
            best = left, right+1
    return best


def write_rows(name, rows):
    with (out / name).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


out = Path(__file__).resolve().parent
fs_psd = 3.84e6
summaries, windows, spectra, dwells, bands, peaks, trapped_bands = [], [], [], [], [], [], []
fig, axs = plt.subplots(2, 2, figsize=(11.3, 7.1), layout='constrained')
for label, tag, color in [('P only','202558','#7b8088'),('FLI 9 + gain increase','205759','#136a87')]:
    with np.load(next((Path.home()/'Downloads').glob(f'ScopeCaptureMatchedSettings*{tag}*.npz'))) as d:
        z=d['i_adc_counts'].astype('complex64')
        z.imag=d['q_adc_counts']
        fs=float(d['sample_rate_hz'])
        meta=json.loads(str(d['metadata_json']))
    assert not meta['settings_changed'] and not meta['monitor_status'] & 12
    amp=abs(z)
    inc=np.angle(z[1:]*z[:-1].conj())
    assert abs(inc).max()<np.pi/2 and amp.min()>0
    turns=np.r_[float(np.angle(z[0])),float(np.angle(z[0]))+np.cumsum(inc,dtype=float)]/(2*np.pi)
    center=np.angle(np.mean(z/amp,dtype='complex128'))/(2*np.pi)
    phase_rel=turns-center
    nearest=np.rint(phase_rel).astype(int)
    visit=np.flatnonzero(abs(phase_rel-nearest)<0.1)
    ev=np.flatnonzero(np.diff(nearest[visit]))
    events=visit[ev+1]
    step=np.diff(nearest[visit])[ev]
    assert (abs(step)==1).all()
    dur=(len(z)-1)/fs
    coherent=abs(z.mean(dtype='complex128'))**2 / np.mean(amp**2,dtype=float)
    row=dict(label=label,file_timestamp=tag,duration_s=dur,coherent_fraction=coherent,mean_detuning_hz=(turns[-1]-turns[0])/dur,
             pos_slips=sum(step>0),neg_slips=sum(step<0),slips_per_s=len(ev)/dur,
             longest_inter_slip_us=max(np.diff(np.r_[0,events,len(z)-1]))/fs*1e6,
             amp_min_counts=amp.min(),amp_median_counts=np.median(amp),amp_at_slip_median_counts=np.median(amp[events]),
             largest_inc_rad=abs(inc).max(),phase_only_coherent_fraction=abs(np.mean(z/amp,dtype='complex128'))**2)
    summaries.append(row)
    times=np.arange(len(z))[::1024]/fs
    axs[0,0].plot(times*1e3,(turns-turns[0])[::1024],color=color,lw=.85,label=label)
    n=len(z)//16*16
    small=turns[:n].reshape(-1,16)
    lows,highs=small.min(1),small.max(1)
    for lim in (.25,.5,1.):
        l,h=longest_bounded_span(lows,highs,lim)
        a,b=l*16,h*16
        dwells.append(dict(label=label,limit_turns=lim,start_ms=a/fs*1e3,end_ms=(b-1)/fs*1e3,
                           duration_us=(b-a-1)/fs*1e6,rms_about_mean_rad=turns[a:b].std()*2*np.pi))
    # For a single bounded episode a rectangular spectrum gives an exact
    # partition of the native phase variance; boundaries cause some leakage.
    fd,pd=periodogram(turns[a:b]*2*np.pi,fs,window='boxcar',detrend='constant')
    for lo,hi in [(0,1e4),(1e4,1e5),(1e5,2e5),(2e5,3e5),(3e5,1e6),(1e6,fs)]:
        take=(fd>=lo)&(fd<hi)
        trapped_bands.append(dict(label=label,window='longest one-turn span',n_windows=1,lo_hz=lo,hi_hz=min(hi,fs/2),phase_rms_rad=np.sqrt(pd[take].sum()*fd[1])))
    if tag=='205759':
        # Show the longest measured hold with complete turn dynamics visible at both ends.
        plot,axes_hold=plt.subplots(2,1,figsize=(9.8,5.3),layout='constrained',height_ratios=(1.5,1))
        near=center+np.rint(np.mean(turns[a:b])-center)
        pad=round(35e-6*fs)
        time_us=(np.arange(max(0,a-pad),min(len(z),b+pad))-a)/fs*1e6
        show=turns[max(0,a-pad):min(len(z),b+pad)]-near
        axes_hold[0].plot(time_us[::4],2*np.pi*show[::4],lw=.7,c=color)
        axes_hold[0].axvspan(0,(b-a)/fs*1e6,color='#32899d',alpha=.09)
        axes_hold[0].axhline(0,ls='--',lw=.7,c='black')
        axes_hold[0].set(title='Longest FLI interval confined within one turn',xlabel='Time from start of interval (µs)',ylabel='Phase from preferred value (rad)')
        iz=(time_us>590)&(time_us<610)
        axes_hold[1].plot(time_us[iz],2*np.pi*show[iz],lw=1,c=color)
        axes_hold[1].set(title='20 µs inside the same interval',xlabel='Time from start of interval (µs)',ylabel='Phase from preferred value (rad)')
        for ax in axes_hold: ax.grid(alpha=.2);ax.spines[['right','top']].set_visible(False)
        plot.savefig(out/'fli_longest_trapped_interval.png',dpi=160)
    for us in [10,100,1000]:
        n=round(us*fs/1e6); w=turns[:len(z)//n*n].reshape(-1,n)
        span=w.max(1)-w.min(1)
        diff=w.mean(1)-center
        rms=2*np.pi*np.sqrt(w.var(1)+(diff-np.rint(diff))**2)
        if us==100:
            bounded=w[span<1]*2*np.pi
            fc,pc=periodogram(bounded,fs,window='hann',detrend='constant',axis=1)
            for lo,hi in [(1e4,1e5),(1e5,2e5),(2e5,3e5),(3e5,1e6),(1e6,fs)]:
                take=(fc>=lo)&(fc<hi)
                trapped_bands.append(dict(label=label,window='all 100us windows <one turn, Hann',n_windows=len(bounded),lo_hz=lo,hi_hz=min(hi,fs/2),phase_rms_rad=np.sqrt(pc[:,take].sum(1).mean()*fc[1])))
            cutoff=np.linspace(.4,2,81)
            axs[0,1].plot(cutoff,[100*np.mean((rms<th)&(span<1)) for th in cutoff],color=color,label=label,linewidth=2)
        windows.append(dict(label=label,duration_us=us,windows=len(w),quarter_turn=int(sum(span<.25)),half_turn=int(sum(span<.5)),
                            one_turn=int(sum(span<1)),rms_below_0p5_and_one_turn=int(sum((span<1)&(rms<.5))),
                            rms_below_0p7_and_one_turn=int(sum((span<1)&(rms<.7))),rms_below_1_and_one_turn=int(sum((span<1)&(rms<1))),
                            best_rms_rad_if_bounded=rms[span<1].min() if np.any(span<1) else np.nan))
    nu=resample_poly(inc*(fs/(2*np.pi)),1,16)[16:-16]
    f,ps=welch(nu,fs_psd,nperseg=65536)
    spectra.append(ps)
    for lo,hi in [(100,1000),(1000,10000),(10000,100000),(100000,200000),(200000,300000),(300000,400000),(400000,1000000)]:
        sl=(f>=lo)&(f<hi); df=f[1]
        bands.append(dict(label=label,band_lo_hz=lo,band_hi_hz=hi,fm_rms_hz=np.sqrt(ps[sl].sum()*df),
                          phase_rms_rad=np.sqrt((ps[sl]/f[sl]**2).sum()*df)))
    for lo,hi in [(180000,240000),(200000,213000),(213000,235000),(236000,244000),(247000,251000),(300000,900000)]:
        indices=np.where((f>lo)&(f<hi))[0]; idx=indices[np.argmax(ps[indices])]
        baseline=(abs(f-f[idx])>3e3)&(abs(f-f[idx])<12e3)
        peaks.append(dict(label=label,search_low_hz=lo,search_high_hz=hi,f_peak_hz=f[idx],height_dB_re_Hz2_per_Hz=10*np.log10(ps[idx]),
                          above_local_median_db=10*np.log10(ps[idx]/np.median(ps[baseline]))))
    edges=np.geomspace(100,1.1e6,520)
    means=[]; frequencies=[]
    for lo,hi in zip(edges,edges[1:]):
        sl=(f>=lo)&(f<hi)
        if np.any(sl):
            frequencies.append(np.sqrt(lo*hi)); means.append(ps[sl].mean())
    axs[1,0].semilogx(frequencies,10*np.log10(means),color=color,linewidth=1.2)
    sl=(f>=150e3)&(f<=350e3)
    axs[1,1].plot(f[sl]/1e3,10*np.log10(ps[sl]),color=color,linewidth=.9)
    print(row,flush=True)
axes=axs.ravel()
settings=[
    ('Signed phase relative to NCO','Time (ms)','Change from first sample (turns)'),
    ('100 µs windows confined within one turn','RMS limit around preferred phase (rad)','Windows passing (%)'),
    ('Beat-frequency noise','Fourier frequency (Hz)','PSD (dB re 1 Hz²/Hz)'),
    ('Fast-loop band','Fourier frequency (kHz)','PSD (dB re 1 Hz²/Hz)')]
for ax,(title,x,y) in zip(axes,settings):
    ax.set(title=title,xlabel=x,ylabel=y)
    ax.grid(alpha=.22)
    ax.spines[['right','top']].set_visible(False)
axs[0,0].legend();axs[0,1].axvline(.5,color='k',ls='--',lw=.7)
fig.savefig(out/'p_vs_fli.png',dpi=170)
write_rows('phase_noise_while_bounded.csv',trapped_bands)
write_rows('summary.csv',summaries);write_rows('window_counts.csv',windows);write_rows('longest_dwells.csv',dwells);write_rows('noise_bands.csv',bands);write_rows('spectral_peaks.csv',peaks)
np.savetxt(out/'frequency_spectra.csv',np.stack([f,*spectra],axis=1),delimiter=',',header='offset_hz,P_only_Hz2_per_Hz,FLI_Hz2_per_Hz',comments='',fmt='%.8g')
