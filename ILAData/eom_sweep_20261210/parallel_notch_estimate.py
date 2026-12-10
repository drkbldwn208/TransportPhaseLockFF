"""Predict the effect of two extra bounded notches. No hardware coefficients are written."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.signal import sosfreqz

from fit_resonances import fit
folder = Path(__file__).resolve().parent
sys.path.insert(0,str(folder.parents[1]/'red_pitaya_eom_iir'))
import design

# Hz, full damping widths; use the installed doublet and 298 kHz corrections.
installed = list(design.SECTIONS)
candidate = installed + [(173220,1720,173220,6500), (213003,2923,213003,6200)]
survey = pd.read_csv(folder/'optical_response.csv')
g = (survey.fm_real_MHz_per_V + 1j*survey.fm_imag_MHz_per_V).to_numpy()
f = survey.frequency_hz.to_numpy()
fig,axes = plt.subplots(2,2,figsize=(10,6.3),layout='constrained',sharex='col')
for j,(lo,hi,seeds,order) in enumerate([(150,190,[173],0),(200,218,[207.8,209.7,213],1)]):
    use = (np.rint(f)>=lo*1000)&(np.rint(f)<=hi*1000)
    dense = np.linspace(lo,hi,1000)
    *_,predict=fit(f[use]/1000,g[use],seeds,order=order)
    a,b=axes[:,j]
    a.plot(f[use]/1000,abs(g[use]),'.',color='#626971',ms=5,label='Measured actuator')
    for sections,color,label in [(installed,'#167096','Installed 3 modes'),(candidate,'#ba5c21','Candidate 5 modes')]:
        design.SECTIONS=sections
        q=design.response(dense*1000)
        a.plot(dense,abs(predict(dense)*q),color=color,label=label)
        b.plot(dense,np.angle(q,deg=True),color=color)
    a.set_title('Sparse survey fit' if j==0 else 'Dense three-pole fit')
    b.axhline(0,lw=.6,color='grey')
    b.set_xlabel('Drive frequency (kHz)')
    for ax in (a,b): ax.grid(alpha=.22)
axes[0,0].set_ylabel('FM gain (MHz/V)')
axes[1,0].set_ylabel('Equalizer phase (degrees)')
axes[0,0].legend(fontsize=8)
fig.suptitle('Predicted cancellation at 173 and 213 kHz',fontsize=15)
fig.savefig(folder/'parallel_notch_estimate.png',dpi=165)

sections,coeff,direct = design.design()
p,r= (coeff[:,0]+1j*coeff[:,1])/2**17,(coeff[:,2]+1j*coeff[:,3])/2**17
assert (abs(p)<1).all()
bound=(abs(r)*8192+0.5*np.sqrt(2)/512)/(1-abs(p))
assert (bound<32768).all()
# Compare quantized parallel response to unquantized cascade in the measurement band.
hz=np.linspace(50000,580000,50000)
_,ideal=sosfreqz(sections,worN=hz,fs=design.FS)
ratio=design.response(hz)/ideal
print('Max state bound (ADC-code units)',max(bound))
print('Worst magnitude error (dB), phase error (deg)',max(abs(20*np.log10(abs(ratio)))),max(abs(np.angle(ratio,deg=True))))
