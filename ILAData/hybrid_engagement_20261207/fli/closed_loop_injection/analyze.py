"""Fit the optical injection and electrical paths in Tek captures ALL0067–81."""
import csv
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy import optimize, signal

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/media/levlabcukomen/USB321FD")
out = Path(__file__).resolve().parent


def phasors(t_s, volts, f_hz):
    angle = 2*np.pi*f_hz*t_s
    basis = np.column_stack([np.cos(angle), np.sin(angle), np.ones(len(angle)), t_s/np.ptp(t_s)])
    coeff = np.linalg.lstsq(basis, volts, rcond=None)[0]
    return coeff[0] - 1j*coeff[1]


def write_table(name, rows):
    with (out/name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


captures, table, electrical, summaries = {}, [], [], []
for n in range(67, 82):
    folder = root/f"ALL{n:04d}"
    channels = [np.loadtxt(folder/f"F{n:04d}CH{ch}.CSV", delimiter=",", usecols=(3,4))
                for ch in range(1,5)]
    t = channels[0][:,0]
    assert all(np.array_equal(t, ch[:,0]) for ch in channels)
    v = np.column_stack([ch[:,1] for ch in channels])
    fs = 1/np.median(np.diff(t))
    assert len(t)==2500 and np.isclose(fs,5e6)
    freq_bin = fs/len(t)
    f0 = np.argmax(abs(np.fft.rfft(v[:,0]-v[:,0].mean())))*freq_bin
    fit = optimize.minimize_scalar(lambda f: -abs(phasors(t, v[:,0], f))**2,
                                   bounds=(f0-freq_bin, f0+freq_bin), method="bounded")
    # The generator is set in whole kilohertz. Fix the frequency across repeats.
    f_hz = round(fit.x/1000)*1000
    a = phasors(t,v,f_hz)
    neighbors = np.r_[np.arange(-12,0), np.arange(1,13)] * freq_bin
    local_m = np.array([phasors(t,v[:,2],f_hz+delta) for delta in neighbors])
    captures[n] = (a, local_m, v)
    row = dict(record=n, fit_Hz=fit.x, frequency_Hz=f_hz)
    for k in range(4):
        row[f"ch{k+1}_mV_peak"]=1000*abs(a[k])
        row[f"ch{k+1}_relative_deg"]=np.angle(a[k]/a[0],deg=True)
    table.append(row)
write_table("capture_phasors.csv",table)

# For fixed settings the least-squares phasor ratio weights by drive power.
# Neighbor bins, phase-aligned by the same drive, estimate local background.
groups = {"60 kHz · 2.9 mV":range(67,77), "60 kHz · 9 mV":[77,78],
          "60 kHz · pooled":range(67,79), "125 kHz · 9 mV":[79,80], "225 kHz · 9 mV":[81]}
for label, rows in groups.items():
    a = np.array([captures[n][0] for n in rows])
    noise = np.array([captures[n][1] for n in rows])
    d, m = a[:,0], a[:,2]
    weight = d.conj()/sum(abs(d)**2)
    h = weight@m
    null = abs(weight@noise)
    summaries.append(dict(group=label, count=len(d), H_real=h.real, H_imag=h.imag,
                          H_abs=abs(h), residual_abs=abs(1-h), local_null_RMS=np.sqrt(np.mean(null**2)),
                          local_null_p95=np.percentile(null,95),
                          larger_neighbor_bins=np.count_nonzero(null>=abs(h))))
write_table("optical_response.csv",summaries)

# Pooled cross-spectral ratios in volts/volt. CH3 and CH1 enter with opposite signs.
# Each 250 µs Hann window has 4 kHz FFT bins. Avoid joining discontinuous scope records.
for n, (_, _, v) in captures.items():
    d, offload, m, command = v.T
    series = [m-d, command, offload]
    powers = np.empty((3,3,626),complex)
    for i in range(3):
        for j in range(3):
            freq, powers[i,j] = signal.csd(series[i], series[j], fs=fs, nperseg=1250)
    if n==67:
        total = np.zeros_like(powers)
    total += powers
for k, f in enumerate(freq):
    if f<=0 or f>500e3:
        continue
    row=dict(frequency_Hz=f)
    for x,y,label in [(0,1,"ch4_diff"),(1,2,"ch2_ch4")]:
        h=total[x,y,k]/total[x,x,k]
        row[label+"_V_V"]=abs(h)
        row[label+"_phase_deg"]=np.angle(h,deg=True)
        row[label+"_coherence"]=abs(total[x,y,k])**2/(total[x,x,k]*total[y,y,k]).real
    electrical.append(row)
write_table("electrical_transfers.csv",electrical)

fig, ax = plt.subplots(1,2,figsize=(10,4.3),layout="constrained")
y = np.arange(len(summaries))
ax[0].barh(y,[s["H_abs"] for s in summaries],height=.5,color="#287784",label="At injected frequency")
ax[0].scatter([s["local_null_p95"] for s in summaries],y,color="#a24826",marker="|",s=220,
              label="95th percentile of nearby bins")
ax[0].set(yticks=y,yticklabels=groups, xlabel="Mixer / injected voltage (V/V)",
          title="Optical response compared with local noise")
ax[0].invert_yaxis()
ax[0].legend(fontsize=8,frameon=False)
f=np.array([r["frequency_Hz"] for r in electrical])/1000
phase=[r["ch4_diff_phase_deg"] for r in electrical]
offload_phase=[np.rad2deg(np.angle(-np.exp(1j*np.deg2rad(r["ch2_ch4_phase_deg"])))) for r in electrical]
ax[1].semilogx(f,phase,color="#235e81",label="CH4 relative to CH3 − CH1")
ax[1].semilogx(f,offload_phase,color="#96743b",label="CH2 relative to inverted CH4")
ax[1].set(xlim=(8,400),ylim=(-85,10),xlabel="Frequency (kHz)",ylabel="Electrical phase (degrees)",
          title="Electrical response during feedback")
ax[1].legend(fontsize=8,frameon=False)
for a in ax:
    a.grid(axis="x",alpha=.18)
    a.spines[["top","right"]].set_visible(False)
fig.savefig(out/"closed_loop_injection.png",dpi=160)
for row in summaries:
    print(row)
