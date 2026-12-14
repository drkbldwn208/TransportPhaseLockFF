"""Compare the composite return and rejection for two finite-gain operating points."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'interpretation'))
from fli9_near_threshold import installed_response, optical_plant, unit_return, unity_crossings


def main():
    candidate = pd.read_csv(HERE/'optimized_return.csv')
    f = candidate.frequency_hz.to_numpy()
    unit = unit_return(f, optical_plant(f), None)
    loops = {'Installed, FLI 9 at 0.24 V/V': (f, .24 * unit * installed_response(f)),
             'Optimized over 50–300 kHz': (f, (candidate.loop_real + 1j*candidate.loop_imag).to_numpy())}
    if (HERE/'wideband/optimized_return.csv').exists():
        wide = pd.read_csv(HERE/'wideband/optimized_return.csv')
        fw = wide.frequency_hz.to_numpy()
        # Use the same low-frequency calibration as the broader optimization.
        sys.path.insert(0,str(HERE/'wideband'))
        from optimize_wide import optical_model
        loops['Installed, FLI 9 at 0.24 V/V'] = (fw, .24*optical_model(fw)*installed_response(fw))
        loops['Optimized over 30–300 kHz'] = (fw, (wide.loop_real + 1j*wide.loop_imag).to_numpy())
    if (HERE/'balanced/optimized_return.csv').exists():
        del loops['Optimized over 50–300 kHz']
        balanced = pd.read_csv(HERE/'balanced/optimized_return.csv')
        loops['Candidate improving both bands'] = (balanced.frequency_hz.to_numpy(),
                (balanced.loop_real+1j*balanced.loop_imag).to_numpy())
    fig, axes = plt.subplots(3,1,sharex=True,figsize=(9,7.7),layout='constrained')
    rows = []
    for (name,(f,l)), color, style in zip(loops.items(),['#835824','#80765c','#238259'],['-','--','-']):
        # Unwrap on a shared initial branch. Values include phase integration and RP delay.
        phase_deg = np.rad2deg(np.unwrap(np.angle(l)))
        phase_deg -= 360*round((phase_deg[0]+100)/360)
        rejection_db = 20*np.log10(abs(1+l))
        for ax,y in zip(axes,[20*np.log10(abs(l)),phase_deg,rejection_db]):
            ax.semilogx(f/1e3,y,color=color,ls=style,label=name,lw=1.4)
        for fc,kind in unity_crossings(f,l):
            rows.append([name,fc,kind])
        print(name, 'crossings',unity_crossings(f,l),'suppression at 175,213,300 kHz (dB)',
              np.interp([175e3,213e3,300e3],f,rejection_db))
    pd.DataFrame(rows,columns=['controller','crossing_hz','direction']).to_csv(HERE/'gain_crossings.csv',index=False)
    for i,ax in enumerate(axes):
        ax.axvspan(206,225,color='#ce9c43',alpha=.16)
        ax.axhline([0,-180,0][i],lw=.8,color='.45',ls='--')
        ax.grid(alpha=.2,which='both')
        ax.set_ylabel(['Return gain (dB)','Unwrapped phase (deg)','Rejection (dB)\npositive = quieter'][i])
    axes[0].legend(loc='best',fontsize=9,frameon=False)
    axes[0].set_title('Composite intermediate-electrode loop, including the Red Pitaya delay')
    ticks=[30,50,75,100,150,175,213,250,300,400,580]
    axes[-1].set(xticks=ticks,xticklabels=ticks,xlim=(30,580),xlabel='Offset frequency (kHz)')
    fig.savefig(HERE/'loop_and_rejection.png',dpi=165)

if __name__ == '__main__':
    main()
