"""Estimate fast phase-loop return using the measured optical plant with slow lock engaged."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

out = Path(__file__).resolve().parent
root = out.parents[1]
sys.path.insert(0, str(root / 'red_pitaya_eom_iir'))
from design import response as equalizer_response

data = pd.read_csv(out / "optical_bypass_20261210_172008_969069.csv")
data['frequency_hz'] = data.frequency_hz.round().astype(int)
data = data[data.valid & (data.frequency_hz < 585000)].copy()
data['phase_gain'] = data.phase_real_rad_per_v + 1j * data.phase_imag_rad_per_v
repeats = data.pivot(index='frequency_hz', columns='repeat', values='phase_gain')
f = repeats.index.to_numpy()
plant = repeats.mean(axis=1).to_numpy()
assert repeats.notna().all().all()

# Sign-adjusted MAIN/input shape estimated from MON/error with FLI 9 (ALL0108).
# Interpolate the medians over 5 nearby frequency bins to reduce witness noise.
cal = pd.read_csv(root / 'ILAData/hybrid_engagement_20261207/fli/closed_loop_injection/falc_inverting_60khz/gain_step/ALL0108_electrical.csv')
centers = np.array([50,60,80,100,125,160,200,250,300,350,400,450,500,550,580])*1000
gain_db, deg = [], []
for center in centers:
    local = cal[(abs(cal.frequency_hz-center) <= 10000) & (cal.coherence >= .6)]
    if local.empty:
        local = cal[abs(cal.frequency_hz-center) <= 10000]
    gain_db.append(local.gain_db.median())
    deg.append(local.phase_deg.median())
c = 10**((np.interp(np.log(f),np.log(centers),gain_db)-gain_db[6])/20) * np.exp(1j*np.deg2rad(np.interp(np.log(f),np.log(centers),deg)))
# Nominal FLD 9 and its magnitude normalization at 200 kHz.
def lead(freq_hz):
    return (1+1j*freq_hz/42000)/(1+1j*freq_hz/230000)

# Optical data are referenced to measured preamp input. Add loaded RP path once.
# ALL0067 and ALL0068 were matched bypass at 400 kHz. Single-frequency estimate.
rp = 1.036 * np.exp(-2j*np.pi*f*219.65e-9)
k_mixer = 0.18  # local fringe slope in V/rad at quadrature
rows = []
model_table = pd.DataFrame(dict(frequency_hz=f))
curves = []
rng = np.random.default_rng(410)
# At each measured frequency, resample the four complex repeats and average them.
p4 = repeats.to_numpy()
boot = np.mean(p4[np.arange(len(f))[None,:,None],rng.integers(0,4,(400,len(f),4))],axis=2)
for eq_name, eq in [('bypass',1),('installed IIR',equalizer_response(f))]:
    for setting, controller in [('FLI 9',c),('FLI 9 + FLD 9',c*lead(f)/abs(lead(200000)))]:
        scale = rp * k_mixer * eq * controller
        unit = scale * plant
        key = (eq_name+' '+setting).replace(' ','_').replace('+','plus')
        model_table[key+'_real_at_1V_per_V'] = unit.real
        model_table[key+'_imag_at_1V_per_V'] = unit.imag
        # Gain at which the Nyquist samples FIRST enter a distance 0.5 of -1
        # as gain rises from zero. Fixed-frequency linear scaling, no extrapolation.
        def peak_limit(z):
            h = abs(z)**2
            discr = z.real**2 - .75*h
            with np.errstate(invalid='ignore'):
                g = (-z.real-np.sqrt(discr))/h
            return np.where((z.real < 0) & (discr>=0),g,np.inf)
        limits = peak_limit(unit)
        j = np.argmin(limits)
        boot_limits = np.min(peak_limit(boot*scale),axis=1)
        print(eq_name, setting, 'first +6dB peaking at',f[j],np.round(limits[j],3),'boot gain 5/50/95%',np.round(np.percentile(boot_limits,[5,50,95]),3))
        rows.append(dict(rp_mode=eq_name,controller=setting,limiting_hz=f[j],gain_at_6dB_sensitivity=limits[j],resample_p05=np.percentile(boot_limits,5),resample_p95=np.percentile(boot_limits,95)))
        curves.append((eq_name,setting,unit))
model_table.to_csv(out/'falc_return.csv',index=False)
pd.DataFrame(rows).to_csv(out/'falc_gain_limits.csv',index=False)

# Plot an equal 200 kHz controller gain for a fair comparison of loop shapes.
test_gain = .18
fig, axes = plt.subplots(3, 2, figsize=(11, 8), sharex='col', sharey='row')
fig.subplots_adjust(left=.09,right=.98,top=.85,bottom=.11,hspace=.14,wspace=.10)
styles = {('bypass','FLI 9'):('0.55','--'),('installed IIR','FLI 9'):('#186896','-'),
          ('installed IIR','FLI 9 + FLD 9'):('#bf5a24','-')}
for eq,setting,unit in curves:
    if (eq,setting) not in styles:
        continue
    color,ls=styles[(eq,setting)]
    L = test_gain * unit
    phi = np.angle(L,deg=True)
    phi = np.where(phi>30,phi-360,phi)
    for col in range(2):
        for row, y in enumerate([20*np.log10(abs(L)),phi,-20*np.log10(abs(1+L))]):
            axes[row,col].plot(f/1000,y,color=color,ls=ls,lw=1.2,label=eq+' · '+setting)
for col in range(2):
    for row, reference in enumerate([0,-180,6.02]):
        ax=axes[row,col]
        ax.axhline(reference,color='k',lw=.8,ls=':')
        ax.grid(alpha=.25)
    axes[-1,col].set_xlabel('Modulation frequency (kHz)')
axes[0,0].set_xlim(50,580)
axes[0,1].set_xlim(204,216)
axes[0,0].set_title('Measured survey')
axes[0,1].set_title('Doublet and shoulder')
axes[0,0].set_ylabel('Return gain |L| (dB)')
axes[1,0].set_ylabel('Return phase (°)')
axes[2,0].set_ylabel('Sensitivity |1/(1+L)| (dB)')
fig.legend(*axes[0,0].get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.5,.95),ncol=3,frameon=False)
fig.suptitle('Predicted fast-loop return at 0.18 V/V FALC gain at 200 kHz',weight='bold',y=.982)
fig.text(.09,.022,'Mixer slope 0.18 V/rad at the restoring quadrature. RP bypass modeled as 1.036 V/V and 220 ns. Curves connect measured frequencies.',fontsize=9)
fig.savefig(out/'falc_loop_bode.png',dpi=165,bbox_inches='tight')
