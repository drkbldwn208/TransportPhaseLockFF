# Does I/Q correction improve low-frequency transport-lock phase noise?

**Result:** for stationary, linear I/Q imbalance of the size inferred from the
85 MHz capture, correction substantially improves the RF-rate phase waveform
but does not materially reduce the low-frequency residual phase PSD. The
measured feedback-loop peaking is more significant. This is a conditional
simulation, not a measurement of the laser's total residual noise.

Only analysis files were created. No RTL, GPIO definitions, block design,
notebook, or bitstream was changed or rebuilt.

## Inputs and measured loop

User files, unchanged:

- `/home/levlabcukomen/Downloads/transfer_functions_20260628_055233.csv`
- `/home/levlabcukomen/Downloads/sweep_err_inj_20260628_055233.csv`

The user confirmed that these describe the 85/170 MHz transport lock with
roughly the same PI gains and physical path as the current system. The sweep
covers **10 Hz to 200 kHz**. SHA256 hashes are in `results.json`.

The raw lock-in records reproduce the exported complex transfer functions:

```
L = -e_pre / e_post
P =  e_pre / controller_output
C =  controller_output / e_post
L = -P*C
```

The minus sign matters: C in this export includes the negative controller
polarity. No demodulator-overflow flags were set. That alone does not establish
small-signal linearity, repeatability, or absence of other hardware faults.

Interpolating complex L in log frequency around crossover gives:

| Case | Unity crossover | Phase margin | Gain margin | Peak disturbance sensitivity |
|---|---:|---:|---:|---:|
| Measured | 119.76 kHz | 18.15 degrees | 1.99 dB | 5.67, or 15.08 dB |
| With 2 extra correction clocks | 119.76 kHz | 17.80 degrees | 1.94 dB | 5.79, or 15.25 dB |
| Both PI gains multiplied by 0.7 | 83.31 kHz | 40.12 degrees | 5.08 dB | 2.55, or 8.14 dB |

These are margins for the measured crossover region, not a guarantee that
unmeasured high-frequency dynamics contain no other crossings. Noisy phase
crossings at very low frequency are not treated as reliable stability limits.

A compact fit from 2 kHz to 200 kHz is

\[
L(f)=\frac{119436\ \mathrm{Hz}}{jf}
\left(1+\frac{197.3\ \mathrm{Hz}}{jf}\right)
e^{-j2\pi f(1.660\,\mu\mathrm{s})}.
\]

Fit residual standard deviations are 0.107 dB and 0.83 degrees. Changing the
lower fit boundary from 1 to 10 kHz gives effective delays of 1.659--1.660 us.
This effective delay cannot be assigned to the FPGA, crystal, or propagation
separately from this measurement. The fitted integral corner is less well
constrained because most fitted points are far above it.

Two 245.76 MHz clocks add 8.138 ns, costing only **0.351 degrees at crossover**.
The delay of a two-clock correction is therefore a small penalty here.

## RF detector simulation

The input model for each branch is

\[
I=A\cos\theta+n_I,\qquad
Q=Ar\sin(\theta+\epsilon)+n_Q.
\]

| Quantity | Reference | Beat |
|---|---:|---:|
| RF frequency | 85 MHz | 170 MHz |
| Q/I amplitude ratio r | 0.82177 | 0.86 |
| Quadrature skew epsilon | 0 degrees | 4 degrees |
| Leading periodic phase error | about 5.6 degrees peak | about 4.8 degrees peak |

The reference ratio reproduces the leading ripple in the earlier measured
phase-only capture. Gain imbalance and quadrature skew cannot be distinguished
uniquely from that capture. The beat parameters are an explicitly assumed,
similar-but-not-identical example, not a measured calibration.

Correction uses no common scale multiplier:

\[
I_c=I,\qquad Q_c=aQ+bI,
\quad a=\frac{1}{r\cos\epsilon},\quad b=-\tan\epsilon.
\]

Coefficients use signed 18-bit words with 16 fractional bits. The simulated
coefficients are examples only; do not program them as measured calibration:

```
reference: a = 1.2168884277, b =  0
beat:      a = 1.1656341553, b = -0.0699310303
```

The model uses 1.96608 GS/s, 14-bit ADC quantization aligned into 16-bit words,
and 12-bit phase-output quantization. Assumed input peak amplitude is 30% ADC
full scale. All corrected samples retain documented CORDIC headroom. A 50 ms
record contains **98,304,000 RF samples**; both cases use the same random noise.

For the long noisy record, atan2 followed by phase quantization approximates
the CORDIC. A separate noise-free test uses the **actual AMD bit-accurate C model
from this project's generated IP**, including its internal arithmetic:

| Branch | Before correction, periodic phase RMS | After correction |
|---|---:|---:|
| 85 MHz | 3.97 degrees | 0.108 degrees |
| 170 MHz | 3.37 degrees | 0.108 degrees |

DC phase offsets are removed from these RMS values. The example correction
changes the constant phase-comparison offset by about 1.85 degrees. The RF
waveform improvement does not imply the same improvement in in-band noise.

## Noise assumptions and propagation

Independent, equal-variance white noise is added to each ADC channel after
the channel imbalance. Its level is chosen to approximately reproduce the
1.115-degree residual RMS left after subtracting periodic distortion in the
85 MHz capture. **That residual was not measured to be white or to originate
in the receiver.** It may include real source noise and other distortion.
The absolute PSD below is therefore an explicit test case, not an inferred
physical laser-noise floor.

The two branch errors are combined in the actual comparator convention:

\[
n_e=2(\hat\phi_{85}-\phi_{85})-(\hat\phi_{170}-\phi_{170}).
\]

