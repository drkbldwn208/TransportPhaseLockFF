# Red Pitaya optical inverse filter, December 11 preview

The design goal is to lower the high-gain resonances that limit the Matisse phase lock, while retaining actuator response on their shoulders. The candidate uses the existing STEMlab 125-14 v1.1 mixer feedthrough on IN1 → OUT1. The FALC and EOM preamplifier retain their full analog drive range.

## What the sweep measured

The [raw scan](raw/optical_bypass_20261211_160639_562998.csv) and [settings](raw/optical_bypass_20261211_160639_562998.txt) are from the RP shared data folder. The FPGA slow frequency lock was engaged and the fast loop was open. OUT2 drove the preamp and the IN2 reference. IN1 recorded the optical mixer IF near 2 MHz. The fitted complex quantity is optical beat frequency modulation in Hz per volt at the preamp input. The median physical drive was 39.5 mV peak-to-peak. The fit assumes linear actuator response at this drive level.

Of 5,206 captures at 1,302 frequencies, 5,087 passed the acquisition flags. Repeats 1–3 set the fit; repeat 4 checks the predicted result. The December 10 scan supplies a separate day-to-day check. The dense sweep stopped at 789 kHz. Sparser scouts provide coverage above that point with progressively fewer valid repeats above 900 kHz. [Data quality](qc/README.md)

## What can be inverted

The [optical pole/zero fits](fit/resonance_roots.csv) were obtained from complex response, including phase. The signed full width parameter is in kHz. A positive value is a left-half-plane root and the real part of the continuous-time root is minus pi times the width in Hz. Local fit windows also produce broad or distant roots that represent the background. Use the validated in-band roots for physical interpretation. [Fit overlays](fit/local_plant_fits.png) · [Other bands](fit/other_plant_fits.png)

The 192–251 kHz window resolves poles near 207.92, 209.75, 213.05, 219.43, 225.60 and 238.60 kHz. A zero near 219.44 kHz has signed width −8.70 kHz. A second zero near 220.44 kHz has width +0.39 kHz. In an independent fit using conjugate pairs, allowing the first zero in the right half-plane gave 0.169 MHz/V RMS error on repeat 4. Constraining all zeros to the left half-plane gave 0.402 MHz/V. The repeat-to-repeat floor was about 0.178 MHz/V. At the deep minimum itself the measured complex response is comparable to its uncertainty. The broad phase winding on either side provides stronger evidence for the first zero. A one-port response alone does not identify its mechanical origin. [Zero-sign test](fit/cluster_zero_sign_test.csv)

An exact inverse of the first zero would have an unstable pole. An exact inverse of the second would need substantial boost at an optical minimum. The proposed controller retains the phase winding, limits boost, and gives priority to the high optical gain around 207–213 kHz. It also corrects the 172/174 and 298 kHz peaks, with lighter correction at 75–90 and 530–555 kHz. The data do not justify adding narrow inverse sections at 50 or 400 kHz. High-frequency scouts provide too little resolution to specify a narrow inverse above 800 kHz.

## Candidate

[design_inverse.py](design_inverse.py) fits the real and imaginary weights of stable damped oscillators to the measured complex response. The reference background has a smooth log-frequency magnitude slope and linear phase. Gain regularization bounds the sinusoidal boost and penalizes excess corrected gain near 200–245 kHz. The minimum-gain guard prevents spurious narrow filter zeros between measured frequencies. Extra weight on phase recovery on the lower shoulder is an engineering choice. Eighteen parallel modes implement the result. [Equivalent SOS coefficients at 31.25 MS/s](inverse_sos.csv) · [Pole frequencies and widths](design_modes.csv)

The core receives signed 14-bit data at 125 MS/s. A full-rate unity path carries the broadband signal. A four-sample average drives the parallel corrections, which update at 31.25 MS/s. The baseband ratio to bypass is 1 + B(f)[Q(f) − 1], where Q is the SOS response and B is the product of averaging and hold responses. Both modes share ten clocks of digital transport. The estimated 220 ns total connector-to-connector bypass delay includes those ten clocks. Frequency-dependent phase introduced by the filter is additional. [RTL and arithmetic details](rtl/README.md)

