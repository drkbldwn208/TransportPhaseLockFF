"""Compare quantized equalizer candidates with a smooth target for optical phase per volt.

The common optical frequency-to-phase conversion and measured RP through delay
cancel in this ratio. The additional pipeline delays of expanded filters remain.
No coefficients are written to the board.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import least_squares

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder.parents[1] / 'red_pitaya_eom_iir'))
import design

data = pd.read_csv(folder/'optical_response.csv')
hz = data.frequency_hz.to_numpy()
khz = hz/1000
plant = (data.fm_real_MHz_per_V+1j*data.fm_imag_MHz_per_V).to_numpy()

# Reproduce the background target of the preceding Bode plot.
keep = np.rint(hz).astype(int)%5000 == 0
for a,b in ((65,95),(155,255),(285,315),(525,565)):
    keep &= ~((khz>=a-.001)&(khz<=b+.001))
def trend(x,y,scale):
    def residual(ab): return (ab[0]+ab[1]*x[keep]-y[keep])/scale
    a,b=least_squares(residual,[np.median(y[keep]),0],loss='soft_l1').x
    return a+b*x

background_db=trend(np.log10(khz/200),20*np.log10(abs(plant)),1)
background_deg=trend(khz-200,np.angle(plant,deg=True),6)
target=10**(background_db/20)*np.exp(1j*np.deg2rad(background_deg))
installed=list(design.SECTIONS)
previous=installed+[(173220,1720,173220,6500),(213003,2923,213003,6200)]
# Center and full damping width in Hz: numerator first, denominator second.
core = [(207828,1510,208526,2400),(209749,1629,210756,3600),
        (297875,1174,296370,3000),(173218,1730,167627,7150),(213003,2923,213003,6500)]
low = [(81040,5360,79320,4530),(89820,2500,90530,4520)]
high = [(540000,11360,539700,7810),(554900,2890,555220,4810)]

def equalizer(sections, extra_ns):
    design.SECTIONS=sections
    return design.response(hz)*np.exp(-2j*np.pi*hz*extra_ns*1e-9)

def validate(sections):
    design.SECTIONS=sections
    _,words,_=design.design()
    pr,pi,br,bi=words.T/2**17
    radius=abs(pr+1j*pi)
    bound=(abs(br+1j*bi)*8192+.5*np.sqrt(2)/512)/(1-radius)
    grid=np.geomspace(50000,585000,80000)
    gain_db=20*np.log10(abs(design.response(grid)))
    print('modes, largest pole radius, worst state bound, max boost dB:',len(sections),radius.max(),bound.max(),gain_db.max())
    return bound.max()<32768 and np.all(radius<1)

settings=[('RP bypass',np.ones(len(hz)), '#737d86'),
          ('Earlier 5 modes',equalizer(previous,8),'#d37a24'),
          ('Revised, incl. low band',equalizer(core+low,8),'#007683'),
          ('Also correcting upper band',equalizer(core+low+high,16),'#704592')]
bands=[(50,105),(158,185),(203,218),(294,302),(520,575)]
fig,axes=plt.subplots(2,len(bands),figsize=(15.2,6.3),layout='constrained',sharex='col',sharey='row')
rows=[]
for j,(lo,hi) in enumerate(bands):
    use=(np.rint(hz)>=1000*lo)&(np.rint(hz)<=1000*hi)
    for label,q,color in settings:
        h=plant[use]*q[use]/target[use]
        db,deg=20*np.log10(abs(h)),np.angle(h,deg=True)
        rows.append([label,lo,hi,db.min(),db.max(),max(abs(deg)),np.sqrt(np.mean(db**2)),np.sqrt(np.mean(deg**2))])
        for ax,y in zip(axes[:,j],(db,deg)):
            if label=='Also correcting upper band' and j!=4: continue
            ax.plot(khz[use],y, '.-',color=color,ms=3,lw=1.4,label=label)
    for ax in axes[:,j]:
        ax.grid(alpha=.2)
        ax.axhline(0,lw=.9,color='#252c30',ls='--')
    axes[0,j].set_title(f'{lo}–{hi} kHz',fontsize=12)
    axes[1,j].set_xlabel('Frequency (kHz)')
axes[0,0].set_ylabel('Gain relative to target (dB)')
axes[1,0].set_ylabel('Phase relative to target (degrees)')
handles,labels=axes[0,4].get_legend_handles_labels()
fig.legend(handles,labels,loc='outside lower center',ncol=4,frameon=False,fontsize=10)
fig.suptitle('Predicted optical phase response relative to the smooth broadband target',fontsize=16)
fig.savefig(folder/'cancellation_residuals.png',dpi=170)
print(pd.DataFrame(rows,columns=['setting','lo_kHz','hi_kHz','min_db','max_db','max_abs_phase_deg','rms_dB','rms_deg']).round(1).to_string(index=False))
for sections in [previous,core+low,core+low+high]:
    print('state fits:',validate(sections))

# Absolute Bode uses the same background as the earlier plot and the 220 ns RP through estimate.
table = pd.DataFrame(rows, columns=['setting','lo_kHz','hi_kHz','min_dB','max_dB',
                                    'max_abs_phase_deg','rms_dB','rms_deg'])
table.to_csv(folder/'cancellation_band_summary.csv', index=False)
fig, (ax, ph) = plt.subplots(2,1,figsize=(9.5,6.3),sharex=True,layout='constrained')
through = 1.036*np.exp(-2j*np.pi*hz*220e-9)*1e6/(1j*hz)
for label,h,color in [('Smooth target',target*through,'#1b202b')]+[
        (label,plant*q*through,color) for label,q,color in settings]:
    ax.plot(khz,20*np.log10(abs(h)),color=color,lw=1.4,label=label)
    phase_deg=(np.angle(h,deg=True)+310)%360-310
    ph.plot(khz,phase_deg,'.' if label!='Smooth target' else '--',ms=3,color=color)
ax.set_ylabel('Gain (dB re 1 rad/V)')
ph.set_ylabel('Phase (degrees)')
ph.axhline(-180,lw=1,ls=':',color='black')
ph.set_xlabel('Drive frequency (kHz)')
for a in [ax,ph]:
    a.grid(alpha=.2); a.set_xlim(50,580)
ax.legend(fontsize=8,ncol=2)
fig.suptitle('Predicted optical phase per volt, including RP through delay')
fig.savefig(folder/'cancellation_absolute_bode.png',dpi=160)
