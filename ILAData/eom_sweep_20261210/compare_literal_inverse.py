"""Hold out interleaved 500 Hz intervals and evaluate local complex inversion."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import least_squares
from fit_resonances import fit

out=Path(__file__).resolve().parent
sys.path.insert(0,str(out.parents[1]/'red_pitaya_eom_iir'))
import design
data=pd.read_csv(out/'optical_response.csv')
f=data.frequency_hz.round().to_numpy()/1000
h=(data.fm_real_MHz_per_V+1j*data.fm_imag_MHz_per_V).to_numpy()
# Use the same smooth target and seven-mode candidate as the previous comparison.
background = np.rint(f*1000).astype(int)%5000 == 0
for lo,hi in [(65,95),(155,255),(285,315),(525,565)]:
    background &= ~((f>=lo)&(f<=hi))
def line(x,y,scale):
    a,b=least_squares(lambda p:(p[0]+p[1]*x[background]-y[background])/scale,
                      [np.median(y[background]),0],loss='soft_l1').x
    return a+b*x

target=10**(line(np.log10(f/200),20*np.log10(abs(h)),1)/20)*np.exp(1j*np.deg2rad(line(f-200,np.angle(h,deg=True),6)))
design.SECTIONS=[(207828,1510,208526,2400),(209749,1629,210756,3600),
                 (297875,1174,296370,3000),(173218,1730,167627,7150),
                 (213003,2923,213003,6500),(81040,5360,79320,4530),(89820,2500,90530,4520)]
use=(f>=200)&(f<=218)
f,h,target=f[use],h[use],target[use]
proposed=h*design.response(1000*f)*np.exp(-2j*np.pi*1000*f*8e-9)/target
fold=np.floor((f-200)/.5+1e-6).astype(int)%4
literal=np.empty_like(h)
for k in np.unique(fold):
    train=fold!=k
    *_,predict=fit(f[train],h[train],[207.8,209.75,213],1)
    literal[~train]=h[~train]/predict(f[~train])
fig,axs=plt.subplots(2,1,sharex=True,figsize=(8.8,5.1),layout='constrained')
for ax,fn,unit in zip(axs,[lambda x:20*np.log10(abs(x)),lambda x:np.angle(x,deg=True)],['Gain residual (dB)','Phase residual (degrees)']):
    ax.axhline(0,color='.5',ls='--',lw=.8)
    for a,color,label in [(proposed,'#b85c22','Proposed seven-mode filter'),(literal,'#007887','Literal fitted inverse, held-out points')]:
        ax.plot(f,fn(a),'.-',ms=2.5,lw=1,color=color,label=label)
    ax.set_ylabel(unit); ax.grid(alpha=.18)
axs[0].legend(frameon=False)
axs[1].set_xlabel('Modulation frequency (kHz)')
fig.suptitle('Departure from the same smooth target')
fig.savefig(out/'literal_inverse_check.png',dpi=155)
