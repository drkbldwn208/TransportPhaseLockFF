"""Compare post-burst optical FM against the independently fitted, signed FRA response.

Use the physical preamp pickoff as the excitation to the model. All time windows
refer to gate-off. I and Q use the measured on-burst drive as their phase origin.
"""
from pathlib import Path
from collections import defaultdict
import json
import sys

import numpy as np
import pandas as pd
from scipy.optimize import root
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"red_pitaya_eom_ringdown"))
from ringdown_analysis import demodulate, coherent_average, fit_decay, _fit_envelope

BASE = Path.home() / 'Desktop/falcmon-rp-data/red_pitaya_eom_ringdown/ringdown_records'
MAIN = 'preamp_20261213_223332_316910'
CHECK = 'preamp_20261213_222539_340880'
MODES = np.loadtxt(HERE.parent/'eom_inverse_20261211/noise_optimized/mechanical_modes.csv',
                   skiprows=1, delimiter=',')
NEAR_HZ = [218860,219360,219860]

def numerator_zero():
    """Find the RHP zero for exactly the coefficients used in this replay, in kHz."""
    def transfer(xy):
        s = complex(*xy)
        h = 1.079 + sum(g*c*w/(s*s + w*s + c*c) for c,w,g,_ in MODES)
        return [h.real,h.imag]
    solution = root(transfer,[4.4,219.3])
    assert solution.success and solution.x[0] > 0
    return complex(*solution.x)

RHP = numerator_zero()


def predict(drive_counts, m, with_modes, mirror=False):
    fs = m["sample_rate_hz"]
    v1, v2 = m["adc_ranges_v"]
    drive_v = (drive_counts - np.mean(drive_counts[:m["pre_samples"]]))*v2/8192
    n = len(drive_v)
    nfft = 1 << (2*n-1).bit_length()  # zero padding allows the longest mode to decay
    f = np.fft.rfftfreq(nfft, 1/fs) / 1000
    H = np.full(len(f), 1.079, complex)
    if with_modes:
        for center, width, weight, lifetime_us in MODES:
            H += weight*center*width/(center**2 - f**2 + 1j*width*f)
    if mirror:
        # Reflect the RHP pair only. Magnitude, all poles and smooth delay stay identical.
        z = RHP
        s = 1j*f
        ratio = ((s+z)*(s+z.conjugate())) / ((s-z)*(s-z.conjugate()))
        np.testing.assert_allclose(np.abs(ratio),1.,atol=1e-12)
        H *= ratio
    H *= 1e6*np.exp(-2j*np.pi*f*1000*185e-9)  # smooth amplifier delay, Hz/V
    fm = np.fft.irfft(np.fft.rfft(drive_v, nfft)*H, nfft)[:n]
    turns = np.r_[0., np.cumsum((fm[1:]+fm[:-1])/(2*fs))]
    t = np.arange(n)/fs
    beat_sign = 1 if m["beat_above_lo"] else -1
    mixer_counts = 0.18*8192/v1 * np.cos(2*np.pi*(m["if_hz"]*t + beat_sign*turns))
    pair = np.column_stack((mixer_counts, drive_counts))
    return demodulate(pair, m, adc_ranges_v=(v1,v2), if_hz=m["if_hz"],
                      beat_above_lo=m["beat_above_lo"])["fm_hz_per_v"]/1000

def rms(x):
    return np.sqrt(np.nanmean(abs(x)**2))

