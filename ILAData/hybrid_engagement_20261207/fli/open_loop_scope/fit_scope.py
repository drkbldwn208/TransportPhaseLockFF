"""Fit the FALC and beat-frequency response to a sine measured on CH2.

Run this script for the FLI 9 baseline in ALL0029–36. Each point is a complex
response to the actual generator tone. Optical phases assume beat above LO.
"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.signal import hilbert


def read_channel(directory, channel):
    path, = directory.glob(f'*CH{channel}.CSV')
    return np.loadtxt(path, usecols=(3, 4), delimiter=',').T


def phasor(time_s, signal, frequency_hz):
    """Hann-weighted sinusoid with an independent offset and slope for IF drift."""
    cycles = 2 * np.pi * frequency_hz * time_s
    design = np.column_stack((np.ones_like(time_s), time_s / np.ptp(time_s),
                              np.cos(cycles), np.sin(cycles)))
    weight = np.sqrt(np.hanning(len(time_s)))
    fit = np.linalg.lstsq(design * weight[:, None], signal * weight, rcond=None)[0]
    return fit[2] - 1j * fit[3]


def drive_frequency(time_s, volts):
    fs_hz = 1 / np.median(np.diff(time_s))
    windowed = (volts - np.mean(volts)) * np.hanning(len(volts))
    df_hz = fs_hz / len(volts)
    guess_hz = np.argmax(np.abs(np.fft.rfft(windowed))) * df_hz

    def residual(frequency_hz):
        angle = 2 * np.pi * frequency_hz * time_s
        design = np.column_stack((np.ones_like(time_s), np.cos(angle), np.sin(angle)))
        fit = np.linalg.lstsq(design, volts, rcond=None)[0]
        return np.mean((volts - design @ fit)**2)

    return minimize_scalar(residual, method='bounded',
                           bounds=(guess_hz - df_hz/2, guess_hz + df_hz/2)).x


def fit_record(directory):
    time_s, drive_v = read_channel(directory, 2)
    mixer_t, mixer_v = read_channel(directory, 3)
    monitor_t, monitor_v = read_channel(directory, 4)
    np.testing.assert_array_equal(time_s, mixer_t)
    np.testing.assert_array_equal(time_s, monitor_t)
    time_s -= np.mean(time_s)
    drive_hz = drive_frequency(time_s, drive_v)
    signal = hilbert(mixer_v - np.mean(mixer_v))
    optical_rad = np.unwrap(np.angle(signal))
    # Remove finite-record Hilbert transients. A simultaneous CH2 reference
    # makes the response phase independent of the external trigger position.
    trim = len(time_s) // 10
    use = slice(trim, -trim)
    t = time_s[use]
    phi = phasor(t, optical_rad[use], drive_hz)
    drive = phasor(t, drive_v[use], drive_hz)
    monitor = phasor(t, monitor_v[use], drive_hz)
    # Neighboring positive-frequency bins provide a local scale for ambient
    # phase fluctuations. This is not a confidence interval for the fit.
    bin_hz = 1 / (len(t) * np.median(np.diff(t)))
    nearby = [phasor(t, optical_rad[use], drive_hz + k*bin_hz)
              for k in (-4, -3, -2, 2, 3, 4)]
    # d(phi)/dt / (2 pi) in Hz: multiply a radian phasor by j*f in Hz.
    h_elec = monitor / drive
    h_opt = phi / drive
    k_eom = 1j * drive_hz * phi / monitor
    result = dict(record=directory.name, drive_hz=drive_hz, drive_v_peak=abs(drive),
                  monitor_v_peak=abs(monitor), if_hz=np.polyfit(t, optical_rad[use], 1)[0]/(2*np.pi),
                  if_median_v_peak=np.median(np.abs(signal[use])),
                  if_min_v_peak=np.min(np.abs(signal[use])), optical_tone_rad_peak=abs(phi),
                  local_background_rad_peak_rms=np.sqrt(np.mean(np.abs(nearby)**2)))
    for name, value in [('mon_per_drive_v_v', h_elec), ('optical_per_drive_rad_v', h_opt),
                        ('optical_frequency_per_mon_hz_v', k_eom)]:
        result[name] = abs(value)
        result[name+'_phase_deg'] = np.angle(value, deg=True)
    return result


def plot(rows, path):
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.4), sharex=True, layout='constrained')
    spec = [('mon_per_drive_v_v', 'MON / drive (V/V)'),
            ('optical_per_drive_rad_v', 'Optical phase / drive (rad/V)'),
            ('mon_per_drive_v_v_phase_deg', 'MON phase relative to inversion (deg)'),
            ('optical_per_drive_rad_v_phase_deg', 'Optical phase relative to drive (deg)')]
    for ax, (key, label) in zip(axes.flat, spec):
        for row in rows:
            y = row[key]
            if key == 'mon_per_drive_v_v_phase_deg':
                y = (y % 360) - 180
            ax.scatter(row['drive_hz']/1e3, y, s=37, color='#12647a', zorder=3)
        ax.set_ylabel(label)
        ax.grid(alpha=.21)
        ax.spines[['top','right']].set_visible(False)
    for row in rows:
        ax = axes[0,1]
        ax.scatter(row['drive_hz']/1e3,row['local_background_rad_peak_rms']/row['drive_v_peak'],
                   marker='_', s=110, color='#ac582f')
    axes[0,1].plot([], [], marker='o', ls='', color='#12647a', label='Driven bin')
    axes[0,1].plot([], [], marker='_', ls='', color='#ac582f', label='Nearby background RMS')
    axes[0,1].axhline(1/.19,ls=':', color='0.4', label='Unity if detector = 0.19 V/rad')
    axes[0,1].legend(fontsize=8, frameon=False)
    axes[0,0].set_title('FALC electrical response')
    axes[0,1].set_title('Optical response, assuming beat above LO')
    axes[1,1].set_ylim(-180, 180)
    for ax in axes[1]:
        ax.set_xlabel('Measured drive frequency (kHz)')
    fig.suptitle('FLI 9 only  ·  each dot is one 100 µs scope capture')
    fig.savefig(path, dpi=170)
    plt.close(fig)


if __name__ == '__main__':
    out = Path(__file__).resolve().parent
    rows = [fit_record(Path.home()/'Downloads'/f'ALL{n:04d}') for n in range(29, 37)]
    with (out/'fli9_baseline.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    plot(rows, out/'fli9_baseline.png')
