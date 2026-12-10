# Measured-noise benchmark for ideal P versus PI phase feedback

This adds the measured frequency-noise PSD to a simple small-phase calculation.
It is not a fitted controller model, capture simulation, or promised result.
Run `python measured_noise_benchmark.py` after the parent linewidth analysis.

For an ideal flat frequency actuator, let F be the proportional phase loop's
zero-offset unity-gain frequency in Hz. The phase-noise sensitivity from free
frequency noise is

    P:  |H_phi,nu(f)|² = 1/(f² + F²)
    PI: |H_phi,nu(f)|² = f² / [(F*fi - f²)² + (F*f)²].

The PI controller is `G*(1 + 2*pi*fi/s)`; fi is the PI corner frequency. F
remains the proportional coefficient scale, not PI's exact unity-gain
frequency. Input one-sided PSD has units Hz²/Hz; multiplying by |H|² and
integrating over Fourier frequency gives rad². No extra 2*pi factor belongs
in these expressions when f, F, and fi are all in Hz.

The requested integration band is **20 Hz to 400 kHz**. The first selected PSD
bin is actually 29.296875 Hz, the last is 399990.234375 Hz, with 14.6484375 Hz
spacing. The script reproduces the parent's integration by summing available
bins without extrapolating the boundaries. Slow wander below this band and
noise above it are excluded.

At F = 200 kHz:

| Measured noise input | P-only ideal phase RMS | PI, fi=10 kHz, ideal phase RMS |
|---|---:|---:|
| Free running, D=3 | 3.536 rad | 0.483 rad |
| Earlier frequency lock, 23:43:03 | 1.250 rad | 0.707 rad |
| Best later frequency lock, 23:46:33 | 0.724 rad | 0.424 rad |

These numbers explain why PI deserves a controlled test: the free-running
record contains strong very-low-frequency wander that integral phase gain
can reject without raising high-frequency proportional gain. They also show
why a slow frequency lock that introduces 3–10 kHz motion can make the hybrid
loop harder. In the earlier frequency-lock record, the 3–10 kHz band alone
contributes about **0.236 rad²** after the ideal 10 kHz PI, versus **0.013 rad²**
for the free-running record. The added motion is nearer the PI corner, where
extra integral rejection is much weaker than at tens or hundreds of Hz.
This is a comparison of measured spectra, not a causal identification of a
particular controller pole.

`measured_noise_ideal_pi_benchmark.png` shows RMS versus F for P and 5/10 kHz
PI corners. CSV and JSON also include fi=1 kHz and F=50/100/200/300 kHz.
`measured_noise_ideal_residual_psd.png` shows the residual PSD at F=200 kHz,
including the problematic 3–10 kHz region.

Important limitations:

- This calculation is **optimistic**: no EOM/amplifier poles, delay, voltage
  limits, slew limits, or periodic nonlinear mixer response are included.
- A result above roughly 1 rad is not self-consistent with a small-phase
  mixer approximation. It indicates that the assumed linear locked solution
  is unsuitable; it does not predict actual phase-slip statistics.
- A result below 1 rad does not demonstrate acquisition, guarantee no slips,
  establish the required EOM voltage, or prove adequate phase margin.
- The frequency-lock spectrum is treated as an imposed disturbance. If both
  control loops run together, their actuator interactions can change it.
- The free-running D=3 record has weak recorded I/Q because its beat is far
  from the digital reference/passband center. Its extracted noise therefore
  includes extra measurement noise as well as the actual laser disturbance.
- Both the reference laser and measurement noise can contribute. No absolute
  laser-only noise separation is claimed.

Use the result to prioritize **a measured EOM response plus low-frequency PI
gain at fixed stable P gain**, rather than increasing all-frequency gain.
The missing EOM modulation line must be resolved before turning this into an
actual gain prescription or numerical capture forecast.
