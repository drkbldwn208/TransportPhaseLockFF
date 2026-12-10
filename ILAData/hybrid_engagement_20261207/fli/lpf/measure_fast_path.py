"""Measure fast optical feedback gain and phase from simultaneous Tektronix CSVs.

Open the mixer-IF to FALC-input connection. Leave the FALC-to-Sirah drive in
place. Inject a sine at the FALC input. Record CH1 = input, CH3 = offset mixer
IF, CH4 = MON. Offset only the analog mixer LO. Set beat_above_lo correctly.
Supply multiple scope directories recorded at the same test frequency.
"""
from pathlib import Path
import sys

import numpy as np
from scipy.signal import hilbert


def read_channel(directory, channel):
    path, = Path(directory).glob(f"*CH{channel}.CSV")
    return np.loadtxt(path, usecols=(3, 4), delimiter=",").T


def phasor(t_s, y, tone_hz):
    # Simultaneously remove an offset and a linear trend. The latter removes
    # the IF phase ramp without fitting away the modulation. A Hann taper
    # reduces leakage from optical noise and the Hilbert-transform endpoints.
    t = t_s - t_s.mean()
    angle = 2*np.pi*tone_hz*t
    design = np.column_stack((np.ones(len(t)), t/np.ptp(t), np.cos(angle), np.sin(angle)))
    weight = np.sqrt(np.hanning(len(t)))
    c = np.linalg.lstsq(weight[:, None]*design, weight*y, rcond=None)[0]
    return c[2] - 1j*c[3]


def measure(directories, tone_hz, beat_above_lo=True):
    """Return a complex response per record, then print the vector mean."""
    if tone_hz <= 0:
        raise ValueError("Use a positive modulation frequency in Hz.")
    results = []
    for directory in directories:
        t, ref = read_channel(directory, 1)
        t_if, mixer = read_channel(directory, 3)
        t_mon, mon = read_channel(directory, 4)
        np.testing.assert_allclose(t_if, t, rtol=0, atol=1e-12)
        np.testing.assert_allclose(t_mon, t, rtol=0, atol=1e-12)
        fs = 1/np.median(np.diff(t))
        signal = hilbert(mixer - np.mean(mixer))
        phase = np.unwrap(np.angle(signal))
        keep = slice(len(t)//10, len(t)-len(t)//10)
        phase, t = phase[keep], t[keep]
        if_hz = np.polyfit(t-t.mean(), phase, 1)[0]/(2*np.pi)
        if not 1.5*tone_hz < if_hz < fs/2 - 1.5*tone_hz:
            raise ValueError(f"Measured IF {if_hz/1e6:.2f} MHz gives insufficient sideband clearance.")
        if np.ptp(t)*tone_hz < 5:
            raise ValueError("Record at least five complete test cycles after trimming.")
        if not beat_above_lo:
            phase = -phase
        drive = phasor(t, ref[keep], tone_hz)
        monitor = phasor(t, mon[keep], tone_hz)
        optical = phasor(t, phase, tone_hz)
        if min(abs(drive), abs(monitor)) < 1e-6:
            raise ValueError("Check the CH1 test sine and CH4 MON amplitude.")
        # d(phase in radians)/dt / (2*pi) gives detuning in Hz.
        results.append((optical/drive, 1j*tone_hz*optical/monitor, monitor/drive))
    values = np.array(results)
    for label, h in zip(("Optical phase / FALC input [rad/V]", "Optical frequency / MON [Hz/V]",
                         "MON / FALC input [V/V]"), values.T):
        avg = h.mean()
        print(f"{label}   {abs(avg):.4g}   {np.angle(avg, deg=True):+.1f} deg")
        if len(h)>1 and abs(avg)>0:
            sem = np.sqrt(np.sum(abs(h-avg)**2)/(len(h)*(len(h)-1)))
            print(f"  Complex standard error / magnitude = {sem/abs(avg):.2f} ({len(h)} records)")
    return values


if __name__ == "__main__":
    if len(sys.argv)<4 or sys.argv[2] not in ("above","below"):
        raise SystemExit("Usage: python measure_fast_path.py TONE_HZ above|below ALLxxxx [...]")
    measure(sys.argv[3:], float(sys.argv[1]), beat_above_lo=sys.argv[2]=="above")
