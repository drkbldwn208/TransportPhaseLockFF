"""Compare optical beat-frequency response per volt at CH1 on both amplifier chains."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.signal import hilbert, windows

out = Path(__file__).resolve().parent
root = Path(sys.argv[1]) if len(sys.argv)>1 else Path("/media/levlabcukomen/0123-4567")
sirah = pd.read_csv(out.parent/"sirah_direct"/"sirah_scope_transfer.csv")
sirah["path"] = "Sirah"
rows = []

def tone(t_s, y, f_hz):
    # Trim Hilbert endpoints. Include slow drift and taper the remaining record as for Sirah.
    keep = abs(t_s-t_s.mean()) < .47*(np.ptp(t_s)+np.median(np.diff(t_s)))
    t = t_s[keep]
    w = np.sqrt(windows.tukey(len(t), .15))
    basis = np.column_stack((np.ones_like(t), (t-t.mean())/np.ptp(t),
                             np.cos(2*np.pi*f_hz*t), np.sin(2*np.pi*f_hz*t)))
    fit = np.linalg.lstsq(basis*w[:,None], y[keep]*w, rcond=None)[0]
    return fit[2]-1j*fit[3]

for n in range(9):
    folder = root/f"ALL{n:04d}"
    def read(ch):
        return np.loadtxt(folder/f"F{n:04d}CH{ch}.CSV", delimiter=",", usecols=(3,4)).T
    t_s, drive_v = read(1)
    t_if_s, if_v = read(3)
    np.testing.assert_array_equal(t_s,t_if_s)
    fs_hz = 1/np.median(np.diff(t_s))
    fft_f = np.fft.rfftfreq(len(t_s), 1/fs_hz)
    peak = fft_f[np.argmax(abs(np.fft.rfft((drive_v-drive_v.mean())*np.hanning(len(t_s)))))]
    f_hz = min((60000,200000), key=lambda f: abs(f-peak))
    assert abs(peak-f_hz)<1000
    iq = hilbert(if_v-if_v.mean())
    # LO below beat. Complex phase increments are referenced to the sample midpoints.
    beat_hz = fs_hz*np.angle(iq[1:]*iq[:-1].conj())/(2*np.pi)
    drive = tone(t_s, drive_v, f_hz)
    fm_hz = tone((t_s[:-1]+t_s[1:])/2, beat_hz, f_hz) / np.sinc(f_hz/fs_hz)
    h = fm_hz/drive
    rows.append(dict(path="Custom intermediate", record=n, drive_hz=f_hz, drive_vpp=2*abs(drive),
                     if_mean_hz=beat_hz[75:-75].mean(), gain_hz_v=abs(h), fm_phase_deg=np.angle(h,deg=True),
                     real_hz_v=h.real, imag_hz_v=h.imag))
custom = pd.DataFrame(rows)
all_points = pd.concat([sirah[custom.columns], custom], ignore_index=True)
all_points.to_csv(out/"per_capture.csv",index=False)
summary = []
for (path, freq), group in all_points.groupby(["path","drive_hz"]):
    hs = group.real_hz_v.to_numpy()+1j*group.imag_hz_v.to_numpy()
    mean = hs.mean()
    rotated = hs*np.exp(-1j*np.angle(mean))
    sign = -1 if path=="Sirah" else 1
    summary.append(dict(path=path, drive_hz=freq, records=len(hs), ch1_mvpp=1000*group.drive_vpp.mean(),
                        magnitude_mhz_v=abs(mean)/1e6,
                        magnitude_sem_mhz_v=rotated.real.std(ddof=1)/np.sqrt(len(hs))/1e6,
                        phase_deg=np.angle(mean,deg=True), lag_after_sign_deg=-np.angle(sign*mean,deg=True),
                        phase_sem_deg=np.rad2deg(rotated.imag.std(ddof=1)/abs(mean)/np.sqrt(len(hs)))))
summary = pd.DataFrame(summary)
summary.to_csv(out/"amplifier_comparison.csv",index=False)
print(summary.round(2).to_string(index=False))
fig,axes=plt.subplots(1,2,figsize=(9.7,4.3),layout="constrained")
for path,label,color,offset in [("Sirah","Sirah, X-box 50.6","#4e5972",-.11),
                                ("Custom intermediate","Custom, intermediate only","#087b70",.11)]:
    m=summary[summary.path==path].sort_values("drive_hz")
    for j, freq in enumerate([60000,200000]):
        g=all_points[(all_points.path==path)&(all_points.drive_hz==freq)]
        lag=-np.angle(((-1 if path=="Sirah" else 1)*(g.real_hz_v+1j*g.imag_hz_v)),deg=True)
        for ax,vals in zip(axes,(g.gain_hz_v/1e6, lag)):
            ax.scatter(j+offset+np.linspace(-.03,.03,len(vals)),vals,s=15,color=color,alpha=.38)
    for ax,key,se in zip(axes,("magnitude_mhz_v","lag_after_sign_deg"),("magnitude_sem_mhz_v","phase_sem_deg")):
        ax.errorbar(np.arange(2)+offset,m[key],yerr=m[se],marker="_",ms=16,mew=2,capsize=3,lw=1.2,ls="none",
                    color=color,label=label)
axes[0].set(ylabel="Optical frequency modulation (MHz/V at CH1)",title="Tuning per volt at the drive input")
axes[1].set(ylabel="Frequency-response lag (degrees)",title="Lag after accounting for tuning sign")
for ax in axes:
    ax.set(xticks=[0,1],xticklabels=["60 kHz","200 kHz"],xlim=(-.4,1.4),xlabel="Drive frequency")
    ax.spines[["right","top"]].set_visible(False); ax.grid(axis="y",alpha=.18)
axes[0].legend(frameon=False,fontsize=9,loc="best")
fig.savefig(out/"amplifier_comparison.png",dpi=160)
