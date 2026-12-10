"""Estimate the carrier fraction if only the recorded doublet phase were removed."""
from pathlib import Path

import numpy as np
from scipy import fft


source = next((Path.home() / "Downloads").glob("*FPGA gain 0.5*184913_667403.npz"))
with np.load(source) as record:
    z = record["i_adc_counts"].astype(complex)
    z.imag = record["q_adc_counts"]
    fs_hz = float(record["sample_rate_hz"])

# Using increments avoids an artificial jump from connecting the endpoints of
# an unwrapped phase ramp. Invert the forward difference in the two bands only.
step_rad = np.angle(z[1:] * z[:-1].conj())
step_fft = fft.rfft(np.r_[step_rad, step_rad.mean()])
f_hz = fft.rfftfreq(len(z), 1 / fs_hz)
doublet_fft = np.zeros_like(step_fft)
for center_hz in (207900, 209700):
    distance_hz = abs(f_hz - center_hz)
    band = distance_hz < 600
    taper = np.clip((distance_hz[band] - 400) / 200, 0, 1)
    weight = 0.5 * (1 + np.cos(np.pi * taper))
    doublet_fft[band] = weight * step_fft[band] / np.expm1(2j * np.pi * f_hz[band] / fs_hz)

trim = round(0.002 * fs_hz)
phase_rad = fft.irfft(doublet_fft, n=len(z))[trim:-trim]
z = z[trim:-trim]
print(f"Doublet phase RMS {phase_rad.std():.3f} rad")
for name, field in [("Recorded", z), ("Doublet phase removed", z * np.exp(-1j * phase_rad))]:
    fraction = abs(field.mean())**2 / np.mean(abs(field)**2)
    print(f"{name} carrier fraction {fraction:.1%}")
