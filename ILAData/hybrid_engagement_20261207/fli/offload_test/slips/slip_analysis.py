"""Relate optical windings to prior residual phase and fast ripple during P offload."""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, firwin, sosfilt, upfirdn

out = Path(__file__).resolve().parent
sources = Path.home() / "Downloads"
summary, risk_rows, fast_rows, approach_rows = [], [], [], []
colors = ("#52657e", "#00716d", "#b45b21")
bias_bins = (0, .25, .5, .75, 2.5)

for setting in ("no", "intermediate", "high"):
    path, = sources.glob(f"{setting} p gain_ch0*20261207*.npz")
    with np.load(path) as archive:
        z = archive["i_adc_counts"].astype("complex64")
        z.imag = archive["q_adc_counts"]
        fs_hz = float(archive["sample_rate_hz"])
    amplitude = abs(z)
    step_rad = np.angle(z[1:] * z[:-1].conj())
    phase = np.r_[np.angle(z[0]), np.angle(z[0])+np.cumsum(step_rad, dtype=float)]
    phase -= np.angle(np.mean(z/amplitude, dtype="complex128"))
    turns = phase / (2*np.pi)
    well = np.rint(turns).astype("int32")
    visits = np.flatnonzero(abs(turns - well) < .1)
    changes = np.diff(well[visits])
    events = visits[1:][changes != 0]
    directions = changes[changes != 0]
    assert abs(directions).max() == 1
    # Test local amplitude all the way between the two phase neighborhoods.
    departures = visits[:-1][changes != 0]
    local_minima = np.array([amplitude[x:y+1].min() for x, y in zip(departures,events)])
    duration_ms = len(phase)/fs_hz*1e3
    intervals_us = np.diff(events)/fs_hz*1e6
    median_a = np.median(amplitude)
    summary.append(dict(setting=setting, duration_ms=duration_ms, positive=int(sum(directions>0)),
                        negative=int(sum(directions<0)), events_per_ms=len(events)/duration_ms,
                        long_residence_escapes=int(sum(intervals_us>=100)),
                        longest_between_confirmed_us=intervals_us.max(),
                        min_amplitude_over_median=amplitude.min()/median_a, max_adjacent_phase_step_rad=abs(step_rad).max(),
                        event_min_amplitude_ratio_p05=np.percentile(local_minima/median_a,5),
                        event_min_amplitude_ratio_median=np.median(local_minima)/median_a))
    # Align on the final exit past 0.2 turn from the old well on a
    # successful crossing. This is a retrospective description of its shape.
    exit_indices = []
    prior_wells = []
    escape_signs = []
    for j in range(1,len(events)):
        old_well = well[events[j-1]]
        section = abs(turns[events[j-1]:events[j]]-old_well)
        last_inside = events[j-1] + np.flatnonzero(section<.2)[-1]
        if last_inside-events[j-1] < fs_hz*.0001:
            continue
        exit_indices.append(last_inside+1)
        prior_wells.append(old_well)
        escape_signs.append(directions[j])
    dt_us = np.arange(-85, 10, .25)
    offsets = np.rint(dt_us*fs_hz*1e-6).astype(int)
    sign = np.asarray(escape_signs)
    ix = np.asarray(exit_indices)
    old_wells = np.asarray(prior_wells)
    aligned = (phase[ix[:, None]+offsets] - 2*np.pi*old_wells[:,None])*sign[:,None]
    for a,b in [(-80,-60),(-50,-25),(-25,-10),(-10,-5),(-5,-2),(-2,-.5)]:
        means = np.array([(phase[i+round(a*1e-6*fs_hz):i+round(b*1e-6*fs_hz)].mean()
                            -2*np.pi*old)*direction for i,old,direction in zip(ix,old_wells,sign)])
        approach_rows.append(dict(setting=setting,window_start_us=a,window_end_us=b,events=len(ix),
                              p25_rad=np.percentile(means,25),med_rad=np.median(means),p75_rad=np.percentile(means,75),
                              fraction_same_direction=np.mean(means>0)))
    if setting == 'intermediate':
        fig, ax = plt.subplots(figsize=(6.5,3.25),layout='constrained')
        ax.plot(dt_us,aligned.T,lw=.45,alpha=.09,color='#346ea4')
        bounds=np.percentile(aligned,[25,50,75],axis=0)
        ax.fill_between(dt_us,*bounds[[0,2]],alpha=.22,color='#346ea4',label='Middle 50%')
        ax.plot(dt_us,bounds[1],color='#164875',lw=1.8,label='Median')
        ax.axvline(0,color='#615364',ls='--',lw=.9)
        ax.axhline(0,color='gray',lw=.6)
        ax.set(xlabel='Time from final exit of ±0.2-turn well (µs)',ylabel='Phase toward next winding (rad)',
               title=f'Intermediate P · {len(ix)} escapes after ≥100 µs residence',ylim=(-3.5,7))
        ax.legend(frameon=False,loc='upper left')
        fig.savefig(out/'intermediate_escape_waveforms.png',dpi=170)
        plt.close(fig)
    summary[-1]['transition_p50_us'] = np.median((events-departures)/fs_hz*1e6)
    summary[-1]['transition_p90_us'] = np.percentile((events-departures)/fs_hz*1e6,90)
    print(summary[-1], flush=True)
    # Count completely observed future windows, including the last quiet part of the shot.
    # Test slip risk at 5 µs spacing given 100 µs of prior residence and a
    # current position within ±π/2 of the occupied well. Observations overlap.
    dec = 16
    t = np.arange(round(fs_hz*.001),len(phase)-round(fs_hz*50e-6),round(fs_hz*5e-6))
    idx = np.searchsorted(events,t,side="right")
    old = np.r_[0,events][idx]
    new = np.r_[events, len(phase)+1][idx]
    new_dir = np.r_[directions, 0][idx]
    use = ((t-old)>=fs_hz*100e-6) & (abs(turns[t]-well[old])<=.25)
    t,old,new,new_dir = t[use],old[use],new[use],new_dir[use]
    start = (t-round(fs_hz*25e-6))//dec
    stop = t//dec
    def trailing(x):
        area = np.r_[0, np.cumsum(x, dtype=float)]
        return (area[stop]-area[start])/(stop-start)
    bias_rad = trailing(phase[::dec])-well[old]*2*np.pi
    antialias = upfirdn(firwin(129,1.4e6,fs=fs_hz),phase,down=dec)
    fast = sosfilt(butter(2,[180e3,300e3],btype="bandpass",fs=fs_hz/dec,output="sos"),antialias)
    fast_rms_rad = np.sqrt(trailing(fast**2))
    soon = (new-t)<=50e-6*fs_hz
    fast_quartile = np.zeros(len(t), dtype=int)
    for band in np.unique((abs(bias_rad)/.05).astype(int)):
        same_bias = np.flatnonzero((abs(bias_rad)/.05).astype(int)==band)
        if len(same_bias) < 8:
            continue
        ranked = same_bias[np.argsort(fast_rms_rad[same_bias])]
        n = len(ranked)//4
        fast_quartile[ranked[:n]] = -1
        fast_quartile[ranked[-n:]] = 1
    for lo,hi in zip(bias_bins[:-1], bias_bins[1:]):
        b = (abs(bias_rad)>=lo) & (abs(bias_rad)<hi)
        hits = b & soon
        risk_rows.append(dict(setting=setting,bias_lo_rad=lo,bias_hi_rad=hi,anchors=b.sum(),
                              hits=hits.sum(),risk=np.mean(soon[b]) if b.any() else np.nan,
                              distinct_future_slips=len(np.unique(new[hits])),
                              fraction_direction_matches_prior_phase=np.mean(np.sign(bias_rad[hits])==new_dir[hits]) if hits.any() else np.nan))
    for group in (-1,1):
        w = (fast_quartile==group) & (abs(bias_rad)<2.5)
        fast_rows.append(dict(setting=setting,fast_quartile=("lower" if group==-1 else "upper"),
                              mean_ripple_rms_rad=fast_rms_rad[w].mean(),
                              mean_abs_bias_rad=abs(bias_rad[w]).mean(),anchors=w.sum(),risk=np.mean(soon[w])))
    print(risk_rows[-4:],fast_rows[-2:],flush=True)

