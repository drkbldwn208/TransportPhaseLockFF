# Optical FM structure outside the six central modes

All numbers describe the beat frequency in MHz per volt at the **preamp input**, with the optical feedback open and the RFSoC slow lock still engaged. The instrument cannot distinguish refractive strain from motion of crystal faces or voltage ringing.

## What is resolved

These are independent local, complex-residue fits to the December 11 sweep. Lists give Im(s/2π) in kHz. Zeros describe interference among contributions. Their ordering does not pair a particular zero with a particular pole. The final column gives complex test RMS in MHz/V, comparing a straight complex line to the modal fit on repeat 4.

| Fit interval (kHz) | Pole centers (kHz) | In-band zero centers (kHz) | Test error |
|---|---|---|---|
| 30–67 | 55.48 | 43.52 | 0.138 → 0.103 |
| 67–99 | 77.58, 81.62, 90.06 | 77.23, 79.73, 89.61 | 0.480 → 0.172 |
| 151–191 | 172.10, 174.21 | 167.80, 173.65 | 1.631 → 0.147 |
| 280–313 | 294.42, 297.97 | 294.08, 296.18 | 0.910 → 0.327 |
| 309–349 | 325.94 | 326.35 | 0.598 → 0.560 |
| 355–450 | 379.03, 404.82, 433.77 | 379.17, 404.61, 432.54 | 0.494 → 0.477 |
| 503–582 | 528.63, 531.87, 534.84, 541.56, 548.10, 555.31, 569.22 | 528.97, 532.08, 535.52, 541.15, 548.02, 555.73, 568.87 | 0.403 → 0.150 |
| 805–910 | 854.12, 881.83 | 856.59, 884.31 | 0.260 → 0.092 |

* **Below 100 kHz.** The apparent 55 kHz pole moves from 55.48 to 45.45 kHz when the local background slope is removed. This broad trend could include electronics or residual slow feedback. The sharper structure is between 75.75 and 90 kHz where the measured magnitude increases from 0.41 to 1.99 MHz/V. The mode near 81.6 kHz is particularly consistent with negative weight relative to the local prompt response.
* **172–174 kHz.** The measured maxima are 5.87 and 5.80 MHz/V at 172 and 174.25 kHz. The minima are 0.089 and 1.50 MHz/V at 167.5 and 173.5 kHz. The first minimum has 0.073 MHz/V complex standard error, so its phase is imprecise. Removing either pole while refitting the other coefficients pushes fourth-repeat RMS from 0.147 to 1.244 or 0.889 MHz/V. This doublet is a good independent target for burst tests with predicted amplitude lifetimes near 0.27 and 0.44 ms.
* **294–298 kHz.** The dominant 297.97 kHz pole explains the 3.61 MHz/V peak at 298.2 kHz. Its removal increases fourth-repeat RMS to 0.901 MHz/V. Removing the weaker 294.42 kHz pole raises RMS only to 0.345 MHz/V. A 298 kHz burst should show a roughly 0.25 ms amplitude lifetime if the stronger mode is real.
* **325–450 kHz.** The 326 kHz mode changes greatly with the fit window and individual repeat. Keeping the 379 and 405 kHz poles does not improve the fourth-repeat result. Their fitted widths each contain only one sampled frequency. The 434 kHz candidate gives a weak improvement. No firm mode assignments here. In particular these sweeps provide no compelling evidence for a sharp actuator mode at the observed 359 kHz servo bump.
* **Above 500 kHz.** Structure is real. The coherent mean changes from 0.46 ± 0.04 MHz/V at 541 kHz to 1.84 ± 0.03 at 555 kHz. Seven terms improve prediction over a two-pole fit (0.150 vs 0.217 MHz/V). The 548.10 kHz fit has one sample within its width. A real-residue model drives one linewidth to its bound, so seven precise physical mode assignments are unwarranted. The 850–890 kHz structure has two samples per fitted width and increasing record rejection. Do not infer a specific overtone from an approximate frequency ratio.

## A sign check independent of the central band

Fit a constant prompt magnitude A, an arbitrary local common phase, and signed real oscillator weights G using the same fixed delay slope of 185 ns as in the central model. For each mode, H_j(f) = G_j f_j B_j /(f_j² − f² + i f B_j). This model permits one common phase rotation per window, so the signs refer to the prompt path in that window. It has no separate phase for individual modes. The windows do not constitute one global transfer function.

