"""Measure electrical IF fluctuations, including narrow spurs that alias on the scope."""
from pathlib import Path
import csv
import numpy as np
from scipy import signal
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
usb = Path('/media/levlabcukomen/USB321FD')
fig, (overview, detail) = plt.subplots(1, 2, figsize=(10.8,4), layout='constrained',
                                      width_ratios=[1.6,1])
rows = []
for n in range(19,25):
    t_s,x_v = np.loadtxt(usb/f'ALL{n:04d}'/f'F{n:04d}CH3.CSV', delimiter=',',usecols=(3,4),unpack=True)
    fs = 1/np.median(np.diff(t_s))
    # Four orthogonal tapers reduce fluctuations in a short record. Half-bandwidth 2.5/T.
    centered = x_v-np.mean(x_v)
    tapers = signal.windows.dpss(len(t_s), 2.5, Kmax=4)
    freq = np.fft.rfftfreq(len(t_s),1/fs)
    df = freq[1]
    psd = 2*np.mean(abs(np.fft.rfft(tapers*centered))**2,axis=0)/fs
    psd[[0,-1]] *= .5
    line = overview.semilogx(freq[1:]/1000,10*np.log10(psd[1:]),lw=1,
                             label=f'{n:02} ({fs/1e6:g} MS/s)')[0]
    band = (freq>=200e3)&(freq<300e3)
    band_voltage_v = np.sqrt(psd[band].sum()*df)
    hf = (freq>=1e6)&(freq<min(fs/2,5e6))
    hf_voltage_v = np.sqrt(psd[hf].sum()*df)
    # Search +/-12 kHz for a local tone; the lower-rate trace sees a folded image.
    fc = 1.726e6 if fs>5e6 else fs-1.726e6
    trial_freq = np.arange(fc-12e3,fc+12001,100)
    win=np.hanning(len(t_s))
    amplitude_v = 2*abs(signal.zoom_fft(win*centered,[trial_freq[0],trial_freq[-1]],
                         m=len(trial_freq),fs=fs,endpoint=True))/win.sum()
    best = np.argmax(amplitude_v)
    # Show equivalent high-rate frequency for the slower record, indicating the alias explicitly.
    equiv = trial_freq if fs>5e6 else fs-trial_freq
    detail.plot(equiv/1e6,amplitude_v*1000,color=line.get_color(),
                ls='-' if fs>5e6 else '--',lw=1.2)
    rows.append([n,fs,df,2.5*df,trial_freq[best],amplitude_v[best],band_voltage_v,hf_voltage_v])
overview.axvspan(200,300,alpha=.13,color='#ba592a')
overview.set(xlabel='Frequency (kHz)',ylabel='CH3 PSD (dBV²/Hz)',xlim=(4,5000),title='Mixer IF during feedback')
overview.legend(ncol=2,fontsize=7,loc='lower left')
detail.set(xlabel='Equivalent frequency (MHz)',ylabel='Hann amplitude (mV peak)',
           title='Weak spur near 1.726 MHz')
detail.text(.03,.97,'Dashed: 2.5 MS/s record\nreflected about Nyquist',va='top',transform=detail.transAxes,fontsize=8)
for ax in (overview,detail):
    ax.grid(axis='y',alpha=.2)
    ax.spines[['top','right']].set_visible(False)
fig.savefig(out/'mixer_output_spectra.png',dpi=160)
with (out/'scope_spectrum_metrics.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['record','sample_rate_Hz','FFT_spacing_Hz','multitaper_halfbandwidth_Hz',
        'local_peak_Hz','local_hann_peak_V','200_to_300_kHz_rms_V','1_MHz_to_nyquist_rms_V'])
    w.writerows(rows)
print(np.array(rows)[:,[0,4,5,6,7]])
