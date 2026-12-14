"""Fast electrode isolation needed for a target at 300 kHz.

Use the 1.59 Vpp direct drive data and 39.8 mVpp custom preamp data, averaging
complex responses from repeats. Fast response above 235 kHz is unmeasured.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import signal
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / 'eom_electrodes_20261213/raw'

def read_sweep(pattern):
    raw = pd.read_csv(next(SRC.glob(pattern)))
    r = raw[raw.valid & raw["flags"].fillna("").eq("")]
    means = r.groupby(r.frequency_hz.round())[["fm_real_hz_per_v","fm_imag_hz_per_v"]].mean()
    return (means.fm_real_hz_per_v + 1j*means.fm_imag_hz_per_v)

def hp(f, kind):
    if kind == 'Elliptic':
        # Minimum order filter for 35 dB stop through 230 kHz, 1 dB pass from 300 kHz.
        order, corner = signal.ellipord(300e3, 230e3, 1, 35, analog=True)
        z,p,k = signal.ellip(order, 1, 35, corner, 'highpass', analog=True, output='zpk')
    else:
        z,p,k = signal.butter(int(kind[0]), 250e3, 'highpass', analog=True, output='zpk')
    h = signal.freqs_zpk(z,p,k,f)[1]
    return h/abs(signal.freqs_zpk(z,p,k,[300e3])[1][0])

if __name__ == "__main__":
    h_fast = read_sweep("custom_15V*204314*.csv")
    h_slow = read_sweep("custom_150V*.csv")
    f = h_fast.index.to_numpy()
    h_slow = h_slow.to_numpy()
    h_fast = h_fast.to_numpy()
    mask = (f>=205e3)&(f<=215e3)
    ratio = h_fast/h_slow
    scale = np.median(abs(ratio[mask]))
    print('Relative scale and phase with inversion', scale, np.median(np.angle(-ratio[mask],deg=True)))
    print('Phase spans', [np.rad2deg(np.ptp(np.unwrap(np.angle(v)))) for v in [h_fast,h_slow]])
    # Illustrative off-resonant sensitivity from the fitted prompt preamp gain.
    h300 = 25e3 # Hz/V, approximating 1.079e6 * 0.0228
    target300 = 1.
    allowed = .1
    gain = target300*300e3/(.18*h300)
    fast_return = .18*gain*abs(h_fast)/f
    print('Fast gain at 300 kHz for 25 kHz/V, V/V',gain)
    records = []
    fig,axes=plt.subplots(2,2,figsize=(10.4,6.4),layout='constrained')
    for v,label,color in [(h_slow*scale,'Custom × 0.0228','#778593'),(-h_fast,'Direct ±15 V, sign flipped','#007779')]:
        axes[0,0].plot(f/1000,abs(v)/1e3,label=label,c=color,lw=1.8)
        axes[1,0].plot(f/1000,np.unwrap(np.angle(v))*180/np.pi,c=color,lw=1.8)
    axes[0,0].set(title='Measured optical response',ylabel='FM per input volt (kHz/V)')
    axes[1,0].set(xlabel='Drive frequency (kHz)',ylabel='Unwrapped phase (degrees)')
    axes[0,0].legend(fontsize=8)
    axes[0,1].set(title='Fast electronics normalized at 300 kHz',ylabel='Relative gain (dB)',ylim=(-55,5))
    axes[0,1].plot(f/1000,20*np.log10(allowed/fast_return),lw=1.5,c='black',label='Ceiling for |Lfast| ≤ 0.1')
    axes[1,1].set(xlabel='Drive frequency (kHz)',ylabel='Filter phase (degrees)',ylim=(-180,180))
    grid=np.arange(195e3,420001.,100.)
    mask2 = (f>=205e3)&(f<=230e3)
    for kind,color in [('1-pole','#8172a8'),('4-pole','#c87314'),('Elliptic','#126594')]:
        h=hp(grid,kind)
        axes[0,1].plot(grid/1000,20*np.log10(abs(h)),label=kind,c=color,lw=1.5)
        phase=np.angle(h,deg=True)
        phase[1:][abs(np.diff(phase))>180]=np.nan
        axes[1,1].plot(grid/1000,phase,lw=1.5,c=color)
        t=fast_return*abs(hp(f,kind))
        pha=np.angle(hp(np.array([300e3,325e3,350e3]),kind),deg=True)
        k=np.argmax(t[mask2])
        records.append([kind, np.max(t[mask2]),f[mask2][k]/1e3,*pha])
    axes[0,1].legend(fontsize=8,loc='lower right')
    for a in axes.ravel():
        a.grid(alpha=.2)
        a.axvspan(205,230,color='0.6',alpha=.12,lw=0)
        a.spines[['right','top']].set_visible(False)
    fig.suptitle('Why a corner above the triplet still needs a stopband',weight='bold')
    fig.savefig(HERE/'fast_isolation.png',dpi=150)
    table=pd.DataFrame(records,columns=['filter','max_fast_return_205_230','peak_kHz','phi300_deg','phi325_deg','phi350_deg'])
    table.to_csv(HERE/'isolation_summary.csv',index=False)
    print(table.to_string(index=False))
    print('Peak required suppression (dB)',20*np.log10(np.max(fast_return[mask2])/allowed))
