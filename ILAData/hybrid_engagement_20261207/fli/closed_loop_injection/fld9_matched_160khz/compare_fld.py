"""Compare undriven mixer-lock phase noise and a 207.25 kHz oscillation on the scope."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import signal

out = Path(__file__).resolve().parent
stamps = ["024401_956011", "030337_299967", "030344_883458", "031014_552846"]
colors = ["#293e50", "#138274", "#6873ac", "#c05b2d"]
tone_hz = 207250
bands = [(1,10), (10,30), (30,50), (50,160), (160,300), (206.25,208.25)]
band_rows, scope_rows = [], []
fig, (ax, zoom) = plt.subplots(1, 2, figsize=(11.6,4.4), layout="constrained",
                               gridspec_kw={"width_ratios":[1.6,1]})
for stamp, color in zip(stamps, colors):
    path, = (Path.home() / "Downloads").glob(f"*{stamp}.npz")
    with np.load(path) as record:
        z = record["i_adc_counts"].astype("complex128")
        z.imag = record["q_adc_counts"]
        fs_hz = float(record["sample_rate_hz"])
    # Phase increments retain windings; divide by the discrete difference response for phase PSD.
    phase_step = np.angle(z[1:]*z[:-1].conj())
    f_hz, psd_step = signal.welch(phase_step, fs_hz, nperseg=65536)
    f_hz = f_hz[1:]
    psd = psd_step[1:]/(2*np.sin(np.pi*f_hz/fs_hz))**2
    df_hz = f_hz[1]-f_hz[0]
    center_rad = np.angle(np.mean(z/abs(z)))
    wrapped = np.angle(z*np.exp(-1j*center_rad))
    phase = np.unwrap(wrapped)
    turns = phase/(2*np.pi)
    centers = np.rint(turns)
    visits = centers[abs(turns-centers)<0.1]
    crossings = int(np.abs(np.diff(visits)).sum())
    row = dict(stamp=stamp, duration_s=len(z)/fs_hz, coherent_fraction=abs(z.mean())**2/np.mean(abs(z)**2),
               completed_windings=crossings, mean_amplitude_adc=abs(z).mean())
    for tol, key in [(0.5,"0p5"), (np.pi/2,"pi_over_2")]:
        edges = np.flatnonzero(np.diff(np.r_[False, abs(wrapped)<tol, False]))
        row["longest_"+key+"_us"] = np.max(edges[1::2]-edges[::2])*1e6/fs_hz
    for low, high in bands:
        mask = (f_hz >= low*1e3) & (f_hz < high*1e3)
        row[f"phase_rms_{low}_{high}_khz_rad"] = np.sqrt(psd[mask].sum()*df_hz)
    band_rows.append(row)
    label = ("FLI 9" if stamp.startswith("02") else "+ FLD 9") + "   " + ":".join([stamp[:2],stamp[2:4],stamp[4:6]])
    # Log-bin the overview only. The narrow-line panel keeps native Fourier resolution.
    edges = np.geomspace(1e3, 600e3, 215)
    ids = np.digitize(f_hz,edges)-1
    keep = (ids>=0)&(ids<len(edges)-1)
    n = np.bincount(ids[keep],minlength=len(edges)-1)
    density = np.bincount(ids[keep],weights=psd[keep],minlength=len(edges)-1)
    ax.semilogx(np.sqrt(edges[1:]*edges[:-1])[n>0]/1000,10*np.log10(density[n>0]/n[n>0]),
                lw=1.5,color=color,label=label)
    select = (f_hz>=198e3)&(f_hz<=216e3)
    zoom.plot(f_hz[select]/1000,10*np.log10(psd[select]),color=color,lw=1.4)
ax.set(xlabel="Fourier frequency (kHz)",ylabel="Phase PSD (dB re 1 rad²/Hz)", xlim=(1,600),
       title="Phase noise in the four undriven I/Q records")
zoom.set(xlabel="Fourier frequency (kHz)",xlim=(198,216),title="The 207 kHz oscillation", ylabel="Phase PSD (dB re 1 rad²/Hz)")
for a in (ax,zoom):
    a.grid(alpha=.2)
    a.spines[["right","top"]].set_visible(False)
ax.legend(frameon=False,fontsize=8)
fig.savefig(out/"phase_spectra.png",dpi=175)
pd.DataFrame(band_rows).to_csv(out/"iq_summary.csv",index=False)

fig, axs = plt.subplots(4,1,figsize=(9.4,6.5),sharex=True,layout="constrained")
for number in range(108,113):
    path = Path("/media/levlabcukomen/USB321FD")/f"ALL{number:04}"
    volts = []
    for chan in range(1,5):
        tv = np.loadtxt(path/f"F{number:04}CH{chan}.CSV", delimiter=",", usecols=(3,4))
        volts.append(tv[:,1])
    t_s = tv[:,0]
    # Fit the known I/Q frequency independently in each asynchronous scope record.
    angle = 2*np.pi*tone_hz*t_s
    basis = np.column_stack([np.ones(len(t_s)),t_s/np.ptp(t_s),np.cos(angle),np.sin(angle)])
    coeff = np.linalg.lstsq(basis, np.array(volts).T, rcond=None)[0]
    phasor = coeff[2]-1j*coeff[3]
    row = {"record":number, "duration_us":1e6*(t_s[-1]-t_s[0]+np.median(np.diff(t_s)))}
    row.update({f"ch{k+1}_tone_mv_peak":1000*abs(v) for k,v in enumerate(phasor)})
    ratio = phasor[3]/(phasor[2]-phasor[0])
    row.update(monitor_gain_v_per_v=abs(ratio),monitor_phase_deg=np.angle(ratio,deg=True))
    scope_rows.append(row)
    if number >= 109:
        a = axs[number-109]
        a.plot(t_s*1e6,volts[3],color="#ad6433",lw=1,label="CH4  FALC MON")
        a.plot(t_s*1e6,volts[2],color="#116b84",lw=1,label="CH3  mixer IF")
        a.axhline(0,color="#333",lw=.5)
        a.text(.012,.93,f"ALL{number:04}",transform=a.transAxes,va="top",fontsize=9,
               bbox=dict(facecolor="white",alpha=.8,edgecolor="none",pad=1))
        a.set(ylabel="Voltage (V)",ylim=(-.62,.67))
        a.grid(alpha=.14)
        a.spines[["right","top"]].set_visible(False)
axs[0].legend(loc="upper right",ncol=2,frameon=False,fontsize=8)
axs[0].set_title("Mixer and FALC MON during four 100 µs acquisitions")
axs[-1].set(xlabel="Time relative to scope trigger (µs)",xlim=(-50,50))
fig.savefig(out/"scope_mixer_mon.png",dpi=170)
pd.DataFrame(scope_rows).to_csv(out/"scope_207khz.csv",index=False)
