"""Measure the signed optical loop response to a 60 kHz tone at FALC minus."""
import csv
import json
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal, stats

out = Path(__file__).resolve().parent
source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/media/levlabcukomen/USB321FD")
downloads = Path.home() / "Downloads"
drive_hz = 60_000.
record_numbers = list(range(99, 105))


def phasor(t_s, values):
    a = 2*np.pi*drive_hz*t_s
    x = np.column_stack((np.cos(a), np.sin(a), np.ones(len(a)), (t_s-t_s.mean())/np.ptp(t_s)))
    coeff = np.linalg.lstsq(x, values, rcond=None)[0]
    return coeff[0] - 1j*coeff[1]


def write_rows(name, rows):
    with (out/name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def ratios(phasors):
    d, m, u = np.asarray(phasors).T  # CH1 drive, CH3 mixer, CH4 MON
    weights = d.conj() / np.vdot(d, d).real
    t = weights @ m
    s = 1-t
    c = -(weights @ u)/s
    return np.array([s, t, t/s, c, (t/s)/c])


names = ["S", "T", "L", "FALC_electrical", "effective_plant"]
ph = []
trace_rows = []
for n in record_numbers:
    channels = [np.loadtxt(source/f"ALL{n:04d}"/f"F{n:04d}CH{c}.CSV",
                           delimiter=",", usecols=(3,4)) for c in (1,3,4)]
    time_s = channels[0][:,0]
    assert all(np.array_equal(time_s, ch[:,0]) for ch in channels)
    a = phasor(time_s, np.column_stack([ch[:,1] for ch in channels]))
    ph.append(a)
    row = {"scope_record": n, "sample_rate_Hz": 1 / np.median(np.diff(time_s)),
           "duration_ms": 1e3*len(time_s)*np.median(np.diff(time_s))}
    row.update({f"{ch}_peak_mV": abs(k)*1000 for ch,k in zip(["CH1","CH3","CH4"],a)})
    for name,k in zip(names, ratios([a])):
        row[name+"_magnitude"] = abs(k)
        row[name+"_deg"] = np.angle(k, deg=True)
    trace_rows.append(row)
write_rows("scope_points.csv", trace_rows)
ph = np.array(ph)
overall = ratios(ph)
strong = ratios(ph[1:])
s,t,l,c,p = overall
# Small-sample repeatability intervals, omitting one complete scope shot at a time.
jk = np.array([ratios(np.delete(ph,i,axis=0)) for i in range(len(ph))])
transfer_rows = []
for k, name in enumerate(names):
    value = overall[k]
    row = dict(transfer=name,real=value.real,imag=value.imag)
    for key,x,z in [("magnitude",abs(value),abs(jk[:,k])),
                    ("angle_deg",np.angle(value,deg=True),np.angle(jk[:,k]/value,deg=True))]:
        se = np.sqrt((len(ph)-1)/len(ph) * np.sum((z-z.mean())**2))
        half = stats.t.ppf(.975,len(ph)-1)*se
        row.update({key:x, key+"_95_low":x-half, key+"_95_high":x+half})
    transfer_rows.append(row)
write_rows("transfers.csv", transfer_rows)
# Pair like amplitudes. Optical records and scopes have no established common time origin.
drive_v = np.mean(abs(ph[1:,0]))
mon_v = drive_v * abs(strong[0]*strong[3])
optical = []
for path in sorted(downloads.glob("*60 khz mod on falc inv*20261208*.npz")):
    with np.load(path) as record:
        fs = float(record["sample_rate_hz"])
        z = record["i_adc_counts"].astype("complex64")
        z.imag = record["q_adc_counts"]
        meta = json.loads(str(record["metadata_json"]))
    assert not meta["settings_changed"] and np.min(abs(z)) > 0
    phase_step = np.angle(z[1:]*z[:-1].conj())
    fm_hz = phase_step * fs/(2*np.pi)
    unit = z / abs(z)
    preferred = np.angle(np.mean(unit, dtype="complex128"))
    unit *= np.exp(-1j*preferred)
    # Model a mixer with the zero crossing at the preferred phase and a measured 184 mV fringe peak.
    fields = np.column_stack((fm_hz, 0.184*unit.imag[:-1]))
    ds = round(fs / 1_920_000)
    y = signal.resample_poly(fields, 1, ds, axis=0)[32:-32]
    times = np.arange(len(y))*ds/fs
    sections = np.array_split(np.arange(len(y)),16)
    pts = np.array([phasor(times[i], y[i]) for i in sections])
    mean = pts.mean(axis=0)
    sem = np.sqrt(np.sum(abs(pts-mean)**2,axis=0)/(len(pts)*(len(pts)-1)))
    fm_peak, mixer_peak = abs(mean)
    phase_peak = fm_peak / (drive_hz * np.sinc(drive_hz/fs))
    # Compare dwell on the native phase stream; the faster D2 record has more
    # receiver bandwidth than the D5 records. All captures have the pilot on.
    edges = np.flatnonzero(np.diff(np.r_[False,unit.real>0,False]))
    longest_s = (edges[1::2] - edges[::2]).max()/fs
    optical.append(dict(start_UTC=meta["capture_start_utc"], archive=path.name,
                        rate_MSps=fs/1e6, duration_ms=1000*len(z)/fs,
                        FM_kHz_peak=fm_peak/1e3, FM_complex_SEM_kHz=sem[0]/1e3,
                        phase_rad_peak=phase_peak, projected_mixer_mV_peak=mixer_peak*1e3,
                        projected_T=mixer_peak/drive_v, projected_T_SEM=sem[1]/drive_v,
                        projected_slope_V_per_rad=mixer_peak/phase_peak,
                        effective_FM_MHz_per_MON_V=fm_peak/mon_v/1e6,
                        coherent_power_fraction=abs(z.mean(dtype="complex128"))**2/np.mean(abs(z)**2,dtype=float),
                        longest_within_quadrature_us=1e6*longest_s))
assert len(optical)==3
write_rows("iq_points.csv", optical)

fig, (ax,bx) = plt.subplots(1,2,figsize=(10.8,4.25),layout="constrained")
theta=np.linspace(0,2*np.pi,361)
ax.plot(-1+np.cos(theta),np.sin(theta),color=".57",ls="--",lw=1,label="Boundary for |S| = 1")
individual = np.array([ratios([a])[2] for a in ph])
ax.scatter(individual.real,individual.imag,facecolors="white",edgecolors="#657384",s=38,label="Individual scope records")
ax.plot([0,l.real],[0,l.imag],color="#176b72",lw=2)
ax.plot([-1,l.real],[0,l.imag],color="#a86c32",lw=2,label="Distance = |1 + L|")
ax.plot(l.real,l.imag,"o",color="#176b72",label="Pooled loop gain L")
ax.plot(-1,0,"x",color="#a86c32",ms=8)
ax.axhline(0,color=".8",lw=.6)
ax.axvline(0,color=".8",lw=.6)
ax.set(xlabel="Real loop gain",ylabel="Imaginary loop gain",title="Measured return at 60 kHz",aspect="equal",xlim=(-2.1,.3),ylim=(-1.35,1.15))
ax.legend(fontsize=8,frameon=False,loc="upper left")
xs=np.arange(3)
bx.errorbar(xs,[v["FM_kHz_peak"] for v in optical],[v["FM_complex_SEM_kHz"] for v in optical],
            color="#176b72",capsize=4,fmt="o",label="Measured optical FM")
bx.axhline(.93e3*mon_v,color="#98483a",ls="--",label="If 0.93 MHz/V applied per MON volt")
bx.set(xticks=xs,xticklabels=["02:24:08\nD2","02:29:47\nD5","02:30:04\nD5"],xlabel="I/Q record (UTC)",
       ylabel="Frequency deviation (kHz peak)",title="Optical response to 40 mVpp injection",ylim=(0,26),xlim=(-.45,2.45))
bx.legend(fontsize=8,frameon=False,loc="lower center")
bx.grid(axis="y",alpha=.2)
for a in (ax,bx):
    a.spines[["top","right"]].set_visible(False)
fig.savefig(out/"return_and_optical_response.png",dpi=165)
