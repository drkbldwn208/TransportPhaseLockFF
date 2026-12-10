"""Test whether Tek CH1 consistently leads renewed fringe activity on CH3.

An 8 kHz low-pass scale is suggested by the approximate slow-loop bandwidth.
Identical, zero-phase smoothing on both traces avoids an artificial group delay.
CH1 is the Matisse's external error, not its internal piezo voltage. CH3 is a
single real projection of phase: reversing phase can also regenerate fringes.
"""
from pathlib import Path
import csv
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter

output_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(output_dir.parent.parent/'fringes'))
from analyze_fringes import read_channel, rising_crossings


def measurement(record, sigma_us, threshold_V):
    t_us, mixer_V = read_channel(record, 3)
    t1_us, fpga_V = read_channel(record, 1)
    np.testing.assert_allclose(t_us, t1_us)
    dt_us = np.mean(np.diff(t_us))
    # Each accepted crossing must span both thresholds. Two crossings = one fringe pair.
    clean_mixer_V = median_filter(mixer_V,3)
    events_us = np.concatenate([rising_crossings(t_us, sign*clean_mixer_V,threshold_V)
                                for sign in (-1,1)])
    edges_us = np.r_[t_us-dt_us/2, t_us[-1]+dt_us/2]
    crossings, _ = np.histogram(events_us, bins=edges_us)
    fringe_rate_kHz = gaussian_filter1d(crossings.astype(float),sigma_us/dt_us)*500/dt_us
    smoothed_mV = gaussian_filter1d(fpga_V,sigma_us/dt_us)*1000
    # Discard edges where the smoothing kernel could reflect truncated data.
    time_us = np.arange(t_us[0]+3*sigma_us, t_us[-1]-3*sigma_us, .5)
    return time_us,np.interp(time_us,t_us,smoothed_mV),np.interp(time_us,t_us,fringe_rate_kHz)


def correlate(time_us, voltage_mV, fringe_kHz, lead_us):
    # Keep the same target time interval at *every* lag. Positive lag tests CH1 leading.
    keep=(time_us>=time_us[0]+max(abs(lead_us))) & (time_us<=time_us[-1]-max(abs(lead_us)))
    return np.array([np.corrcoef(np.interp(time_us[keep]-lag,time_us,voltage_mV),
                                 fringe_kHz[keep])[0,1] for lag in lead_us])


lead_us = np.arange(-25., 26.)
# A symmetric Gaussian e^[-(2πσf)^2/2] has this σ for a -3 dB voltage response.
slow_sigma_us = np.sqrt(np.log(2))/(2*np.pi*8000)*1e6
fig, (top,bottom) = plt.subplots(2,1,figsize=(8,6.5), layout='constrained')
palette = plt.cm.tab10(np.linspace(0,.8,6))
rows=[]
for record,color in zip(range(19,25),palette):
    for width_us in [4.,slow_sigma_us]:
        for threshold_V in [.04,.06,.08]:
            time_us,voltage_mV,fringe_kHz=measurement(record,width_us,threshold_V)
            # Sensor zero unverified. Rectify only after smoothing the 20 mV scope steps.
            for signal, v0_mV in [('signed',0.),('absolute',-10.),('absolute',0.),('absolute',10.),('absolute',20.)]:
                x = voltage_mV if signal=='signed' else abs(voltage_mV-v0_mV)
                corr=correlate(time_us,x,fringe_kHz,lead_us)
                for lag,r in zip(lead_us,corr):
                    rows.append((record,width_us,threshold_V,signal,v0_mV,lag,r))
                if threshold_V==.06 and signal=='absolute' and v0_mV==0.:
                    (top if width_us==slow_sigma_us else bottom).plot(lead_us,corr,color=color,
                        label=f'ALL{record:04d}')
for ax,title in [(top,'Slow variations · matched 8 kHz smoothing'),(bottom,'Faster variations · 4 µs smoothing width (33 kHz)')]:
    ax.set(title=title,xlabel='CH1 lead relative to CH3 fringe activity (µs)',ylabel='Correlation, |CH1| vs fringe rate',
           ylim=(-1.04,1.04),xlim=(-25,25))
    ax.axvline(0,color='.5',lw=.8,ls=':');ax.axhline(0,color='.5',lw=.8);ax.grid(alpha=.16)
    ax.spines[['top','right']].set_visible(False)
top.legend(ncol=3,fontsize=8,loc='upper left')
fig.savefig(output_dir/'lag_check.png',dpi=155)
with (output_dir/'lag_sensitivity.csv').open('w') as stream:
    w=csv.writer(stream)
    w.writerow(['ALL_record_number','gaussian_sigma_us','mixer_hysteresis_half_width_V',
                'CH1_sign_handling','assumed_CH1_zero_mV','CH1_lead_us','pearson_r'])
    w.writerows(rows)