## Predicted and simulated behavior

The [central-band comparison](central_cancellation.png) uses one fitted optical plant for all curves. It shows the previous three-mode filter, the new floating-point filter and the measured gain of the clocked RTL applied to the same plant. Phase is unwrapped. The [other-band comparison](other_bands_cancellation.png) uses the optical response from repeat 4. Both figures reference the smooth optical FM background. [Numerical fourth-repeat results](fourth_repeat_metrics.csv) · [December 10 cross-check](qc/previous_day_inverse.png)

Peak gain relative to the smooth FM background in the fourth repeat follows. A negative maximum means the entire tested interval lies below that background.

| Band (kHz) | Bypass (dB) | Previous filter (dB) | Candidate (dB) |
|---|---:|---:|---:|
| 30–105 | +7.91 | +7.91 | +2.48 |
| 155–185 | +15.69 | +15.61 | +1.70 |
| 207–214 | +12.46 | +9.90 | −1.03 |
| 215–230 | +10.55 | +11.00 | +0.40 |
| 288–305 | +11.12 | +4.34 | +2.24 |
| 515–570 | +4.39 | +4.30 | +2.59 |

The [absolute phase-actuator plot](fit/physical_phase_plant.png) converts Hz/V to rad/V by dividing by jf and includes the total 220 ns RP estimate once. With unity RP bypass voltage gain, the modeled corrected plant is 3.47 rad/V at −147° near 207.93 kHz, 3.29 rad/V at −172° near 213.06 kHz and 3.57 rad/V at −213° near 215.01 kHz. This is before the measured FALC electronics, mixer slope and any additional parallel feedback. Include all three for an experimental stability prediction.

The standalone HDL simulation exercises random bypass samples, a multisine, saturation, mute and zero-input decay. The [simulation metrics](rtl/rtl_metrics.json) include the coefficient-file hash, test amplitudes, pole quantization, numerical error and output headroom. [Complex RTL response by tone](rtl/rtl_response.csv) · [Standalone resource estimate](rtl/ooc_utilization.rpt) · [Standalone timing estimate](rtl/ooc_timing_estimate.rpt)

At 472 multisine frequencies the RTL agreed with the floating-point filter within 0.024 dB and 0.12°. The highest single-tone boost is 8.55 dB at 167.3 kHz. With a ±1 V ADC jumper and nominal unity conversion, a single 0.37 V peak input there brings the DAC to full scale. The tested multisine reached 5,200 input codes peak and 4,655 output codes peak. Late zero input settled to exactly zero DAC codes. Standalone synthesis used 55 of 80 DSPs, 3,893 LUTs, 2,525 flip-flops and zero BRAM. Estimated setup slack was +0.896 ns at 125 MHz before placement and routing. The stage reached for this preview is behavioral simulation and standalone synthesis.

For commissioning, first check electrical filter/bypass on IN1 → OUT1 with the usual load. Then measure return gain around 205–230 kHz with the same FALC and offload settings. The 215–225 kHz region is the practical test of whether more gain is usable. Verify the magnitude at every negative-real-axis crossing and check the broader upper band. The observed resonance reduction is a plant correction; actual noise rejection requires a closed-loop measurement.

## Reproduce

From the repository root, the measured optical fits, inverse design, clocked simulation and figures can be regenerated in that order.

```bash
python ILAData/eom_inverse_20261211/fit/fit_modes.py
OPENBLAS_NUM_THREADS=1 python ILAData/eom_inverse_20261211/design_inverse.py
python ILAData/eom_inverse_20261211/rtl/simulate.py
python ILAData/eom_inverse_20261211/plot_preview.py
python ILAData/eom_inverse_20261211/fit/plot_physical_plant.py
```
