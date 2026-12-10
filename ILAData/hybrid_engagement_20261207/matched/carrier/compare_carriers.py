"""Compare the coherent carrier to total beat power in equal-time complex IQ records."""
from pathlib import Path
import csv
import json
import numpy as np
from scipy.fft import fft, fftfreq
import matplotlib.pyplot as plt

out = Path(__file__).resolve().parent
source = Path.home()/'Downloads'
paths = sorted(source.glob('FreqLockOnly_ch0_D5_20261206_*.npz'))
paths += list(source.glob('ScopeCaptureMatchedSettings_ch0_D2_20261207_202558*.npz'))
N = 2**20-1
common_rate = 7.68e6
freq = fftfreq(N, 1/common_rate)
near = (abs(freq) <= 2100)
order = np.argsort(freq[near])
floor_bins = (abs(freq) >= 40) & (abs(freq) < 300)
fig,(left,right) = plt.subplots(1,2,figsize=(10.7,4.4),layout='constrained',width_ratios=[1.8,1])
colors=['#888888','#aa622d','#166a99']
rows = []
for j,path in enumerate(paths):
    with np.load(path) as data:
        rate=float(data['sample_rate_hz'])
        z=data['i_adc_counts'].astype('complex64')
        z.imag=data['q_adc_counts']
        meta=json.loads(str(data['metadata_json']))
        assert abs(meta['reference_alias_hz']+800e6)<1
    # Reproduce the D5 boxcar aperture from 8 adjacent D2 outputs.
    group=round(rate/common_rate)
    z=z[:len(z)//group*group].reshape(-1,group).mean(axis=1)
    zero_all=abs(z.mean(dtype=np.complex128))**2/np.mean(abs(z)**2,dtype=np.float64)
    label=path.stem.split('_')[-2]
    tag='EOM on' if group==8 else f'Slow lock {label}'
    # Binning to 120 kS/s retains near-zero frequencies to <0.001 dB over 40–300 Hz.
    averaged=z[:len(z)//64*64].reshape(-1,64).mean(axis=1)
    whole_psd=abs(fft(averaged))**2
    full_f=fftfreq(len(averaged),64/common_rate)
    local=(abs(full_f)>=40)&(abs(full_f)<300)
    contrast_db=10*np.log10(whole_psd[0]/np.median(whole_psd[local]))
    spectra=[]
    power0=[]
    for k in range(len(z)//N):
        b=z[k*N:(k+1)*N];f=fft(b);power=abs(f)**2/(N*N*np.mean(abs(b)**2,dtype=np.float64))
        best=np.argmax(power)
        rows.append([tag,k,N/common_rate, power[0],np.median(power[floor_bins]),power[best],freq[best],zero_all,contrast_db])
        spectra.append(power[near][order]);power0.append(power[0])
    y=np.median(spectra,axis=0)
    left.plot(freq[near][order]/1000,10*np.log10(y),label=tag,color=colors[j],lw=1.1)
    right.plot(np.full(len(power0),j),10*np.log10(power0),'o',alpha=.65,color=colors[j])
    print(tag,'zero min/median/max%:',100*np.quantile(power0,[0,.5,1]),'whole%',100*zero_all,
          'max anywhere %',max(r[5] for r in rows if r[0]==tag)*100,
          'per-window zero relative to floor dB',np.round([10*np.log10(r[3]/r[4]) for r in rows if r[0]==tag],1))
left.set(xlabel='Frequency from FPGA reference (kHz)',ylabel='Beat power per 7.32 Hz bin (dBc)',title='Complex beat spectrum near the reference')
left.legend(fontsize=8)
right.set(xticks=[0,1,2],xticklabels=['Slow lock\n234521','Slow lock\n234633','EOM on'],xlim=(-.5,2.5),
          ylabel='Reference-bin power (dBc)',title='Equal 136.53 ms records')
for ax in [left,right]:
    ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='y',alpha=.2)
fig.savefig(out/'equal_duration_carrier.png',dpi=165)
with (out/'carrier_fractions.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow(['measurement','window','duration_s','reference_power_fraction','median_nearby_bin_fraction','strongest_bin_fraction','strongest_bin_Hz','full_record_reference_fraction','full_record_reference_above_40_300Hz_median_dB'])
    w.writerows(rows)