In 151–191 kHz, A = 1.109 and G = −5.848, −4.993 MHz/V, with repeat-4 RMS 0.166 MHz/V. In 280–313 kHz A = 1.087 and G = −0.730, −3.165 MHz/V, with RMS 0.323 MHz/V. These values check the ordering of poles and low-side zeros. For one oscillator the numerator is A times the denominator with its squared resonance frequency shifted by G f_j B_j / A. Thus G < 0 moves the zero below the pole. In the multimode case all the oscillators contribute to every zero. The signs cannot say whether electrical excitation or optical readout changes sign. Reversing the sign of a mechanical eigenvector reverses both overlaps, leaving the product unchanged.

## Files and reproduction

Run `python -B inventory.py` here. It reads the archived [December 11 fit](../../../eom_inverse_20261211/fit/fit_modes.py) and its source sweep. The original fit used repeats 1–3, with repeat 4 held apart. Root locations used to seed these checks are from the first three repeats. Different repeats at the same frequency do not test extrapolation, drift, the uniqueness of the mode count or how the geometry identifies a mode.

* [Root inventory](root_inventory.csv) gives signed widths and coordinates of every nominal noncentral root, including the extra, distant zero per band created by the affine background. The 503–582 kHz window uses the detailed seven-term model. The simpler two-term approximation describes the same data. Confidence is qualitative and refers only to response structure.
* [Removal tests](ablation.csv) preserve the other pole locations while re-estimating the complex amplitudes and background on repeats 1–3. Test error reductions are relative to the reduced model's squared error. The reported decay times are predictions from those fitted poles. They have not been measured in these windows.
* [Summary](band_checks.csv) reproduces all nominal repeat-4 errors and reports the new signed fits. [Signed fits](signed_local.csv) give the alternate model parameters including zeros computed as eigenvalues of the dynamics constrained to zero optical output. The upper-band constants are provisional.

## One joint model across three groups

Run `python -B joint.py` here to reproduce [the ten-mode fit](joint.pdf), [poles](joint_poles.csv), [zeros](joint_zeros.csv) and [test errors](joint_validation.csv). This is a separate check of the central model under a wider fit window. It uses the same oscillator formula over **151–313 kHz**, including the regions between all three groups, with one common real prompt term **1.03271 MHz/V** and a single fitted effective delay **239.61 ns**. The latter absorbs smooth analog phase slope and the tails of omitted modes. It does not include the RP feedthrough delay. The inferred values in this paragraph apply to the joint fit only.

The frequency seeds and width bounds come from the independent local empirical fits. Each modal weight starts at zero and may take either sign. With all initial weights instead set to +1 or −1 MHz/V the same signs and parameters are recovered to 0.001 in the tabulated units. All calculations use the measured complex response. For the display only, measured phases are shown on the nearest fitted phase branch. Shading marks the original 192–251 kHz fitting window.

Dec 11 repeat-4 RMS is **0.215 MHz/V** over 614 points, near the 0.225 MHz/V RMS difference between repeat 4 and the mean of repeats 1–3. Testing the same parameters on the Dec 10 averages gives 0.167 MHz/V RMS over 473 points, 414 of them in the central interval. This earlier sweep has different coverage and averaging. The experiment confirms the transfer shape far better than it can identify a particular elastic eigenvector.

The new fit places the right-half-plane zero at **s/(2π) = 4.431 + i219.336 kHz** with its conjugate. The earlier local fit gave 4.429 + i219.281 kHz. The real, signed weights of the 172–174 and 294–298 kHz modes are all negative. Within the central group they change from positive for the first three poles to negative for the last three. A complex right-half-plane zero in this model requires opposite signs. At p = x + i y for x > 0 and y > 0, the imaginary part of the undelayed resonance sum is

    −y Σ_j G_j f_j B_j (2x+B_j) / |p²+B_j p+f_j²|².

All factors inside the sum except G_j are positive. A zero therefore requires at least two nonzero weights of opposite signs. This is a restriction on this real-residue model. Frequency-dependent electronics or multiple independent delays could relax that restriction.