for name,rows in [("slips",summary),("escape_approach",approach_rows),("antecedent_phase_risk",risk_rows),("bias_matched_fast_risk",fast_rows)]:
    with (out / f"{name}.csv").open("w",newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

fig, axes = plt.subplots(1,2,figsize=(9.2,3.7),layout="constrained")
for setting,color in zip(("no","intermediate","high"),colors):
    data = [v for v in risk_rows if v["setting"]==setting]
    axes[0].plot(range(4),[v["risk"]*100 for v in data],"o-",color=color,label=f"{setting.capitalize()} P")
    data = [v for v in fast_rows if v["setting"]==setting]
    axes[1].plot([0,1],[v["risk"]*100 for v in data],"o-",color=color)
axes[0].set(xticks=range(4),xticklabels=["<0.25","0.25–0.5","0.5–0.75","0.75–2.5"],
            xlabel="Absolute preceding 25 µs mean phase (rad)",ylabel="Winding in next 50 µs (%)",
            title="Phase displacement warns of escape")
axes[1].set(xticks=[0,1],xticklabels=["Bottom quartile","Top quartile"],xlim=(-.25,1.25),
            xlabel="Prior 180–300 kHz RMS at matched phase bias", ylabel="Winding in next 50 µs (%)",
            title="Fast ripple at comparable slow displacement")
for ax in axes:
    ax.grid(axis="y",alpha=.2)
    ax.spines[["top","right"]].set_visible(False)
axes[0].legend(frameon=False)
fig.savefig(out/"residual_winding_risk.png",dpi=170)
