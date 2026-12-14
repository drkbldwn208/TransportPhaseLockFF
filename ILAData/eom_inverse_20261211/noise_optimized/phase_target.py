"""Test a 0.1-rad relative phase budget against the measured beat PSD and EOM model.
The bandwidth curves are ideal comparisons for the present reference and slow lock.
They exclude electronics delay, readout noise added by feedback and actuator resonances.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
TARGET_RAD = .1
UPPER_HZ = 1.9e6


def main():
    modes = pd.read_csv(HERE / 'mechanical_modes.csv')
    center, width, weight = modes[['center_kHz', 'width_kHz', 'signed_weight_MHz_per_V']].to_numpy().T
    # Real prompt coefficient from test_mechanical_model.py, in preamp-referred MHz/V.
    # A common amplifier phase rotates every vector equally and is removed here.
    prompt = 1.07886086
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11.5, 4.75), layout='constrained')
    colors = ['#226597', '#bf5529']
    for freq, color in zip([207.75, 220.625], colors):
        components = weight*center*width / (center**2-freq**2+1j*width*freq)
        total = prompt + sum(components)
        ax.annotate('', xy=(total.real, total.imag), xytext=(prompt, 0),
                    arrowprops=dict(arrowstyle='->', color=color, lw=2))
        ax.plot([0,total.real],[0,total.imag],ls=':',lw=1.7,color=color)
        ax.scatter(total.real,total.imag,color=color,s=25,label=f'{freq:g} kHz   |H| = {abs(total):.2f} MHz/V')
    ax.annotate('',xy=(prompt,0),xytext=(0,0),arrowprops=dict(arrowstyle='->',lw=2,color='#292b2b'))
    ax.text(.51,.13,'prompt',ha='center',fontsize=10)
    ax.text(1.46,-1.05,'strain',color=colors[0],fontsize=10)
    ax.axvline(0,lw=.5,color='.6',zorder=-1)
    ax.axhline(0,lw=.5,color='.6',zorder=-1)
    ax.set(xlim=(-.9,2.8),ylim=(-3.5,.7),aspect='equal',xlabel='In-phase FM gain (MHz/V)',
           ylabel='Quadrature FM gain (MHz/V)',title='Two ways the same electrode tunes the light')
    ax.legend(loc='lower left',fontsize=8.5,frameon=False)
    data=pd.read_csv(HERE/'measured_phase_psd.csv')
    f=data.frequency_hz.to_numpy()
    df=f[1]-f[0]
    band=(f>=30e3)&(f<UPPER_HZ)
    offsets=f[band]
    cross_hz=np.geomspace(30e3,1.6e6,310)
    rows=[]
    for col,style in [('slow_train','-'),('slow_holdout','--')]:
        p=data[col].to_numpy()[band]
        # L=fc/(if) implies |S|^2=f^2/(f^2+fc^2). The brickwall excludes all measured
        # variance below fc. PSD is one sided; do not multiply either sum by two.
        tail=np.sqrt(np.cumsum(p[::-1])[::-1]*df)
        ideal_tail=np.interp(cross_hz,offsets,tail)
        ideal_loop=np.array([np.sqrt(np.sum(p/(1+(fc/offsets)**2))*df) for fc in cross_hz])
        bx.loglog(cross_hz/1e3,ideal_tail,ls=style,color='#267858',lw=2,
                  label='Perfect suppression below cutoff' if style=='-' else None)
        bx.loglog(cross_hz/1e3,ideal_loop,ls=style,color='#226597',lw=2,
                  label='Ideal integrator with crossover shown' if style=='-' else None)
        rows.extend(zip([col]*len(cross_hz),cross_hz,ideal_tail,ideal_loop))
        print(col,'cutoff/crossover for 0.1 rad in 30 kHz–1.9 MHz (kHz)',
              *(np.interp(TARGET_RAD, arr[::-1], cross_hz[::-1])/1e3 for arr in [ideal_tail,ideal_loop]))
    bx.axhline(TARGET_RAD,color='#b53c27',lw=1.5,label='0.1 rad target')
    bx.set(xlabel='Hypothetical cutoff or crossover (kHz)',ylabel='Residual phase RMS (rad)',
           title='Remaining noise from 30 kHz to 1.9 MHz',xlim=(30,1600),ylim=(.03,1.4))
    bx.set_xticks([30,100,300,600,1000,1600],labels=['30','100','300','600','1000','1600'])
    bx.grid(which='both',alpha=.18)
    bx.legend(fontsize=8,frameon=False)
    fig.savefig(HERE/'phase_target.png',dpi=175)
    pd.DataFrame(rows,columns=['slow_only_record','cutoff_or_crossover_Hz','ideal_brickwall_rms_rad',
                              'ideal_integrator_rms_rad']).to_csv(HERE/'phase_target.csv',index=False,float_format='%.8g')

if __name__=='__main__':
    main()
