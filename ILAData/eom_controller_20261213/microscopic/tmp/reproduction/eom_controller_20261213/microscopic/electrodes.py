"""Test a shared differential optical response, using only one complex calibration.

Fit 205–215 kHz, predict the two *quadratures* outside this interval. The
older electrical tee result is independent of these optical scale factors.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent
data = here.parents[1]
scans = data/'eom_electrodes_20261213'
loaded = pd.read_csv(data/'offload_filter_20261208/eom_sweep/electrical/loaded/loaded_transfer.csv')
amplifier = np.mean(loaded.loaded_real + 1j*loaded.loaded_imag)
def read(pattern):
    p = next(scans.glob(pattern))
    r = pd.read_csv(p)
    r = r[r.valid & r['flags'].fillna('').eq('')].copy()
    r['f_kHz'] = r.frequency_hz.round()/1000
    r['h'] = (r.fm_real_hz_per_v + 1j*r.fm_imag_hz_per_v) / 1000
    z = r.pivot(index='f_kHz',columns=['direction','repeat'],values='h')
    assert z.shape == (87,4) and np.isfinite(z.values).all()
    return z.index.values, z.values

f, custom = read('raw/custom_150V*.csv')
fit = (f>=205) & (f<=215)
reference = custom.mean(axis=1)
rows=[]
fig,axs=plt.subplots(2,1,sharex=True,figsize=(7.45,3.1),layout='constrained')
for label,pattern in [('direct','raw/custom_15V*204314*.csv'),('Sirah','sirah/*213656*.csv')]:
    freq,target = read(pattern)
    np.testing.assert_equal(freq,f)
    y = target.mean(axis=1)
    a = np.vdot(reference[fit],y[fit])/np.vdot(reference[fit],reference[fit])
    residual = y - a*reference
    sem2 = (np.var(target,axis=1,ddof=1)+abs(a)**2*np.var(custom,axis=1,ddof=1))/4
    err = np.sqrt(np.mean(abs(residual[~fit])**2))
    noise = np.sqrt(np.mean(sem2[~fit]))
    rows.append([label,fit.sum(),(~fit).sum(),abs(a),np.angle(-a,deg=True),err,noise])
    if label=='direct':
        print('A',abs(amplifier),np.angle(amplifier,deg=True))
        print('−A * direct/custom',abs(-amplifier*a),np.angle(-amplifier*a,deg=True))
        for j,op in enumerate([np.real,np.imag]):
            ax=axs[j]
            ax.axvspan(205,215,color='#dceeed',lw=0)
            ax.axhline(0,c='#90a4ab',lw=.6)
            ax.plot(f,op(reference*a),lw=1.55,color='#AE4917',label='Scaled custom')
            ax.errorbar(f,op(y),yerr=np.sqrt(sem2),fmt='.',ms=3.8,color='#195d8a',
                        ecolor='#8baabd',elinewidth=.65,label='Direct drive')
            ax.set(ylabel=('In phase' if j==0 else 'Quadrature')+'\n(kHz/V)',xlim=(195,235))
            ax.spines[['top','right']].set_visible(False)
            ax.grid(alpha=.17)
            if j==0: ax.legend(frameon=False,fontsize=9,loc='upper right')
axs[1].set_xlabel('Drive frequency (kHz)')
fig.savefig(here/'figures/electrodes.pdf',bbox_inches='tight',pad_inches=.04)
out = pd.DataFrame(rows,columns=['target','fit_points','test_points','gain','phase_after_sign_deg',
    'held_rms_kHz_V','repeat_scatter_kHz_V'])
out.to_csv(here/'electrode_test.csv',index=False)
print(out.to_string(index=False))
