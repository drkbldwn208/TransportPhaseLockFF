"""Compare sine-detector fast-loop settings against two measured slow-lock-only records."""
from pathlib import Path
import sys
import csv
import numpy as np
import matplotlib.pyplot as plt
from scipy.ndimage import maximum_filter1d, minimum_filter1d
from scipy.signal import welch
from numba import njit

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'model'))
from noise_driven_loop import fs, measured_phase

@njit
def replay(detuning_turns, gain, pole_hz, zero_hz, delay_us, vmax, oversample=4):
    # turns per sample from the slow-lock-only trace, held at constant frequency within each sample.
    dt_s = 1.0 / (oversample * fs)
    delay_steps = round(delay_us * 1e-6 / dt_s)
    delayed_turns = np.zeros(delay_steps + 1)
    result = np.empty(len(detuning_turns))
    rail_samples = 0
    index = 0
    turns = 0.
    average = 0.
    ratio = zero_hz / pole_hz
    alpha = -np.expm1(-2*np.pi*pole_hz*dt_s)
    for i, increment in enumerate(detuning_turns):
        for j in range(oversample):
            past = delayed_turns[(index-delay_steps) % len(delayed_turns)]
            mixer_v = 0.19 * np.sin(2*np.pi*past)
            cmd_v = gain * (mixer_v + (ratio-1.)*average)
            if abs(cmd_v) >= vmax and i >= 10000:
                rail_samples += 1
            # Simple output clip with no anti-windup. Fixed cap is a scenario assumption.
            cmd_v = max(-vmax,min(vmax,cmd_v))
            average += alpha * (mixer_v-average)
            turns += increment/oversample - dt_s*.93e6*cmd_v
            index = (index+1) % len(delayed_turns)
            delayed_turns[index] = turns
        result[i] = turns
    return result[10000:], rail_samples/((len(detuning_turns)-10000)*oversample)

def statistics(turns):
    duration_s = len(turns)/fs
    centered = turns - np.angle(np.mean(np.exp(2j*np.pi*turns)))/(2*np.pi)
    r = np.rint(centered)
    visited = r[abs(centered-r)<.1]
    rate = np.abs(np.diff(visited)).sum()/duration_s
    result=[rate]
    # Center sliding windows every 10 us. Count starts anywhere with bounded total phase span.
    for interval_s in [100e-6,1e-3]:
        n = round(fs*interval_s)
        a = maximum_filter1d(turns,n) - minimum_filter1d(turns,n)
        a = a[n//2+1:-(n//2+1):round(fs*1e-5)]
        result += [np.mean(a<.25),np.mean(a<.5)]
    f, p = welch(np.diff(turns)*fs, fs=fs, nperseg=16384)
    roi = (f>=200e3)&(f<300e3)
    return [*result,np.sqrt(p[roi].sum()*(f[1]-f[0]))]

if __name__ == '__main__':
    sources = sorted((Path.home() / 'Downloads').glob('FreqLockOnly_ch0_D5_20261206_*.npz'))
    cases = [('P',1.8,1,1),('P lower',1.4,1,1),('slow shelf',1.4,24,1400),
             ('fast shelf',1.4,3000,37000),('fast shelf lower P',1.1,3000,37000)]
    rows=[]
    for path in sources:
        inc=np.diff(measured_phase(path))
        for delay_us in [.15,.6,.85]:
            for label,g,p,z in cases:
                ph, rail = replay(inc,g,p,z,delay_us,0.8)
                rows.append([path.stem.split('_')[-2],label,g,p,z,delay_us,.8,rail,*statistics(ph)])
    fields=['baseline','label','gain_V_V','pole_Hz','zero_Hz','delay_us','symmetric_output_limit_V',
            'fraction_clipped','slips_per_s','quarter_turn_100us_fraction','half_turn_100us_fraction',
            'quarter_turn_1ms_fraction','half_turn_1ms_fraction','FM_200_300kHz_rms_Hz']
    with (here/'fast_settings.csv').open('w') as fp:
        writer=csv.writer(fp);writer.writerow(fields);writer.writerows(rows)
    fig,axes=plt.subplots(2,2,figsize=(9.1,6.2),layout='constrained',sharex=True,sharey='row')
    palette=['#545864','#9e947d','#a75f32','#11698a','#8c4fa2']
    for col,base in enumerate([p.stem.split('_')[-2] for p in sources]):
        for color,(label,*_) in zip(palette,cases):
            rs=[r for r in rows if r[0]==base and r[1]==label]
            delays = [r[5] for r in rs]
            axes[0,col].plot(delays,[100*r[10] for r in rs],'o-',color=color,label=label)
            axes[1,col].plot(delays,[r[8]/1000 for r in rs],'o-',color=color,label=label)
        axes[0,col].set(title=f'Slow-lock forcing {base}',ylim=(-3,103))
        axes[1,col].set(xlabel='Assumed total loop delay (µs)')
        for ax in axes[:,col]:
            ax.grid(alpha=.2)
    axes[0,0].set_ylabel('100 µs windows with\nphase span < π (%)')
    axes[1,0].set_ylabel('Completed windings per ms')
    axes[1,1].legend(fontsize=7,loc='upper left')
    fig.savefig(here/'fast_settings.png',dpi=160)
