"""Contrast different-day spectra. The traces cannot be divided to measure sensitivity."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
here=Path(__file__).resolve().parent
psd=pd.read_csv(here.parent/'eom_inverse_20261211/noise_optimized/measured_phase_psd.csv')
freq=psd.frequency_hz.to_numpy()
df=np.median(np.diff(freq))
edges=np.arange(30,582,2)*1000
n=np.histogram(freq,edges)[0]
fig,(ax,bx)=plt.subplots(1,2,figsize=(11.2,4.5),layout='constrained',gridspec_kw={'width_ratios':[1.55,1]})
bands=[(30,50),(50,100),(100,200),(205,225),(300,380),(380,580)]
rows=[]
for j,(prefix,col,name) in enumerate([('slow','#4c7295','Dec 6, slow lock only'),('installed','#ad532a','Dec 9, RP + FLI 9 + offload')]):
    cols=[k for k in psd if k.startswith(prefix)]
    spectra=[]
    for field in cols:
        S=psd[field].to_numpy()
        spectra.append(np.histogram(freq,edges,weights=S)[0]/n)
        for lo,hi in bands:
            sl=(freq>=lo*1e3)&(freq<hi*1e3)
            rows.append([field,lo,hi,np.sqrt(np.sum(S[sl])*df),freq[sl][np.argmax(S[sl])]/1000])
    smoothed=np.mean(spectra,axis=0)
    ax.semilogy((edges[1:]+edges[:-1])/2e3,smoothed,color=col,lw=1.6,label=name)
    rms=[]
    for lo,hi in bands:
        use=(freq>=lo*1e3)&(freq<hi*1e3)
        rms.append(np.sqrt(psd.loc[use,cols].sum().mean()*df))
    bx.barh(np.arange(len(bands))+.18*(2*j-1),rms,height=.34,color=col,label=name)
ax.set(xlabel='Frequency (kHz)',ylabel='One-sided phase PSD (rad²/Hz)',xlim=(30,580),title='Two records per configuration, 2 kHz bins')
ax.axvspan(205,225,color='.7',alpha=.2,lw=0)
ax.axvspan(300,380,color='#f9ca99',alpha=.27,lw=0)
ax.legend(frameon=False,loc='upper right')
bx.set_yticks(np.arange(len(bands)),labels=[f'{lo}–{hi}' for lo,hi in bands])
bx.invert_yaxis()
bx.set(xlabel='Phase RMS (rad)',ylabel='Frequency band (kHz)',title='Measured beat noise by band')
for a in (ax,bx):
    a.grid(axis='x',alpha=.2)
    a.spines[['top','right']].set_visible(False)
fig.suptitle('Archived I/Q measurements · different days and feedback conditions',fontsize=13)
fig.savefig(here/'historical_noise.png',dpi=130)
pd.DataFrame(rows,columns=['run','low_kHz','high_kHz','rms_rad','peak_kHz']).to_csv(here/'historical_noise.csv',index=False)
