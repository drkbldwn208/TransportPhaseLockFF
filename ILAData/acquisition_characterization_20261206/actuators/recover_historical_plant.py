"""Recover effective actuator/controller magnitude from the old optical PLL FRA.

The result is referred to the shared analog error input, not directly to the
EOM voltage. It includes both feedback branches and their old controllers.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[2]
SOURCE=PROJECT/'exports/fra_export_2026-10-23/data/closed_loop/laser_loop_20261014_053953.csv'
d=pd.read_csv(SOURCE)
keep=d.reliable.astype(str).str.lower().eq('true') & ~d.clipped.astype(str).str.lower().eq('true')
d=d[keep].copy()
f=d.frequency_hz.to_numpy()
L=d.loop_re.to_numpy()+1j*d.loop_im.to_numpy()
K_codes_per_rad=419432/(256*2*np.pi)
nominal_V_per_code=2/65536
K_V_per_rad=K_codes_per_rad*nominal_V_per_code
# Only the phase processing after IQ is removed here; converter/receiver
# dynamics remain in this effective response. Pure delay does not change |K|.
tau_post_iq_s=61.03515625e-9
D=K_V_per_rad*np.exp(-2j*np.pi*f*tau_post_iq_s)
P_freq=-1j*f*L/D
pd.DataFrame(dict(frequency_hz=f,loop_magnitude=abs(L),
    effective_frequency_gain_Hz_per_V=abs(P_freq),
    effective_frequency_real_Hz_per_V=P_freq.real,
    effective_frequency_imag_Hz_per_V=P_freq.imag,
    assumed_output_span_Vpp=2.0,detector_gain_V_per_rad=K_V_per_rad)).to_csv(ROOT/'historical_effective_frequency_response.csv',index=False)
fig,ax=plt.subplots(figsize=(8,4.5),constrained_layout=True)
ax.loglog(f,abs(P_freq)/1e6,'o-',ms=3)
ax.set(xlabel='Modulation frequency [Hz]',ylabel='Effective frequency gain [MHz / V of common error]',title='October 14 optical PLL: both old analog branches included\nConditional on 2 Vpp output calibration; not EOM-only Hz/V')
ax.grid(which='both',alpha=.3)
fig.savefig(ROOT/'historical_effective_frequency_response.png',dpi=150)
