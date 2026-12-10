"""Compare the moving optical image with the undriven fast-loop noise budget."""
import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
downloads = Path.home() / "Downloads"
sys.path.insert(0, str(out.parents[2] / "gain_scan"))
from free_running_comparison import frequency_noise


def save_rows(name, rows):
    with (out / name).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def section_tones(fm_hz, t_s, test_hz):
    # Absolute time preserves generator phase progression within each optical record.
    sections = np.array_split(np.arange(t_s.size), 16)
    centers = [t_s[s].mean() for s in sections]

    def fit(f_hz):
        p = []
        for s in sections:
            a = 2*np.pi*f_hz*t_s[s]
            x = np.column_stack((np.cos(a), np.sin(a), np.ones(len(s))))
            b = np.linalg.lstsq(x, fm_hz[s], rcond=None)[0]
            p.append(b[0] - 1j*b[1])
        return np.array(p)

    p = fit(test_hz)
    delta = np.polyfit(centers, np.unwrap(np.angle(p)), 1)[0] / (2*np.pi)
    p = fit(test_hz + delta)
    return (test_hz + delta, abs(p.mean()),
            np.sqrt(np.sum(abs(p-p.mean())**2) / (16*15)))


fig, (a, b) = plt.subplots(1, 2, figsize=(11.8, 4.2), layout="constrained")
lines = []
scope_rows = []
offload_budget = []
source_dir = Path("/media/levlabcukomen/USB321FD")
for nominal_khz, stamp, group, color in [(55, "015228_435586", (91, 92, 93), "#087c75"),
                                         (60, "012855_495156", (89, 90), "#9a702a"),
                                         (65, "015758_504112", (94, 95, 96, 97), "#963b69")]:
    pilot = nominal_khz * 1000
    image = 100000-pilot
    mon_noise = []
    drive_volts = []
    for rec in group:
        cpath = source_dir / f"ALL{rec:04d}"
        row = dict(record=f"ALL{rec:04d}",drive_kHz=nominal_khz)
        for ch in range(1,5):
            time_s, v = np.loadtxt(cpath / f"F{rec:04d}CH{ch}.CSV", delimiter=",",usecols=(3,4)).T
            # Fit both tones jointly; some records contain a half-integer number of cycles.
            th = 2*np.pi*time_s
            x = np.column_stack((np.cos(pilot*th), np.sin(pilot*th),
                                 np.cos(image*th), np.sin(image*th), np.ones(len(v)),time_s/np.ptp(time_s)))
            co = np.linalg.lstsq(x,v,rcond=None)[0]
            row[f"CH{ch}_drive_Vpk"] = np.hypot(*co[:2])
            row[f"CH{ch}_image_Vpk"] = np.hypot(*co[2:4])
            if ch == 1:
                drive_volts.append(row["CH1_drive_Vpk"])
            if ch == 4:
                sf, sp = signal.periodogram(v-x@co, 1/np.median(np.diff(time_s)), window="hann")
                side = (abs(sf-pilot)>=3500) & (abs(sf-pilot)<10000) & (abs(sf-image)>3000)
                mon_noise.extend(sp[side])
        scope_rows.append(row)
    path, = downloads.glob(f"*{stamp}.npz")
    with np.load(path) as r:
        z = r["i_adc_counts"].astype("complex64")
        z.imag = r["q_adc_counts"]
        fs = float(r["sample_rate_hz"])
    assert np.min(abs(z)) > 0
    fm = np.angle(z[1:]*z[:-1].conj()) * fs / (2*np.pi)
    y = signal.resample_poly(fm, 1, 32)[32:-32].astype(float)
    rate = fs / 32
    t = np.arange(len(y)) / rate
    f, p = signal.welch(y, rate, nperseg=32768)
    for kind, guess in [("direct", pilot), ("mirror",image+2.)]:
        fc, amp, err = section_tones(y, t, guess)
        lines.append(dict(stamp=stamp, drive_kHz=nominal_khz, line=kind, frequency_Hz=fc,
                          FM_kHz_peak=amp/1000, FM_complex_SEM_kHz=err/1000))
        side = (abs(f-fc)>400) & (abs(f-fc)<4500)
        mon_asd = np.sqrt(np.mean(mon_noise))
        # The separately measured MON and injection transfers to CH2 have similar magnitudes.
        # Estimate either direct or mirrored contribution with the loops still engaged.
        offload_budget.append(dict(drive_kHz=nominal_khz, optical_line=kind,
                                   nearby_MON_V_per_sqrtHz=mon_asd,
                                   MON_route_Hz_per_sqrtHz=mon_asd*amp/np.mean(drive_volts),
                                   optical_observed_Hz_per_sqrtHz=np.sqrt(np.mean(p[side]))))
    a.semilogy(f/1000, np.sqrt(p), color=color, alpha=.85, lw=.95, label=f"{nominal_khz} kHz drive")
save_rows("driven_lines.csv", lines)
save_rows("scope_fits.csv", scope_rows)
save_rows("offload_noise_scale.csv", offload_budget)

bands = [(30,45),(45,55),(55,65),(65,75),(75,100),(100,160),(160,300)]
rows = []
for name, stamp, color, style in [
    ("Free running", "235410_605645", "#484848", ":"),
    ("Freq. lock 1", "234521_965829", "#7d9381", "-"),
    ("Freq. lock 2", "234633_861003", "#547459", "--"),
    ("Hybrid, intermediate P (1)", "224012_264593", "#25629b", "-"),
    ("Hybrid, intermediate P (2)", "233556_076937", "#b65728", "-")]:
    path, = downloads.glob(f"*{stamp}.npz")
    f, fm, phase = frequency_noise(path)
    for lo, hi in bands:
        select = (f>=lo*1000) & (f<hi*1000)
        df = f[1]-f[0]
        rows.append(dict(mode=name, stamp=stamp, low_kHz=lo, high_kHz=hi,
                         phase_RMS_rad=np.sqrt(phase[select].sum()*df),
                         median_phase_mrad_per_sqrtHz=1000*np.sqrt(np.median(phase[select])),
                         frequency_RMS_kHz=np.sqrt(fm[select].sum()*df)/1000))
    edges=np.geomspace(25000,300000,95)
    power=np.histogram(f, edges, weights=phase.astype('float64'))[0]
    counts=np.histogram(f, edges)[0]
    b.loglog(np.sqrt(edges[:-1]*edges[1:])/1000, np.sqrt(power/counts)*1000,
             color=color, ls=style, lw=1.5, label=name)
save_rows("undriven_noise.csv",rows)
a.set(xlim=(32,68),ylim=(45,2200),xlabel="Fourier frequency (kHz)",ylabel="Beat frequency noise (Hz/√Hz)",
      title="Injecting at the compensation controller")
b.set(xlim=(25,300),xlabel="Fourier frequency (kHz)", ylabel="Beat phase noise (mrad/√Hz)",
      title="Undriven optical beat, separate acquisitions")
b.set_xticks([30,50,75,100,160,250],labels=["30","50","75","100","160","250"])
for ax in (a,b):
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(alpha=.2,which="major")
    ax.legend(fontsize=8,frameon=False)
fig.savefig(out/"drive_and_noise.png",dpi=170)
