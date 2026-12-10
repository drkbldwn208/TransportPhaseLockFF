"""Compare the measured beat with Müller's stated 1 MHz phase-noise result.

The plotted field is the analytic RF beat. Both sidebands are independently
measured. Normalize by the exact-reference coherent carrier |mean(I+jQ)|².
Derive S_phi from phase increments before averaging. The field sideband and
S_phi/2 agree for a coherent carrier undergoing small phase fluctuations.
"""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import welch, windows

output = Path(__file__).resolve().parent
src = next((Path.home()/'Downloads').glob('ScopeCaptureMatched*202558*.npz'))
with np.load(src) as record:
    z = record['i_adc_counts'] + 1j*record['q_adc_counts']
    fs = float(record['sample_rate_hz'])
pc = abs(np.mean(z,dtype=np.complex128))**2
total = np.mean(abs(z)**2,dtype=np.float64)
theory_dbc_hz = -138.
db = lambda x: 10*np.log10(np.maximum(x, 1e-30))
# 922 samples give a 99.957 kHz equivalent-noise bandwidth; zero padding
# interpolates filter center without affecting physical bandwidth.
n = round(1.5*fs/100e3)
enbw = 1.5*fs/n
nfft = 8*n
# Keep FFT workspace bounded by reducing blocks in batches.
w = windows.hann(n, sym=False)
select_windows = np.lib.stride_tricks.sliding_window_view(z,n)[::n//2]
power = np.zeros(nfft)
for start in range(0,len(select_windows),256):
    blocks = select_windows[start:start+256]*w
    power += (abs(np.fft.fft(blocks, n=nfft, axis=1))**2).sum(axis=0)
# Equal to Welch spectral-density times ENBW / coherent power.
rbw_dbc = db(power/(len(select_windows)*w.sum()**2*pc))
fb = np.fft.fftfreq(nfft,1/fs)
order = np.argsort(fb)
ideal_dbc = db(abs(np.fft.fft(w,nfft)/w.sum())**2)
# Fine resolution for density. No segment detrending on the RF field.
f,z_psd = welch(z,fs=fs,nperseg=65536,return_onesided=False,detrend=False)
dphi = np.angle(z[1:]*z[:-1].conj())
assert max(abs(dphi)) < np.pi/2
fp,pdphi = welch(dphi,fs=fs,nperseg=65536)
fp = fp[1:]
phase_L = pdphi[1:]/(8*np.sin(np.pi*fp/fs)**2)
band = (fp>975e3)&(fp<1.025e6)
pos_dbc_hz = db(z_psd[abs(f-1e6)<25e3].mean()/pc)
neg_dbc_hz = db(z_psd[abs(f+1e6)<25e3].mean()/pc)
phase_dbc_hz = db(phase_L[band].mean())
fig,(ax,ay)=plt.subplots(1,2,figsize=(12.0,4.8),layout='constrained')
x=fb[order]/1e6
take=abs(x)<=4.
ax.plot(x[take],rbw_dbc[order][take],c='#126282',label='Measured beat',lw=2.3,zorder=3)
main_lobe = abs(x) < 2*fs/n/1e6
ax.plot(x[main_lobe],ideal_dbc[order][main_lobe],c='#737b85',ls='--',lw=1.3,alpha=.85,label='Pure carrier, same filter (main lobe)')
paper100k=theory_dbc_hz+10*np.log10(enbw)
ax.scatter([1],[paper100k],marker='D',s=52,c='#b74c19',zorder=4,label='Müller et al., bandwidth-adjusted 1 MHz result')
ax.annotate('−88 dBc',xy=(1,paper100k),xytext=(1.38,-84),color='#964215',fontsize=10,arrowprops=dict(arrowstyle='-',color='#964215'))
ax.axhline(0,c='#5f6264',lw=.7)
ax.set(title='RF beat in a 100 kHz measurement bandwidth',xlabel='RF offset from reference (MHz)',ylabel='Power in filter / coherent carrier (dBc)',xlim=(-4,4),ylim=(-97,10))
# Bin-average linear densities for display without adding frequency-dependent
# normalization. Positive frequency = upper sideband.
edges=np.geomspace(10e3,10e6,241);centers=[];display_field=[];display_phase=[]
for a,b in zip(edges[:-1],edges[1:]):
    iz=(f>=a)&(f<b)
    ip=(fp>=a)&(fp<b)
    if iz.any() and ip.any():
        centers.append(np.sqrt(a*b)); display_field.append(db(z_psd[iz].mean()/pc)); display_phase.append(db(phase_L[ip].mean()))
ay.semilogx(centers,display_field,c='#126282',lw=2,label='Measured upper RF sideband / carrier')
ay.semilogx(centers,display_phase,c='#69743a',lw=1.6,label='Measured phase coordinate  Sφ / 2')
ay.scatter([1e6],[theory_dbc_hz],marker='D',s=52,c='#b74c19',zorder=4,label='Müller et al., reported at 1 MHz')
ay.annotate('−138 dBc/Hz',xy=(1e6,theory_dbc_hz),xytext=(1.35e6,-133),color='#964215',fontsize=10,arrowprops=dict(arrowstyle='-',color='#964215'))
ay.set(title='Field sideband and phase noise density',xlabel='Positive offset frequency (Hz)',ylabel='Relative density (dB/Hz)',xlim=(1e4,1e7),ylim=(-146,-38))
for axis in (ax,ay):
    axis.grid(alpha=.19)
    axis.legend(frameon=False,loc='lower left',fontsize=8.1)
fig.savefig(output/'beat_vs_muller.png',dpi=180)
# Direct comparison of the displayed analyzer traces. The published solid DBM
# curve was digitized from the vector Fig. 4 inset, 90–110 MHz and 0…−100 dBm.
paper=np.loadtxt(output/'muller_Fig4_inset_points.csv',delimiter=',',skiprows=1)
fig2,ax2=plt.subplots(figsize=(9.8,4.6),layout='constrained')
show=abs(x)<=9
ax2.plot(x[show],rbw_dbc[order][show]-rbw_dbc[0],lw=2,color='#166880',label='Your EOM-on I/Q · 100 kHz equivalent noise bandwidth')
ax2.plot(paper[:,0],paper[:,1],'.-',lw=1.7,ms=4,color='#b45226',label='Müller et al. · analog mixer, Fig. 4 inset · 100 kHz RBW')
ax2.set(xlabel='Frequency relative to beat carrier (MHz)',ylabel='Power relative to displayed carrier peak (dB)',
        title='What the two beat notes look like on a spectrum analyzer',xlim=(-9.1,9.1),ylim=(-98,4))
ax2.legend(loc='lower center',fontsize=9)
ax2.grid(alpha=.2)
ax2.spines[['top','right']].set_visible(False)
fig2.savefig(output/'analyzer_actual_comparison.png',dpi=180)
summary=dict(record=src.name,source='https://arxiv.org/pdf/physics/0507187',coherent_fraction=pc/total,
    hann_ENBW_Hz=enbw,central_filter_dBc=rbw_dbc[0],offset_1MHz_filter_dBc=rbw_dbc[np.argmin(abs(fb-1e6))],
    left_1MHz_sideband_dBc_Hz=neg_dbc_hz,right_1MHz_sideband_dBc_Hz=pos_dbc_hz,
    phase_coordinate_L_dB_Hz=phase_dbc_hz,paper_1MHz_sideband_dBc_Hz=theory_dbc_hz,
    paper_1MHz_100kHz_filter_dBc_if_flat=paper100k,field_density_gap_dB=pos_dbc_hz-theory_dbc_hz,
    paper_band_1Hz_to_10kHz_variance_first_loop_rad2=1e-6,paper_band_1Hz_to_10kHz_variance_secondary_rad2=2.5e-8)
with (output/'comparison_values.json').open('w') as file:
    json.dump(summary,file,indent=2)
print(summary)
