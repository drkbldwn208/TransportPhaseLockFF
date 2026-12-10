"""Release and paired checkerboard populations from the fixed-detuning power scan."""
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt

folder = Path(__file__).resolve().parent
shots = np.genfromtxt(folder/'power_scan.csv', delimiter=',', names=True)
powers = np.unique(shots['power_ratio'])
groups = [shots[shots['power_ratio']==p] for p in powers]
clean = np.array([g['end_P11_percent_clean'] for g in groups])
replay = np.array([g['end_P11_percent_replay'] for g in groups])
diff = replay-clean
p = 100*(powers-1)

fig,(frac,delta)=plt.subplots(2,1,figsize=(8.2,5.5),layout='constrained',sharex=True)
fig.suptitle('Four checkerboard momentum peaks after a 1 ms hold',weight='semibold',fontsize=15)
frac.axhspan(5,10,color='#9aa9b0',alpha=.16)
frac.plot(p,clean.mean(axis=1),'o-',color='#304457',label='Clean')
frac.plot(p,replay.mean(axis=1),'s--',color='#b65029',label='Measured laser noise')
frac.set(ylabel='Atoms in four peaks (%)',title='Mean across 32 simulated releases per setting')
frac.legend(frameon=False,ncols=2)
lo,mid,hi=np.percentile(diff,[10,50,90],axis=1)
delta.axhline(0,color='#304457',lw=.9)
delta.vlines(p,lo,hi,lw=2,color='#33818c')
delta.scatter(p,mid,s=24,color='#185861',zorder=3)
delta.set(xlabel='Final pump power above the clean threshold (%)',ylabel='Change in population\n(percentage points)',
          title='Measured noise minus clean, paired by initial seed; median and 10th–90th percentile')
for ax in (frac,delta):
    ax.spines[['right','top']].set_visible(False)
    ax.grid(axis='y',alpha=.18)
fig.savefig(folder/'power_scan.png',dpi=175)