def measure(run):
    groups = defaultdict(list)
    rows, tails, summaries, curves = [], [], [], []
    for path in sorted((BASE/run).glob('*Hz_*.npz')):
        groups[int(path.name.split('Hz_')[0])].append(path)
    if not groups:
        raise FileNotFoundError(BASE/run)
    for f, paths in groups.items():
        shots, drives = [], []
        for path in paths:
            with np.load(path,allow_pickle=False) as rec:
                m = json.loads(rec['metadata_json'].item())
                pair = rec['adc_pairs']
            assert m['mixer_input']==1 and m['pickoff']=='preamp' and m['eq_mode']=='bypass'
            s = demodulate(pair, m, adc_ranges_v=m['adc_ranges_v'], if_hz=m['if_hz'],
                           beat_above_lo=m['beat_above_lo'])
            accept = not s['flags'] and s['good_if_fraction']>=.8
            on = (s['time_s']>-.00065)&(s['time_s']<-.00005)
            steady = np.nanmean(s['fm_hz_per_v'][on])/1000 if accept else complex(np.nan,np.nan)
            rows.append([run,f,path.name,m['capture_utc'],m['amplitude_codes'],2000*s['drive_peak_v'],
                         s['if_peak_v'],s['good_if_fraction'],accept,'|'.join(s['flags']),
                         steady.real,steady.imag])
            if accept:
                drives.append(pair[:,1].astype(float))
                shots.append(s)
        if len(shots)<3:
            continue
        average = coherent_average(shots)
        t = average['time_s']
        y = average['fm_hz_per_v']/1000
        sem = average['fm_sem_hz_per_v']/1000
        y[average['valid_count']<=len(shots)//2] = np.nan
        u = np.mean(drives,axis=0)
        v_peak = np.mean([s['drive_peak_v'] for s in shots])
        prompt, full = predict(u, m, False), predict(u, m, True)
        mirrored = predict(u,m,True,mirror=True)
        mask = (t>25e-6)&(t<.001)&np.isfinite(y+prompt+full+mirrored)
        on = (t>-.00065)&(t<-.00005)
        tail = (t>.00012)&(t<.0014)
        electrical = average['drive_relative']
        consistent = np.real(np.vdot(full[mask],y[mask]))/(np.linalg.norm(full[mask])*np.linalg.norm(y[mask]))
        ratio = np.nanmean(y[on])/np.nanmean(full[on])
        summaries.append([run,f,len(shots),2000*v_peak,abs(np.nanmean(y[on])),abs(np.mean(full[on])),
                          abs(ratio),np.angle(ratio,deg=True),rms(electrical[mask]),max(abs(electrical[mask])),
                          rms(y[mask]-prompt[mask]),rms(y[mask]-full[mask]),rms(y[mask]-mirrored[mask]),rms(sem[mask]),consistent,
                          rms(y[mask])*v_peak,rms(y[mask]-full[mask])*v_peak,mask.sum()])
        curves.append(pd.DataFrame(dict(run=run,drive_hz=f,time_us=t*1e6,voltage_peak_v=v_peak,
            in2_relative=abs(electrical),n=average['valid_count'],i_khz_v=y.real,q_khz_v=y.imag,
            sem_khz_v=sem,pred_i_khz_v=full.real,pred_q_khz_v=full.imag,
            prompt_i_khz_v=prompt.real,prompt_q_khz_v=prompt.imag,
            mirror_i_khz_v=mirrored.real,mirror_q_khz_v=mirrored.imag)))
        if f in NEAR_HZ:
            for start_us in [120,250,400]:
                sel=tail & (t>=start_us*1e-6)
                fit = fit_decay(shots,m['frequency_hz'],start_s=start_us*1e-6,stop_s=.0014)
                model = _fit_envelope(t[sel],full[sel],m['frequency_hz'])
                tails.append([run,f,start_us,fit['mode_hz'],fit['mode_sem_hz'],fit['tau_s']*1e6,
                              fit['tau_sem_s']*1e6,model['mode_hz'],model['tau_s']*1e6,
                              '|'.join(fit['flags'])])
    shots_df = pd.DataFrame(rows,columns=['run','drive_hz','filename','capture_utc','peak_codes',
                     'input_mvpp','if_peak_v','fraction_valid_bins','accepted','flags','steady_i_khz_v','steady_q_khz_v'])
    summary_df = pd.DataFrame(summaries,columns=['run','drive_hz','accepted','input_mvpp',
                     'steady_khz_v','model_steady_khz_v','steady_ratio','steady_error_deg',
                     'post_drive_rms_fraction','post_drive_max_fraction','prompt_error_khz_v','model_error_khz_v','mirror_error_khz_v',
                     'sem_rms_khz_v','signed_cosine','observed_tail_rms_khz','model_error_rms_khz','bin_count'])
    tail_df = pd.DataFrame(tails,columns=['run','drive_hz','start_us','mode_hz','mode_sem_hz','tau_us',
                     'tau_sem_us','model_fit_hz','model_fit_tau_us','flags'])
    return shots_df, summary_df, tail_df, pd.concat(curves)

def plot(curves):
    fig, axes = plt.subplots(3, 2, figsize=(11.4,7.2),sharex=True, layout='constrained')
    order = [207740, 212920, 218860, 219860, 219360, 220440]
    for k,(ax,f) in enumerate(zip(axes.flat,order)):
        r = curves[curves.drive_hz==f]
        use = r.time_us.between(-145,1160)
        r=r[use]
        t = r.time_us.to_numpy()
        v = r.voltage_peak_v.to_numpy()
        for name, color in [('i','#116698'),('q','#b1481c')]:
            y = r[name+'_khz_v'].to_numpy()*v
            uncertainty=r.sem_khz_v.to_numpy()*v
            ref = r['pred_'+name+'_khz_v'].to_numpy()*v
            ax.fill_between(t,y-uncertainty,y+uncertainty,color=color,alpha=.13, lw=0)
            ax.plot(t,y,color=color,lw=1.5,label='Measured '+name.upper())
            ax.plot(t,ref,color=color,lw=1.6,ls='--',label='FRA prediction '+name.upper())
        ax.axvline(0,color='.35', lw=.9)
        ax.axhline(0,color='.65', lw=.65,zorder=0)
        ax.axvspan(-145,0,facecolor='#d0cec4',alpha=.3,lw=0)
        ax.set_xlim(-145,1150)
        ax.set_xticks([0,200,400,600,800,1000])
        ax.grid(alpha=.16)
        ax.spines[['top','right']].set_visible(False)
        ax.set_title(f'{f/1000:.2f} kHz burst',loc='left',fontsize=11)
        if k%2==0:
            ax.set_ylabel('Optical FM (kHz peak)')
        if k>=4:
            ax.set_xlabel('Time from burst turn-off (µs)')
        if k==0:
            ax.legend(fontsize=8.1,ncol=2,loc='upper right',frameon=False)
    fig.suptitle('Custom amplifier and intermediate EOM electrode   •   16 bursts per frequency',fontsize=14)
    fig.savefig(HERE/'ringdown_comparison.png',dpi=165)
    plt.close(fig)

def mirror_plot(data):
    fig,axes=plt.subplots(2,2, figsize=(10,5.5),sharex=True,layout='constrained')
    for row,f in zip(axes,[219360,220440]):
        r=data[(data.drive_hz==f)&data.time_us.between(-150,930)]
        t=r.time_us.to_numpy()
        v=r.voltage_peak_v.to_numpy()
        for ax,key in zip(row,['i','q']):
            y=r[key+'_khz_v'].to_numpy()*v
            e=r.sem_khz_v.to_numpy()*v
            ax.axvspan(-150,0,color='#e6e2d8',alpha=.65,lw=0)
            ax.axhline(0,color='.68',lw=.65)
            ax.axvline(0,color='.4',lw=.8)
            ax.fill_between(t,y-e,y+e,color='#086c95',alpha=.15,lw=0)
            ax.plot(t,y,color='#086c95',lw=1.6,label='Data')
            ax.plot(t,r['pred_'+key+'_khz_v'].to_numpy()*v,'--',color='#3b3935',lw=1.7,label='Fixed FRA fit')
            ax.plot(t,r['mirror_'+key+'_khz_v'].to_numpy()*v,':',color='#c94f19',lw=2.3,label='Same magnitude, mirrored zero')
            ax.set_title(f'{f/1000:.2f} kHz burst  ·  {key.upper()} quadrature',loc='left',fontsize=11)
            ax.spines[['top','right']].set_visible(False)
            ax.set_xlim(-150,930)
            ax.grid(alpha=.16)
        row[0].set_ylabel('Optical FM (kHz peak)')
    for ax in axes[1]:
        ax.set_xlabel('Time from turn-off (µs)')
    axes[0,1].legend(loc='lower right',fontsize=8,frameon=False)
    fig.suptitle('Ringdown distinguishes two models with identical gain spectra',fontsize=13)
    fig.savefig(HERE/'mirror_comparison.png',dpi=165)
    plt.close(fig)


def matched_onburst(data):
    # Remove all differences in the steady phasor, even allowing separate
    # gain and phase at every drive. Test only the post-off dynamics.
    comparisons=[]
    for f,r in data.groupby('drive_hz'):
        on = r.time_us.between(-650,-50)
        off = r.time_us.between(25,1000)
        measured = r.i_khz_v + 1j*r.q_khz_v
        for name in ['pred','mirror']:
            model = r[name+'_i_khz_v'] + 1j*r[name+'_q_khz_v']
            scale = measured[on].mean()/model[on].mean()
            err = measured[off]-scale*model[off]
            comparisons.append([f,name,abs(scale),np.angle(scale,deg=True),rms(err),len(err)])
    table=pd.DataFrame(comparisons,columns=['drive_hz','model','on_gain','on_phase_deg','rms_error_khz_v','bins'])
    table.to_csv(HERE/'matched_onburst.csv',index=False,float_format='%.9g')
    for name,r in table.groupby('model'):
        print(name,'steady-matched RMS error (kHz/V)',np.sqrt(np.average(r.rms_error_khz_v**2,weights=r.bins)))


def main():
    results = [measure(MAIN),measure(CHECK)]
    for name,group in zip(['shots','fixed_prediction','late_tails','traces'],zip(*results)):
        pd.concat(group).to_csv(HERE/(name+'.csv'),index=False,float_format='%.9g')
    plot(results[0][3])
    mirror_plot(results[0][3])
    matched_onburst(results[0][3])
    print('Fitted pair s/(2π) in kHz',RHP)
    for shots,summary,tails,_ in results:
        print(shots.run.iloc[0],len(shots),shots.accepted.sum(),shots.fraction_valid_bins.describe())
        print(summary.drop(columns='run').round(4).to_string(index=False))
        print(tails.drop(columns='run').round(2).to_string(index=False))
        for field in ['prompt_error_khz_v','model_error_khz_v','mirror_error_khz_v','sem_rms_khz_v']:
            print(field,np.sqrt(np.average(summary[field]**2,weights=summary.bin_count)))

if __name__ == '__main__':
    main()
