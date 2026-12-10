"""Measure drive voltage → optical beat frequency on the custom intermediate EOM path.

Usage: python tekscope_transfer.py [/path/to/Tek/USB/root]
Channels: CH1 = generator voltage before the preamp, CH3 = real mixer IF.
Positive phase assumes the physical beat lies above the analog LO. The control
ALL0027 has no applied tone. Its fitted phase amplitude at 208 kHz measures the
projection of undriven beat noise onto a finite 100 µs record (~10 kHz resolution).
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.signal import hilbert, butter, sosfiltfilt
from scipy.signal.windows import tukey


def phasor(time_s, data, tone_hz, taper=0.4):
    """Fit a sinusoid plus quadratic drift. Use x = Re[X exp(2πift)]."""
    relative_s = time_s - time_s.mean()
    scaled = relative_s / np.ptp(time_s)
    angle = 2 * np.pi * tone_hz * relative_s
    design = np.column_stack((np.ones(len(time_s)), scaled, scaled**2,
                              np.cos(angle), np.sin(angle)))
    weight = np.sqrt(tukey(len(time_s), taper))
    coeff = np.linalg.lstsq(weight[:, None] * design, weight * data, rcond=None)[0]
    phase_at_zero = np.exp(-2j * np.pi * tone_hz * time_s.mean())
    return (coeff[-2] - 1j * coeff[-1]) * phase_at_zero, data - design @ coeff


def measure_record(root, index):
    directory = root / f'ALL{index:04d}'
    channels = []
    for channel in (1, 3):
        path, = directory.glob(f'*CH{channel}.CSV')
        channels.append(np.loadtxt(path, delimiter=',', usecols=(3, 4)))
    time_s, drive_v = channels[0].T
    mixer_time_s, mixer_v = channels[1].T
    np.testing.assert_equal(time_s, mixer_time_s)
    sample_rate_hz = 1 / np.median(np.diff(time_s))

    if index == 27:
        tone_hz = 208e3
    else:
        def drive_fit_residual(tone_hz):
            _, residual = phasor(time_s, drive_v, tone_hz, taper=0)
            return np.sum(residual**2)
        tone_hz = minimize_scalar(drive_fit_residual, bounds=(198e3, 216e3), method='bounded').x

    analytic_if = hilbert(mixer_v - np.mean(mixer_v))
    keep = slice(100, -100)
    time_s = time_s[keep]
    phase_rad = np.unwrap(np.angle(analytic_if))[keep]
    drive, residual_v = phasor(time_s, drive_v[keep], tone_hz)
    phase, _ = phasor(time_s, phase_rad, tone_hz)
    # Conversion from optical phase to FM in Hz introduces i*f, including its +90°.
    fm = 1j * tone_hz * phase

    # Independent check: apply an IF bandpass, recover instantaneous frequency by
    # differencing, and fit at the midpoint of each difference with a different taper.
    sos = butter(4, (0.5e6, 4.5e6), fs=sample_rate_hz, btype='bandpass', output='sos')
    clean_if = hilbert(sosfiltfilt(sos, mixer_v))[keep]
    fm_hz = sample_rate_hz / (2*np.pi) * np.angle(clean_if[1:] * clean_if[:-1].conj())
    midtime_s = (time_s[:-1] + time_s[1:]) / 2
    check_fm, _ = phasor(midtime_s, fm_hz, tone_hz, taper=0.25)
    check_fm /= np.sinc(tone_hz / sample_rate_hz)
    no_drive = index == 27
    gain = complex(np.nan, np.nan) if no_drive else fm / drive
    check_gain = complex(np.nan, np.nan) if no_drive else check_fm / drive

    return dict(scope=index, no_drive=no_drive, drive_hz=tone_hz, drive_vpp=2*abs(drive),
                drive_noise_vrms=np.std(residual_v), if_mean_hz=fm_hz.mean(),
                if_amp_p01_over_median=np.quantile(abs(clean_if), .01)/np.median(abs(clean_if)),
                phase_pk_rad=abs(phase), fm_pk_hz=abs(fm),
                h_re_hz_per_v=gain.real, h_im_hz_per_v=gain.imag,
                gain_mhz_per_v=abs(gain)/1e6, phase_deg=np.angle(gain, deg=True),
                check_gain_mhz_per_v=abs(check_gain)/1e6, check_phase_deg=np.angle(check_gain, deg=True))


def average_repeats(records):
    rows = []
    driven = records[~records.no_drive]
    for group_hz, group in driven.groupby((driven.drive_hz / 100).round() * 100):
        response = (group.h_re_hz_per_v + 1j * group.h_im_hz_per_v).to_numpy() / 1e6
        mean = response.mean()
        # Scatter projected parallel and perpendicular to the vector mean gives
        # first-order magnitude and phase standard errors; no systematic error included.
        n = len(group)
        rotated = response * np.exp(-1j * np.angle(mean))
        mag_sem = rotated.real.std(ddof=1) / np.sqrt(n)
        phase_sem = np.rad2deg(rotated.imag.std(ddof=1) / (abs(mean) * np.sqrt(n)))
        rows.append(dict(drive_hz=group_hz, n=n, gain_mhz_per_v=abs(mean),
                         gain_sem_mhz_per_v=mag_sem, phase_deg=np.angle(mean, deg=True),
                         phase_sem_deg=phase_sem, drive_mvpp=1e3*group.drive_vpp.mean()))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/media/levlabcukomen/0123-4567')
    output = Path(__file__).resolve().parent
    records = pd.DataFrame(measure_record(root, i) for i in range(27, 44))
    summary = average_repeats(records)
    records.to_csv(output / 'tekscope_per_record.csv', index=False)
    summary.to_csv(output / 'tekscope_per_frequency.csv', index=False)
    print(summary.to_string(index=False))
