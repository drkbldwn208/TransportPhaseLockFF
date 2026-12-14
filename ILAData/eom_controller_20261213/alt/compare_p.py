"""Overlay the virtual flat P stage with the previous FLI 9 design; save figure and delay check."""
import shape_p as p
import validate
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import sys
sys.path.insert(0, str(p.old/'alternate'))
from verify_extra_sections import build_sections, EXTRA
from coefficients import design

dest=p.HERE/'P_3_1'
fg,hg=validate.measured_plants()['Dec 11 fitted grid']
flat=p.convert()
f,h=flat['Dec 11 fitted grid']
coeff=p.modal.map_filter(np.loadtxt(dest/'residues.csv'),3.)
G=pd.read_csv(dest/'validation_gain.csv').operating_gain_V_V.iloc[0]
eight=build_sections(design()[0],EXTRA)[:3]
L0=hg*1.059022*p.modal.response(f,*eight)
L1=h*G*p.modal.response(f,*coeff)
fig,ax=plt.subplots(2,1,figsize=(10,6.3),layout='constrained',sharex=True)
for c,label,L in [('#797878','Earlier eight-mode, FLI 9',L0),('#056a95','22 modes + modeled flat P',L1)]:
    for a,metric in zip(ax,[L,1+L]):
        a.plot(f/1e3,20*np.log10(abs(metric)),lw=1.5,color=c,label=label)
for a in ax:
    a.grid(alpha=.22);a.axvspan(205,225,lw=0,color='0.87');a.axhline(0,c='.25',ls='--',lw=.8)
    a.set_xscale('log')
    ticks=[30,40,50,65,80,100,125,150,175,210,250,300,400,500,580]
    a.set_xticks(ticks,labels=[str(t) for t in ticks])
    a.set_xlim(30,580)
ax[0].set_ylabel('Composite return |L| (dB)')
ax[0].legend(fontsize=9);ax[0].set_ylim(-38,12)
ax[1].set_ylabel('Disturbance rejection (dB)\nPositive means quieter')
ax[1].set_xlabel('Frequency (kHz)')
fig.suptitle('Intermediate EOM | 25 ns flat P stage assumed, normal RP delay included')
fig.savefig(dest/'flat_P_vs_FLI9.png',dpi=165)
pd.DataFrame(dict(frequency_hz=f,L_real=L1.real,L_imag=L1.imag,relative_RP_gain=abs(p.modal.response(f,*coeff)),rejection_dB=20*np.log10(abs(1+L1)))).to_csv(dest/'model_response.csv',index=False,float_format='%.8g')
ref=pd.read_csv(validate.OPT/'measured_phase_psd.csv')
use=ref.frequency_hz.between(30000,299999)
fn=ref.frequency_hz.to_numpy()[use]; psd=ref.slow_holdout.to_numpy()[use]*np.median(np.diff(ref.frequency_hz))
for t in [5.,25.,45.,75.,100.,150.]:
    lim=min((validate.gain_cap(q,hq*p.modal.response(q,*coeff)*np.exp(-2j*np.pi*q*(t-25)*1e-9),2e-8)[0],tag) for tag,(q,hq) in flat.items())
    v=np.interp(fn,f,L1)*np.exp(-2j*np.pi*fn*(t-25)*1e-9)
    print(t,'ns','robust limit with additional ±20ns',lim,'rms at original gain',np.sqrt(np.sum(psd/abs(1+v)**2)))
raw=pd.read_csv(next((validate.FIT/'raw').glob('optical*.csv')))
high=raw[raw.valid & raw.frequency_hz.between(8e5,1e6)]
fh=high.frequency_hz.to_numpy()
hh=high.fm_real_hz_per_v.to_numpy()+1j*high.fm_imag_hz_per_v.to_numpy()
print('HIGH raw points count, max |L| incl +2 dB 800–990 kHz',len(high),np.max(abs(.18*1.036*G*1.26*hh/fh*p.modal.response(fh,*coeff))))
hi=np.geomspace(1,15.625e6,20000)
wet=p.modal.response(hi,*coeff)
print('peak of EQ response',np.max(abs(wet)),hi[np.argmax(abs(wet))])
