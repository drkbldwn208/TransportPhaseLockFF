"""Plot the driven optical FM response, referenced to preamp voltage at RP IN2."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder.parents[1] / "red_pitaya_eom_iir"))
from design import response as equalizer_response

raw = pd.read_csv(next(folder.glob("optical_bypass_*.csv")))
# Round the DDS readback before excluding the nominal 585 kHz unlock point.
locked = raw.loc[(raw.frequency_hz.round() < 585_000) & raw.valid].copy()
locked["fm"] = (locked.fm_real_hz_per_v + 1j * locked.fm_imag_hz_per_v) / 1e6
means = locked.groupby("frequency_hz").fm.mean()
freq_hz = means.index.to_numpy()
fm = means.to_numpy()
sem = locked.groupby("frequency_hz").fm.apply(
    lambda h: np.sqrt(np.sum(abs(h - h.mean())**2) / (len(h) * (len(h)-1)))
).to_numpy()
eq = equalizer_response(freq_hz)
# This prediction is filtered / matched-bypass, excluding broadband board insertion.
cols = pd.DataFrame(dict(frequency_hz=freq_hz, n_valid=locked.groupby("frequency_hz").size().to_numpy(),
    fm_real_MHz_per_V=fm.real, fm_imag_MHz_per_V=fm.imag, complex_SEM_MHz_per_V=sem,
    fm_gain_MHz_per_V=abs(fm), fm_phase_deg=np.angle(fm, deg=True),
    iir_relative_gain_db=20*np.log10(abs(eq)), iir_relative_phase_deg=np.angle(eq,deg=True),
    predicted_equalized_gain_MHz_per_V=abs(eq*fm)))
cols.to_csv(folder / "optical_response.csv", index=False)

fig, axes = plt.subplots(2,3,figsize=(13,6.7),sharex="col",layout="constrained",
                         gridspec_kw={"width_ratios":[1.45,1,1]})
for i, (lo,hi,title) in enumerate([(50,580,"Survey through the last locked point"),
        (200,218,"208–213 kHz structure"), (294,302,"298 kHz resonance")]):
    band = (freq_hz >= lo*1e3-.1) & (freq_hz <= hi*1e3+.1)
    f = freq_hz[band]/1e3
    h = fm[band]
    a,b=axes[:,i]
    a.errorbar(f,abs(h),yerr=sem[band],fmt=".",color="#608394",alpha=.48,
               markersize=3,elinewidth=.7,label="Measured mean ± complex SEM")
    a.plot(f,abs(h),color="#155875",lw=1,alpha=.95)
    a.plot(f,abs(h*eq[band]),color="#b05120",lw=1.4,label="With current IIR (prediction)")
    # Wrapped phase uses dots to avoid suggesting continuity across branch cuts.
    b.plot(f,np.angle(h,deg=True),".",color="#155875",ms=3)
    b.plot(f,np.angle(h*eq[band],deg=True),".",color="#b05120",ms=2.5,alpha=.65)
    a.set_title(title,fontsize=12)
    for ax in (a,b):
        ax.grid(alpha=.18)
        ax.set_xlim(lo,hi)
    b.set_xlabel("Modulation frequency (kHz)")
axes[0,0].legend(fontsize=8,loc="upper right")
axes[0,0].set_ylabel("Optical FM gain (MHz/V)")
axes[1,0].set_ylabel("Optical FM phase (degrees)")
fig.suptitle("Intermediate EOM electrode  |  Optical frequency response to preamp drive",fontsize=15)
fig.savefig(folder / "optical_survey.png",dpi=170)
