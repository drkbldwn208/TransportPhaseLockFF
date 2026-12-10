"""Measure the attenuator and the command reaching the Matisse error input.

Run with the USB drive mounted, or pass a directory containing ALL0058–64.
CH1 and CH2 are opposite sides of the pad only in ALL0063–64. CH3 is mixer
voltage, CH4 is FALC MON. Frequency-domain ratios describe observed voltages.
"""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt


source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/media/levlabcukomen/USB321FD")
out = Path(__file__).resolve().parent
records = {}
channel_rows = []
band_rows = []
witness_rows = []
bands_kHz = [(10, 30), (40, 70), (80, 120), (40, 160), (200, 300), (350, 600)]

for number in range(58, 65):
    folder = source / f"ALL{number:04d}"
    channels = [np.loadtxt(folder / f"F{number:04d}CH{i}.CSV", usecols=(3, 4),
                           delimiter=",") for i in range(1, 5)]
    t_s = channels[0][:, 0]
    assert all(np.array_equal(c[:, 0], t_s) for c in channels)
    sample_rate_Hz = 1 / np.mean(np.diff(t_s))
    voltage = np.array([c[:, 1] for c in channels])
    records[number] = (t_s, voltage)

    for i, v in enumerate(voltage, 1):
        channel_rows.append(dict(capture=number, ch=i, mean_V=v.mean(), ac_rms_V=v.std(),
                                 min_V=v.min(), max_V=v.max(),
                                 smallest_observed_step_V=np.diff(np.unique(v)).min()))
    # A single 100 µs record resolves 10 kHz bins. Estimate a complex band
    # ratio using the weighted average cross-power divided by input power.
    hann = np.hanning(len(t_s))
    spectrum = np.fft.rfft(hann * (voltage - voltage.mean(axis=1, keepdims=True)))
    frequency_Hz = np.fft.rfftfreq(len(t_s), 1 / sample_rate_Hz)
    for low_kHz, high_kHz in bands_kHz:
        k = (frequency_Hz >= low_kHz * 1000 - 0.1) & (frequency_Hz <= high_kHz * 1000 + 0.1)
        for y, x in [(1, 2), (2, 4), (1, 4)]:
            xv = spectrum[x-1, k]
            yv = spectrum[y-1, k]
            gain = np.vdot(xv, yv) / np.vdot(xv, xv)
            rms_V = np.sqrt(2 * np.vdot(yv, yv).real / len(t_s) / np.sum(hann**2))
            band_rows.append(dict(capture=number, ch_out=y, ch_in=x, low_kHz=low_kHz,
                                  high_kHz=high_kHz, V_per_V=abs(gain), phase_deg=np.angle(gain, deg=True),
                                  output_band_rms_V=rms_V))
    if number in (63, 64):
        k = (frequency_Hz >= 9999) & (frequency_Hz <= 160001)
        x, y = spectrum[1, k], spectrum[0, k]
        pad_gain = np.vdot(x, y) / np.vdot(x, x)
        witness_rows.append(dict(capture=number, pad_V_per_V=abs(pad_gain),
                                 pad_dB=20*np.log10(abs(pad_gain)), phase_deg=np.angle(pad_gain, deg=True)))

pd.DataFrame(channel_rows).to_csv(out / "channel_levels.csv", index=False)
pd.DataFrame(band_rows).to_csv(out / "voltage_transfers.csv", index=False)
print(pd.DataFrame(witness_rows).to_string(index=False))

fig, ax = plt.subplots(3, 2, figsize=(12, 7.5), sharex=True, sharey="row", layout="constrained")
pad_scale = 0.031
for col, number in enumerate((63, 64)):
    t_s, voltage = records[number]
    t_us = (t_s - t_s[0])*1e6
    # ADC display resolution is 2 mV on CH1 / 80 mV on CH2. Filter only
    # for visibility here; tabulated spectral ratios use the raw samples.
    filt = butter(4, 700e3, fs=1/np.mean(np.diff(t_s)), output="sos")
    v = sosfiltfilt(filt, voltage, axis=1)
    ax[0, col].plot(t_us, v[2]*1e3, color="#286a8c", lw=1)
    ax[0, col].set_title(f"ALL{number:04d}", fontweight="bold")
    ax[1, col].plot(t_us, v[3], color="#855083", lw=1)
    ax[2, col].plot(t_us, v[0]*1e3, color="#23738b", lw=1.8, label="CH1 after pad")
    ax[2, col].plot(t_us, pad_scale*v[1]*1e3, color="#bb520d", lw=1, linestyle="--",
                    label="0.031 × CH2")
    for row in range(3):
        ax[row, col].grid(alpha=0.22)
    ax[2, col].set_xlabel("Time from record start (µs)")
ax[0, 0].set_ylabel("Mixer IF (mV)")
ax[1, 0].set_ylabel("FALC MON (V)")
ax[2, 0].set_ylabel("Offload command (mV)")
ax[2, 1].legend(loc="lower right", fontsize=8)
fig.suptitle("Mixer, EOM monitor and attenuated piezo command\nDisplay low-pass 700 kHz; traces retain their measured DC offsets")
fig.savefig(out / "offload_scope.png", dpi=155)
