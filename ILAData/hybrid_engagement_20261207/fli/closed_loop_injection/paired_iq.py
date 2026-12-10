"""Measure coherent optical phase modulation from unsynchronized I/Q at the scope drive frequencies."""
import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

out = Path(__file__).resolve().parent
downloads = Path.home() / "Downloads"
# UTC capture times identify the records even if the browser kept a temporary name.
settings = {"23:35:56": (60e3, None), "23:37:47": (60e3, 2.92e-3),
            "23:52:39": (60e3, 8.96e-3), "23:55:02": (125e3, 9.06e-3),
            "23:56:38": (225e3, 9.09e-3)}
scale_v = 0.184  # Approximate loaded mixer IF peak for a full fringe.


def lockin(t, values, freq):
    angle = 2*np.pi*freq*t
    x = np.column_stack([np.cos(angle), np.sin(angle), np.ones(len(t))])
    coeff = np.linalg.lstsq(x, values, rcond=None)[0]
    return coeff[0] - 1j*coeff[1]


def mean_and_scatter(phasors):
    mean = phasors.mean(axis=0)
    # Complex SEM measures repeatability of both quadratures over 16 blocks.
    sem = np.sqrt(np.sum(abs(phasors-mean)**2, axis=0)/(len(phasors)*(len(phasors)-1)))
    return mean, sem


paths = list(downloads.glob("intermdiate p gain*20261207*.npz"))
for name in ["Unconfirmed 235322.crdownload", "Unconfirmed 671395.crdownload"]:
    if (downloads/name).exists():
        paths.append(downloads/name)
rows = {}
for path in paths:
    with np.load(path, allow_pickle=False) as d:
        metadata = json.loads(str(d["metadata_json"]))
        utc = metadata["capture_start_utc"][11:19]
        if utc not in settings or utc in rows:
            continue
        assert not metadata["settings_changed"]
        z = d["i_adc_counts"].astype("complex64")
        z.imag = d["q_adc_counts"]
        fs_hz = float(d["sample_rate_hz"])
    f_hz, drive_v = settings[utc]
    unit = z / abs(z)
    unit *= np.exp(-1j*np.angle(unit.mean(dtype="complex128")))
    # Phase increments include completed windings. The receiver sign can be conjugated
    # by Nyquist folding; the amplitudes reported below are invariant under this.
    fm_hz = np.angle(z[1:]*z[:-1].conj())*fs_hz/(2*np.pi)
    fields = np.column_stack([fm_hz, scale_v*unit.imag[:-1], scale_v*unit.real[:-1]])
    ds = 32
    y = signal.resample_poly(fields, 1, ds, axis=0)[32:-32].astype(float)
    t = np.arange(len(y)) / (fs_hz/ds)
    block = len(t)//16
    phasors = []
    for j in range(16):
        s = slice(j*block,(j+1)*block)
        phasors.append(lockin(t[s],y[s],f_hz))
    mean, sem = mean_and_scatter(np.asarray(phasors))
    hz_per_rad = f_hz*np.sinc(f_hz/fs_hz)
    rows[utc] = dict(time_UTC=utc, file=path.name, frequency_Hz=f_hz,
                     drive_mV_peak=drive_v*1000 if drive_v else None,
                     phase_rad_peak=abs(mean[0])/hz_per_rad, phase_rad_complex_SEM=sem[0]/hz_per_rad,
                     deviation_kHz_peak=abs(mean[0])/1000, virtual_mixer_mV_peak=1000*abs(mean[1]),
                     mixer_mV_complex_SEM=1000*sem[1], H_abs=abs(mean[1])/drive_v if drive_v else None,
                     H_complex_SEM=sem[1]/drive_v if drive_v else None)

assert set(rows)==set(settings), "An expected capture is missing."
ordered = [rows[t] for t in settings]
with (out/"paired_iq_tones.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=ordered[0])
    writer.writeheader()
    writer.writerows(ordered)
for row in ordered:
    print(row)

fig, ax = plt.subplots(1,2,figsize=(9,3.8),layout="constrained")
labels = ["60 kHz\npre", "60 kHz\n2.9 mV", "60 kHz\n9 mV", "125 kHz\n9 mV", "225 kHz\n9 mV"]
ax[0].errorbar(range(5), [r["phase_rad_peak"] for r in ordered],
               yerr=[r["phase_rad_complex_SEM"] for r in ordered], fmt="o",color="#22737c",capsize=4)
ax[0].set(xticks=range(5),xticklabels=labels, ylabel="Optical phase modulation (rad peak)",
          title="Long I/Q captures")
ax[1].errorbar(range(4), [r["H_abs"] for r in ordered[1:]],
               yerr=[r["H_complex_SEM"] for r in ordered[1:]],fmt="o",color="#22737c",capsize=4)
ax[1].axhline(1,color="#934d30",ls="--",lw=1)
ax[1].set(xticks=range(4),xticklabels=labels[1:],ylabel="Reconstructed mixer / drive (V/V)",
          title="Assumed quadrature slope of 0.184 V/rad")
for a in ax:
    a.set_ylim(bottom=0)
    a.spines[["top","right"]].set_visible(False)
    a.grid(axis="y",alpha=.2)
fig.savefig(out/"paired_iq_tones.png",dpi=160)