This detector-added noise is propagated to the true physical comparison error
using the measured small-signal transfer function:

\[
S_{e,\mathrm{detector}}(f)=
\left|\frac{L(f)}{1+L(f)}\right|^2S_{n_e}(f).
\]

The correction case also includes the 8.138 ns additional loop delay. No optical
disturbance PSD is invented. For an independent physical disturbance d, the
total residual additionally contains |1/(1+L)|^2 S_d. Without S_d, this analysis
cannot predict the total observed residual or choose an optimum loop gain.

All PSDs are one-sided rad^2/Hz, in **2 phi_85 - phi_170 radians**. Simulated data
are averaged and FIR-decimated for analysis only; no such filter is proposed
for the live feedback loop. Changing the initial averaging length from 64 to
128 RF samples changes integrated PSDs by less than 0.001 dB. An independent
small-noise gradient calculation predicts the simulated white PSD to within
1%, guarding against incorrect PSD normalization or decimation artifacts.

## Low-frequency result

| Integration band | Before | Corrected, including 2 clocks | Noise-power change |
|---|---:|---:|---:|
| 1--10 kHz | 0.141 mrad RMS | 0.143 mrad RMS | +0.13 dB |
| 10--100 kHz | 0.542 mrad RMS | 0.548 mrad RMS | +0.11 dB |
| 1--200 kHz | 1.448 mrad RMS | 1.481 mrad RMS | +0.20 dB |

There is no useful low-frequency noise improvement in this test. The small
increase comes from transforming additive noise along with the signal and,
near crossover, slightly increased peaking from the added delay. It is not
evidence that matrix correction inherently worsens every receiver's noise.

The physical explanation is that a stationary ellipse produces mainly phase
ripple at 2*f_RF and higher harmonics. The comparator therefore contains large
components at 170 and 340 MHz, not directly at kHz frequencies. Its averaged
small-signal response to slow true phase remains approximately unity. The
current eight-lane PI processes all samples; it does not simply select one
sample per fabric clock.

The figure uses light lines for the raw Welch estimate and stronger lines for
log-frequency-bin averages. The jagged structure is finite-record statistical
scatter, not measured spectral features of the laser.

## Quantization and RF-frequency limitations

The actual CORDIC noise-free check does produce small coherent quantization
lines. With exactly 85 MHz and 1.96608 GS/s the sequence repeats every 25 us,
so lines are on a 40 kHz grid. In this particular phase/amplitude example,
the modeled 1--200 kHz residual is 0.130 mrad before correction and 0.374 mrad
after correction, dominated by a 160 kHz line. There are no non-DC lines below
40 kHz in this exact rational-frequency example. These are deterministic
lines, not a universal broadband noise floor; their locations and strengths
depend on frequency, absolute phase, amplitude, quantization, and input noise.
`noise_free_quantization_lines.csv` records their integrated line amplitudes.
The noisy model randomizes these quantizer patterns. Calibration does not
guarantee elimination of quantization spurs.

The measured response stops at 200 kHz. `results.json` also includes an
explicitly conditional extrapolation retaining a discrete integrator and no
unmeasured high-frequency plant resonance. It estimates the uncorrected
170 MHz comparator ripple would produce about 0.139 mrad peak of physical
phase modulation (about -83 dBc for each small-PM sideband). The 340 MHz term
gives about 0.034 mrad peak (-95 dBc). These RF-frequency values are **model
estimates, not measured transfer-function results**. The main conclusion about
1--200 kHz uses the measured L, not that extrapolation.

No model of ADC clipping, invalid unwraps, changing calibration coefficients,
frequency-dependent I/Q skew, or physical amplitude dropouts was included.
Those mechanisms can require correction even when a stationary ellipse does
not materially affect low-frequency noise. This is not a cycle-accurate RTL
simulation of the complete loop and does not establish timing closure.

## Practical decision

- Do not add the matrix expecting a large reduction of low-frequency phase
  noise solely from the measured smooth I/Q distortion.
- It is useful for cleaner phase measurements, predictable lock-point phase,
  and lower RF-rate artifacts. Its two-clock delay is a small cost.
- The measured 18-degree phase margin and 2 dB gain margin are a stronger
  reason to investigate ringing and robustness. Multiplying both PI gains by
  0.7 is a modeled stability test, not a universal noise optimum: it improves
  margin but weakens disturbance rejection well below crossover by about
  3 dB. It will not automatically improve the 1--10 kHz residual.
- A measured raw-I/Q PSD and the actual residual comparison-error PSD are
  needed to identify the physical in-band noise source before deciding which
  change provides the largest benefit.

## Files and reproduction

- `phase_noise_psd.png`: correction of the ellipse and low-frequency PSDs.
- `loop_margins.png`: measured loop, two added clocks, and reduced-gain example.
- `simulated_phase_psd.csv`: frequency, detector PSDs, residual PSDs, |T| and |S|.
- `simulated_detector_record.npz`: analysis-decimated comparator-noise records
  in radians at 480 kS/s; DC offsets are retained in the record.
- `noise_free_quantization_lines.csv`: peak amplitudes, not PSD densities.
- `results.json`: assumptions, metrics, provenance, and fit checks.
- `simulate_iq_correction.py`: reproducible numerical calculation.

Run from the project root with the existing analysis Python environment:

```bash
MPLCONFIGDIR=/tmp/transport_iq_plot_cache \
/home/levlabcukomen/anaconda3/bin/python \
analysis/transport_phase_audit_20261130/loop_correction_study/simulate_iq_correction.py
```

Dependencies: NumPy, SciPy, pandas, Matplotlib, Numba, g++, and the generated
AMD CORDIC model archive already in the project. No new packages installed.
