"""Plot the measured-plant prediction of FLI 9 disturbance rejection at the compared settings."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from validate import measured_plants, installed_response, response, balanced_coefficients
from make_coefficients import mode_parameters

here = Path(__file__).resolve().parent
shape = pd.read_csv(here/'controller_settings.csv').iloc[0, :11].to_numpy()
modes = mode_parameters(shape)
_, *balanced = balanced_coefficients()
plants = measured_plants()
f, plant = plants['Dec 11 fitted grid']
results = pd.read_csv(here/'validation_gain.csv').set_index('controller')
sys.path.insert(0, str(here/'alternate'))
from verify_extra_sections import build_sections, EXTRA
base_shape, *_ = balanced_coefficients()
eight = build_sections(base_shape, EXTRA)[:3]
eight_gain = pd.read_csv(here/'alternate/validation_gain.csv').set_index('controller').loc['new notch','operating_gain_V_V']
colors = ['#888888','#bf601f','#126c8e']
controllers = [('balanced','Previous broad-notch filter',lambda f:response(f,*balanced),results.loc['balanced','operating_gain_V_V']),
               ('five','Five modes • upper shoulder',lambda f:response(f,*modes),results.loc['new notch','operating_gain_V_V']),
               ('new notch','Eight modes • lower total RMS',lambda f:response(f,*eight),eight_gain)]
fig, axes = plt.subplots(2, 2, figsize=(11.1, 6.6), sharex='col', layout='constrained',
                         gridspec_kw={'width_ratios':[1.45,1]})
for (name, label, eq, gain), color in zip(controllers,colors):
    L = plant*eq(f)*gain
    for col, domain in enumerate([(30,580), (195,235)]):
        use = (f/1000 >= domain[0]) & (f/1000 <= domain[1])
        axes[0,col].plot(f[use]/1000,20*np.log10(abs(L[use])),c=color,lw=1.5,label=label)
        axes[1,col].plot(f[use]/1000,20*np.log10(abs(1+L[use])),c=color,lw=1.5)
    if name == 'new notch':
        for tag,(fr,hr) in plants.items():
            if tag.startswith('Dec 13'):
                r = gain*eq(fr)*hr
                axes[0,1].scatter(fr/1000, 20*np.log10(abs(r)), c=color,s=5,alpha=.19)
                axes[1,1].scatter(fr/1000, 20*np.log10(abs(1+r)),c=color,s=5,alpha=.19)

axes[0,0].set_title('Custom amplifier, ±150 V electrode, FLI 9')
axes[0,1].set_title('Triplet detail · dots use Dec 13 data')
axes[0,0].set_ylabel('Composite return gain  |L|  (dB)')
axes[1,0].set_ylabel('Disturbance rejection  (dB)\nPositive means quieter')
for row in range(2):
    for col in range(2):
        a=axes[row,col]
        a.axvspan(205,225,color='#afbbc7',alpha=.23,lw=0)
        a.axhline(0,c='0.28',lw=.8,ls='--')
        a.grid(alpha=.24)
        if col==0:
            a.set_xscale('log')
            ticks=[30,50,75,100,150,200,300,400,580]
            a.set_xticks(ticks,labels=list(map(str,ticks)))
            a.set_xlim(30,580)
        else:
            a.set_xlim(195,235)
    axes[1,row].set_xlabel('Fourier frequency (kHz)')
axes[0,0].legend(fontsize=8,framealpha=.92)
fig.savefig(here/'compared_rejection.png',dpi=170)
