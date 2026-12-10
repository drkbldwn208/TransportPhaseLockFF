"""Find the sideband frequencies in the optical field and the physical FM record."""
import csv
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from scipy import signal

here = Path(__file__).resolve().parent
order = [('Off','no p','#4d555e'),('Intermediate','intermediate p','#007d78'),
         ('High','high p','#bd562c')]
# Fixed windows compare the same physical sideband frequencies for each setting.
centers_khz = [6.53, 63.33, 93.46, 100., 106.54, 186.92, 193.46, 200., 206.54]
rows=[]
coupling_rows=[]
persistence_rows=[]
fig,axes=plt.subplots(2,3,figsize=(12,6.1),layout='constrained',sharex='col')
for label,prefix,color in order:
    path,=(Path.home()/'Downloads').glob(prefix+' gain_ch0*.npz')
    with np.load(path) as d:
        z=d['i_adc_counts'].astype('F')
        z.imag=d['q_adc_counts']
        fs=float(d['sample_rate_hz'])
    z/=np.sqrt(np.mean(abs(z)**2,dtype=np.float64))
    # Decimating after differencing preserves complete phase turns.
    fm=fs/(2*np.pi)*np.angle(z[1:]*np.conj(z[:-1]))
    raw_fields=[z,z/np.abs(z),np.abs(z),fm]
    fs_ds=fs/32
    spectra=[]
    for values in raw_fields:
        values_ds=signal.resample_poly(values,1,32)
        f_hz,s=signal.welch(values_ds,fs=fs_ds,nperseg=65536,return_onesided=False)
        half=len(f_hz)//2
        s=s[1:half]+s[:half:-1]
        f=f_hz[1:half]
        spectra.append(s)
    hz_per_bin=f[1]-f[0]
    field,phasefield,am,frequency=spectra
    for center in centers_khz:
        in_band=np.flatnonzero(abs(f-center*1e3)<=250)
        k=in_band[np.argmax(field[in_band])]
        # Report single narrow-band area including background, no subtraction.
        noise_ref=(abs(f-center*1e3)>=750)&(abs(f-center*1e3)<=1500)
        rows.append(dict(setting=label,target_kHz=center,rf_peak_kHz=f[k]/1000,
                         rf_500Hz_frac=field[in_band].sum()*hz_per_bin,
                         unit_phase_field_500Hz_frac=phasefield[in_band].sum()*hz_per_bin,
                         am_only_500Hz_frac=am[in_band].sum()*hz_per_bin,
                         rf_peak_over_local_median_dB=10*np.log10(field[k]/np.median(field[noise_ref])),
                         fm_peak_kHz=f[in_band[np.argmax(frequency[in_band])]]/1000,
                         fm_rms_500Hz_Hz=np.sqrt(frequency[in_band].sum()*hz_per_bin),
                         fm_peak_over_local_median_dB=10*np.log10(frequency[in_band].max()/np.median(frequency[noise_ref]))))
    for column,(lo,hi) in enumerate([(5.5,7.5),(91.5,101.8),(183.8,201.4)]):
        use=(f>=lo*1e3)&(f<=hi*1e3)
        axes[0,column].plot(f[use]/1000,10*np.log10(field[use]),color=color,label=label,lw=1.1)
        axes[1,column].plot(f[use]/1000,10*np.log10(frequency[use]),color=color,lw=1.1)
    # Compare signed FM complex envelopes for phase and amplitude tracking.
    # Relative to an exact 100 kHz oscillator,
    # multiply envelopes of the two sidebands; a stable sum phase supports mixing.
    # +/-350 Hz baseband limits contamination from other lines.
    ds_fm=values_ds
    # With a 136 ms record, 32 independent 4.27 ms blocks give a persistence check.
    # For each block compare power density in the strongest nearby bin with the
    # median of 1–4 kHz-away bins; this is a descriptive screening threshold.
    n_time=8192
    blocks=ds_fm[:len(ds_fm)//n_time*n_time].reshape(-1,n_time)
    fb,fb_psd=signal.periodogram(blocks,fs=fs_ds,window='hann',axis=-1)
    for kHz in (6.53,93.46):
        m=np.abs(fb-kHz*1e3)<360
        sides=(abs(fb-kHz*1e3)>1000)&(abs(fb-kHz*1e3)<4000)
        contrast=10*np.log10(fb_psd[:,m].max(axis=1)/np.median(fb_psd[:,sides],axis=1))
        q=np.percentile(contrast,[10,50,90])
        persistence_rows.append(dict(setting=label, center_kHz=kHz, n_blocks=len(blocks),
                 block_duration_ms=1000*n_time/fs_ds, n_above_10dB=int(sum(contrast>=10)),
                 p10_peak_over_local_dB=q[0],p50_peak_over_local_dB=q[1],p90_peak_over_local_dB=q[2]))
    times=np.arange(len(ds_fm))/fs_ds
    centers=[6540,93460,100000,106540,186920]
    envelopes=[]
    for center_hz in centers:
        base=ds_fm*np.exp(-2j*np.pi*center_hz*times)
        envelope=signal.resample_poly(base,1,384)
        sos=signal.butter(4,350,fs=fs_ds/384,output='sos')
        envelopes.append(signal.sosfiltfilt(sos,envelope)[20:-20])
    a,b,_,d,e=envelopes
    for name,left,right in [('f1+f2=100k',a,b.conj()),('f4-f1=100k',d,a),
                            ('f5=2*f2',e,b*b)]:
        coupling=abs(np.vdot(left,right))**2/(np.vdot(left,left).real*np.vdot(right,right).real)
        coupling_rows.append(dict(setting=label,relation=name,squared_envelope_correlation=coupling))

axes[0,0].legend(frameon=False,fontsize=8)
axes[0,0].set_ylabel('Both sidebands (dB / Hz of total beat)')
axes[1,0].set_ylabel('Frequency noise (dB Hz² / Hz)')
for idx,title in enumerate(['6.54 kHz region','93.46 and 100 kHz','186.92 and 200 kHz']):
    axes[0,idx].set_title(title)
    axes[1,idx].set_xlabel('Fourier offset (kHz)')
for ax in axes.flat:
    ax.grid(alpha=.23)
fig.savefig(here/'narrow_lines.png',dpi=165)
for name,table in [('narrow_lines.csv',rows),('mixing_tests.csv',coupling_rows),
                    ('line_persistence.csv',persistence_rows)]:
    with (here/name).open('w',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=table[0].keys())
        writer.writeheader()
        writer.writerows(table)
