"""Estimate the smooth RP-input to optical-frequency response over the measured band."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import least_squares
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter

folder = Path(__file__).resolve().parent
d = pd.read_csv(folder / "optical_response.csv")
f = d.frequency_hz.to_numpy() / 1000  # kHz
plant = (d.fm_real_MHz_per_V + 1j*d.fm_imag_MHz_per_V).to_numpy()
rp = 1.036 * np.exp(-2j*np.pi*f*1000*220e-9)
iir = 10**(d.iir_relative_gain_db.to_numpy()/20) * np.exp(1j*np.deg2rad(d.iir_relative_phase_deg))
response = plant * rp * iir

# Fit the background using the regular 5 kHz survey grid. Dense resonance
# measurements otherwise give those frequencies hundreds of times more weight.
survey = np.rint(f*1000).astype(int) % 5000 == 0
background = survey.copy()
for lo, hi in [(65,95), (155,255), (285,315), (525,565)]:
    background &= ~((f >= lo-.001) & (f <= hi+.001))

def fit_line(x, y, scale):
    def residual(p):
        return (p[0] + p[1]*x - y) / scale
    return least_squares(residual, [np.median(y), 0], loss="soft_l1").x

# A gently varying magnitude in dB and a constant phase slope over 50–580 kHz.
# Fit the background of the plant, then add the measured RP bypass gain/delay.
a, b = fit_line(np.log10(f[background]/200), 20*np.log10(abs(plant[background])), 1)
c, e = fit_line(f[background]-200, np.angle(plant[background],deg=True), 6)
grid = np.geomspace(50,580,700)
bg_mag = a + b*np.log10(grid/200) + 20*np.log10(1.036)
bg_phase = c + e*(grid-200) - 360*grid*1000*220e-9
print('Background frequency kHz, gain MHz/V, phase deg')
for x in [50,100,200,300,400,500,580]:
    print(x, np.round(10**(np.interp(x,grid,bg_mag)/20),2), np.round(np.interp(x,grid,bg_phase),1))
print('Combined phase slope equivalent ns:', 220-e/360*1e6, 'fit points:', background.sum())
# The actuator modulates frequency. Its optical phase response is H_nu / (j f).
optical_phase = "--optical-phase" in sys.argv
if optical_phase:
    response = response * 1e6 / (1j * f * 1000)
    bg_mag += 20*np.log10(1e6 / (grid * 1000))
    bg_phase -= 90
fig, axes = plt.subplots(2,2,sharex='col',layout='constrained',figsize=(10.8,6.2),
                         gridspec_kw={'width_ratios':[2.25,1]})
for j in range(2):
    mag,phase = axes[:,j]
    select = np.ones(len(f),dtype=bool) if j==0 else ((f>=59.9)&(f<=100.1))
    color = '#93acba' if j==0 else '#146380'
    mag.plot(f[select],20*np.log10(abs(response[select])),'.' if j==0 else '.-',
             ms=3 if j==0 else 7,color=color,lw=1,label='With installed IIR (predicted)')
    phase_deg = np.angle(response[select], deg=True)
    if optical_phase:
        phase_deg = (phase_deg + 310) % 360 - 310
    phase.plot(f[select],phase_deg,'.' if j==0 else '.-',
               ms=3 if j==0 else 7,color=color,lw=1)
    mag.plot(grid,bg_mag,color='#b35121',lw=2.8,label='Smooth background')
    phase.plot(grid,bg_phase,color='#b35121',lw=2.8)
    phase.set_xlabel('Modulation frequency (kHz)')
    for ax in (mag,phase):
        ax.grid(alpha=.2)
        if j==0:
            ax.set_xscale('log')
            ax.set_xlim(48,600)
            ax.xaxis.set_major_locator(FixedLocator([50,75,100,150,200,300,400,550]))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x:g}'))
            ax.xaxis.set_minor_formatter(NullFormatter())
        else:
            ax.set_xlim(59,101)
axes[0,0].set_title('Optical phase response' if optical_phase else 'Broadband frequency actuation')
axes[0,1].set_title('Low-frequency detail')
axes[0,0].set_ylabel('Gain (dB re 1 rad/V)' if optical_phase else 'Gain (dB re 1 MHz/V)')
axes[1,0].set_ylabel('Transfer phase (degrees)')
axes[0,0].legend(loc='lower right',fontsize=9)
fig.suptitle('Red Pitaya + intermediate EOM drive path',fontsize=15)
if optical_phase:
    for ax in axes[1]:
        ax.axhline(-180, color='#423b37', ls='--', lw=.8)
name = 'rp_eom_optical_phase_background.png' if optical_phase else 'rp_eom_fm_background.png'
fig.savefig(folder / name,dpi=170)
