# Conditional estimates for an 8 kHz piezo frequency loop

These calculations test whether reducing detector slope and removing wrapped phase could reduce capture transients. They are **not a fit to the laser, not an identification of its plant, and not a prediction of measured RMS frequency noise**. No production code or input scope file was changed.

## What the scope captures do and do not say

ALL0016–21 contain 2500 points at 10–100 kS/s. The mixer beat is undersampled; the old FPGA output contains wrapped phase as well as frequency. Neither can reconstruct signed MHz frequency excursion uniquely. An 8 kHz feature cannot even be resolved in the 10 kS/s records. MON reaches its lower observed plateau for 55–96% of the records, establishing saturation but not its frequency equivalent. We do not know the MHz/V actuator calibration or the complete loop transfer function.

The user's approximately 8 kHz figure may describe the internal piezo actuator loop rather than the complete frequency-error loop. Those are different transfer functions. All numerical examples below explicitly assume **8 kHz is the full frequency-loop unity-gain frequency**. If it is only the internal piezo bandwidth, these gain and overshoot numbers cannot be applied to the external acquisition loop.

## Detector scaling, independent of plant assumptions

At old stage 2 with phase gain one and capture gain 64, before clipping:

    V / Vpp = phase_turns + 64 * frequency_error_Hz / 245.76e6
    frequency_equivalent_Hz = frequency_error_Hz + 3.84e6 * phase_turns

The phase term therefore has ±1.92 MHz equivalent excursion, 3.84 MHz wrap jumps, and 1.109 MHz equivalent RMS for uniform phase winding. These are **detector-error equivalents**, not observed laser frequency motion.

New default ±5 MHz full-scale frequency range gives slope Vpp/(10 MHz), or 0.384 times the old frequency slope (−8.31 dB). With a 5 Vpp external span, this is 0.5 V/MHz versus 1.302 V/MHz. Any extra software output-gain factor scales the new slope again. The frequency-only discriminator has no phase winding contribution.

The default 1024-sample average/update has approximately 4.17 µs combined aperture/held-output delay at low frequency. That costs approximately 12° at 8 kHz, plus the unchanged front-end/arithmetic/DAC delay. At 3.07 kHz the added cost is 4.6°.

## Left panel: only the effect of frequency-slope reduction

We deliberately assume an integrator plus a single pole at 8 kHz, with gain chosen to give 8 kHz UGF and 45° phase margin. Its frequency-step overshoot is 23.3%. After multiplying gain by 0.384 and adding 4.17 µs delay, UGF is 3.90 kHz, phase margin approximately 58.1°, and overshoot approximately 9.6%. The delay uses first-order Padé; near this crossover omega*tau is about 0.1, where the approximation is suitable. This example converts a hypothetical 1 MHz initial frequency step into 233 kHz and 96 kHz overshoot, respectively.

This is **not a simulation of the complete old stage 2 detector**. In a locally unwrapped interval, phase_turns is the time integral of frequency_error_Hz. Thus the full old detector has frequency-domain factor `1 + 3.84e6/s`, with characteristic frequency about 611 kHz. Its phase contribution would greatly change the low-frequency dynamics. Near phase wraps and clipping the loop is nonlinear. Removing that contribution can matter much more than the 0.384 slope factor.

For a different limiting assumption—an ideal integrator with no nearby pole—the same gain reduction moves 8 kHz UGF to 3.07 kHz and the zero-delay response has no overshoot at all. This illustrates why UGF alone does not determine ringing.

## Right panel: imposed phase winding as an unwanted forcing

This is a separate, simpler model. Impose a constant phase-winding rate, feed the old unclipped phase sawtooth into a hypothetical frequency loop with closed-loop response `T(f)=1/(1+j*f/8000)`, and sum its harmonic RMS responses. It yields approximately:

| Imposed detuning | Calculated frequency ripple RMS |
| ---: | ---: |
| 1 MHz | 7.2 kHz |
| 300 kHz | 24.0 kHz |
| 100 kHz | 71.7 kHz |

The last point is already far too large to justify treating the winding rate as constant. The shaded region marks RMS modulation at least 30% of the imposed detuning; this is an illustrative warning threshold, not a rigorous stability boundary. The formula is not a self-consistent nonlinear acquisition simulation, ignores actuator poles/resonances and detector/DAC saturation, and does not establish actual laser excursions. At large detuning the real detector can clip, changing this excitation further.

The useful physical conclusion is that fast wraps can be attenuated by a slow piezo path, while slowing wraps near capture can strongly disturb that same path. The new frequency-only output removes this particular forcing; it does not guarantee absence of ringing from the analog controllers, piezo resonance, offsets, or competition with the MON compensation branch.

## Practical validation

Calibrate the new output's actual volts/Hz, then record it at a sufficient sample rate (at least 100 kS/s for an 8 kHz motion, with appropriate anti-alias filtering or a substantially faster scope record). Compare identical scans with frequency feedback alone, then with mixer/FALC enabled and MON compensation added slowly. Measure the complete frequency loop before interpreting the quoted internal piezo bandwidth as its UGF. The new output makes frequency excursion directly observable within its own bandwidth and linear range.

`estimate.py` generates `conditional_piezo_estimates.png`, `estimates.json`, and `imposed_forcing_examples.csv` using NumPy/SciPy/Matplotlib. All frequency quantities are Hz unless plot labels specify kHz.
