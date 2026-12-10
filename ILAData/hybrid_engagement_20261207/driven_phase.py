"""Predict mixer fringes by integrating the recorded FALC MON voltage into phase.

The beat is defined positive early in the record. The signed detector phase and
MON-to-driver transfer function were not measured. Test one external actuator
gain, one detuning per shot, and a memoryless actuator. The late count interval
is fixed before looking at CH3. The initial optical phase comes from early CH3.
"""
from pathlib import Path
import csv
import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.ndimage import median_filter
from engagement_model import cycle_measurements, read_channel, rising_crossings

output = Path(__file__).resolve().parent
K_MHz_per_V = 0.93


def count_fringe_pairs(t_us, waveform_v, start_us, end_us):
    # Each qualified half-fringe counts 1/2. Back-and-forth motion can also cross.
    n_crossings = 0
    for sign in [-1, 1]:
        events = rising_crossings(t_us, sign * median_filter(waveform_v, 3), 0.04)
        n_crossings += np.count_nonzero((events >= start_us) & (events < end_us))
    return n_crossings / 2


def simulate(run):
    t_us, y_v = read_channel(run, 3)
    _, mon_v = read_channel(run, 4)
    a_us, b_us, f_khz, u_v = cycle_measurements(run)
    early = (a_us >= -49) & (b_us <= -9)
    free_mhz = np.median((f_khz/1000 + K_MHz_per_V*u_v)[early])
    constant_mhz = np.median(f_khz[early])/1000
    freq_mhz = free_mhz - K_MHz_per_V*mon_v
    phase_turns = cumulative_trapezoid(freq_mhz, t_us, initial=0)
    early_phase = (t_us >= -49) & (t_us <= -20)
    angle = 2*np.pi*phase_turns
    basis = np.column_stack((np.ones(len(angle)), np.cos(angle), np.sin(angle)))
    offset, cosine, sine = np.linalg.lstsq(basis[early_phase], y_v[early_phase], rcond=None)[0]
    # Only use phase origin from this fit. Fix swing from early mixer span.
    center_v, amplitude_v = np.mean(np.quantile(y_v[early_phase], [.05,.95])), np.ptp(np.quantile(y_v[early_phase],[.05,.95]))/2
    predicted_v = center_v + amplitude_v * np.cos(angle - np.arctan2(sine, cosine))
    lo_us, hi_us = 15., 40.
    turns = np.diff(np.interp([lo_us,hi_us],t_us,phase_turns))[0]
    late = (t_us >= lo_us) & (t_us < hi_us)
    observed_pairs, predicted_pairs = [count_fringe_pairs(t_us, v, lo_us, hi_us)
                                       for v in (y_v, predicted_v)]
    row = [f'ALL{run:04d}',free_mhz, np.mean(mon_v[late]), turns, observed_pairs,
           predicted_pairs, constant_mhz*(hi_us-lo_us)]
    return row, t_us, mon_v, y_v, freq_mhz, predicted_v


if __name__ == '__main__':
    runs = [simulate(n) for n in range(12)]
    with (output / 'fixed_window_turns.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['capture','baseline_detuning_MHz','late_mean_MON_V','predicted_signed_turns',
                         'observed_fringe_pairs','predicted_fringe_pairs','constant_frequency_turns'])
        writer.writerows(run[0] for run in runs)

    fig, axes = plt.subplots(3, 1, figsize=(10, 8.8), layout='constrained',
                             height_ratios=[.93,1.15,1.1])
    row,t,mon,mixer,freq,mix_pred = runs[3]
    ax = axes[0]
    ax.plot(t, mon, color='#205e82', label='FALC MON (V)', lw=1)
    ax.plot(t, freq, color='#a54b21', label='Predicted signed detuning (MHz)', lw=1)
    ax.set(xlim=(-35,42), ylabel='V or MHz', title='ALL0003  ·  effect of the measured voltage on detuning')
    ax.legend(fontsize=9, ncol=2)
    ax = axes[1]
    ax.plot(t, mixer, color='#184f71', label='Measured mixer IF', lw=1.1)
    ax.plot(t, mix_pred-0.28, color='#ae542e', label='Predicted IF (shifted down 0.28 V)', lw=1.05)
    ax.set(xlim=(-35,42), xlabel='Time from scope trigger (µs)', ylabel='Mixer IF (V)',
           title='Fringes from integrated detuning  ·  phase initialized only in the early window')
    ax.legend(fontsize=9,loc='lower left',ncol=2)
    for ax in axes[:2]:
        ax.axvspan(15,40,color='#94988d',alpha=.13,lw=0)
    ax=axes[2]
    values=np.array([r[0][3:] for r in runs])
    x=np.arange(12)
    for col,marker,color,label in [(1,'o','#205e82','Measured crossing pairs'),(2,'x','#a54b21','Simulated crossing pairs'),(3,'_','#888888','Constant detuning')]:
        ax.plot(x,values[:,col],marker,color=color,ms=7,label=label)
    ax.set(xticks=x,xlabel='Capture number',ylabel='Fringes in 25 µs',ylim=(0,18),
           title='Fixed check window, +15 to +40 µs  ·  measured and simulated on identical footing')
    ax.legend(fontsize=9,ncol=3,loc='upper left')
    for ax in axes:
        ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='y',alpha=.2)
    fig.savefig(output/'driven_phase.png',dpi=165)
    print('Median absolute count errors, constant / driven:',
          np.median(abs(values[:,3]-values[:,1])), np.median(abs(values[:,2]-values[:,1])))
