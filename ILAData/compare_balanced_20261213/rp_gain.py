"""Compare the old and new RP digital voltage gains on a common scale."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np

out = Path(__file__).resolve().parent
sys.path.insert(0, str(out.parent / 'eom_controller_20261213/falc_trials'))
from trial_gain import rp
sys.path.insert(0, str(out.parents[1] / 'red_pitaya_eom_iir'))
from design import response

f_khz = np.unique(np.r_[np.geomspace(1, 1000, 1400), np.arange(165,310,.02),
                       10, 50, 90, 200, 213, 528, 674])
old = response(1e3*f_khz)
new = rp('Balanced', 1e3*f_khz)
relative_db = 20*np.log10(abs(new/old))
match_db = -np.interp(50, f_khz, relative_db)
fig,(a,b) = plt.subplots(2, 1, figsize=(10.3, 6.2), sharex=True)
fig.subplots_adjust(top=.836,bottom=.14,left=.104,right=.97,hspace=.22)
fig.text(.103,.925,'The gain change depends on frequency',weight='bold',fontsize=17,color='#132c40')
fig.text(.103,.877,'Digital filter coefficients only. The FALC, mixer slope and converter gain are held fixed.',fontsize=10)
a.semilogx(f_khz, 20*np.log10(abs(old)), color='#275674',label='Previous RP')
a.semilogx(f_khz, 20*np.log10(abs(new)), color='#c34815',label='Balanced')
a.set(ylabel='Gain vs bypass (dB)',ylim=(-54,7))
a.legend(loc='lower left',frameon=False,ncol=2)
b.axhline(0,color='#36566b',ls='--',lw=1)
b.semilogx(f_khz, relative_db + match_db, color='#08776e',lw=1.8)
b.set(ylabel='Change vs old RP (dB)',xlabel='Frequency (kHz)',ylim=(-39,11))
b.text(.02,.87,'If both gains were matched at 50 kHz',transform=b.transAxes,weight='bold')
for f, offset in [(10,(-12,-20)),(50,(-16,9)),(213,(-40,-24)),(674,(-7,-34))]:
    level = np.interp(f, f_khz, relative_db) + match_db
    b.scatter(f,level,color='#08776e',s=21,zorder=5)
    b.annotate(f'{level:+.1f} dB',(f,level),xytext=offset,textcoords='offset points',fontsize=9)
for ax in (a,b):
    ax.grid(alpha=.18)
    ax.spines[['right','top']].set_visible(False)
    ax.set_xlim(1,1000)
    ax.axvspan(205,225,color='#f3c679',alpha=.2,linewidth=0)
    ax.axvspan(630,750,color='#e88462',alpha=.17,linewidth=0)
ticks = [1,2,5,10,20,50,100,150,213,300,400,528,674,1000]
b.set_xticks(ticks,labels=ticks)
fig.savefig(out/'rp_gain.png',dpi=145)
