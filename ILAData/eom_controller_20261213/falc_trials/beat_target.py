"""How strong must the 300–380 kHz beat disturbance be to change the trial order?

Use slow-lock I/Q outside that band. Within it, vary the *input* phase RMS
independently. Use old closed-loop spectra only for the shape, not the scale.
This is a sensitivity study for the new feedback loop, not de-embedding.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from trial_gain import m, rp, profiles

here = Path(__file__).resolve().parent
f_hz, forward = m.stage('0D', *m.plants_pair())['Dec 11 fitted grid']
df_hz = m.df
freq = m.noise_f
band = (freq >= 30e3) & (freq < 580e3)
bump = (freq >= 300e3) & (freq < 380e3)
other = band & ~bump
bump_shape = m.psd[['installed_1','installed_2']].mean(axis=1).to_numpy()[bump]
bump_fraction = bump_shape / bump_shape.sum()
slow_power = m.psd[['slow_train','slow_holdout']].mean(axis=1).to_numpy() * df_hz
colors = {'Low':'#226696','Balanced':'#008272','Upper':'#bb4b16'}
fig, (ax, bx) = plt.subplots(1, 2, figsize=(11.8,4.4), layout='constrained',
                              gridspec_kw={'width_ratios':[1.3,1]})
rows = []
for gain in (0.75, 1.5, 2.2, 2.6):
    for name in profiles:
        loop = gain*forward*rp(name,f_hz)
        attenuation = abs(1+np.interp(freq, f_hz, loop))**-2
        other_var = slow_power[other] @ attenuation[other]
        ratio = bump_fraction @ attenuation[bump]
        rows.append([name,gain,other_var,ratio,-10*np.log10(ratio)])
        if gain != 2.6:
            continue
        ax.plot(f_hz/1e3,20*np.log10(abs(1+loop)),label=name,color=colors[name],lw=1.6)
        bump_rms = np.linspace(0,1.6,201)
        bx.plot(bump_rms,np.sqrt(other_var+ratio*bump_rms**2),lw=2.2,color=colors[name],label=name)
table = pd.DataFrame(rows,columns=['profile','gain_V_V','other_var_rad2','bump_power_ratio','bump_rejection_dB'])
table.to_csv(here/'beat_target.csv',index=False,float_format='%.8g')
print(table.tail(3).to_string(index=False))
for a in (ax,bx):
    a.grid(alpha=.15)
    a.spines[['right','top']].set_visible(False)
ax.axhline(0,ls='--',color='.28',lw=.9)
ax.axvspan(205,225,color='.8',alpha=.5,lw=0)
ax.axvspan(300,380,color='#efc892',alpha=.35,lw=0)
ax.set(xlim=(30,580),ylabel='Beat rejection (dB)',xlabel='Fourier frequency (kHz)',
       title='Positive values mean less noise',xticks=[30,100,175,220,300,380,450,520,580])
ax.legend(frameon=False,ncol=3,fontsize=9)
bx.set(xlim=(0,1.6),ylabel='Predicted 30–580 kHz RMS (rad)',xlabel='300–380 kHz RMS before fast feedback (rad)',
       title='Vary only the disturbance in the shaded orange band')
fig.suptitle('Relative beat phase   /   flat FALC at 2.6 V/V   /   intermediate electrode alone',fontsize=14)
fig.savefig(here/'beat_target.png',dpi=150)
