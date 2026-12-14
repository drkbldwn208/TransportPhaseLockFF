# Can the two electrodes excite the same set of modes?

The December 13 optical sweeps support **five common response shapes** in 195–235 kHz. The small electrode reproduces much of the shape seen through the intermediate amplifier. This weighs against the custom amplifier being the only source. The high-voltage electronics stayed connected in the small-electrode experiment, so common loading and coupling remain possible.

![Mode overlap and direction checks](overlaps.png)

## Fit

The scans used the custom ±150 V preamp input at 20:15, direct ±15 V excitation at 20:43, and Sirah X-box 50.6 at 21:36. Each scan has 87 frequencies, two repeats in each direction, and a complex optical frequency response H in MHz per volt at the measured input. The electrical gain between that input and the actual electrode is unknown.

At positive Fourier frequencies in kHz, use the local model

\[
H_k(f) = A_k e^{(a_k+i b_k)(f-215)/20}
\left[1+\sum_j r_{kj}\frac{f_j B_j}{f_j^2-f^2+iB_j f}\right].
\]

The December 11 optical fit supplies all six centers and widths. The path-dependent complex gain at 215 kHz and the two real slopes absorb smooth electrical differences and any smooth optical background. The dimensionless weights are real and may take either sign. A mode contributes minus i times its weight at its center, relative to the prompt term. Its sign reflects the product of electrical excitation and optical readout relative to the prompt response. Normalizing by the prompt removes the overall wiring sign. The electrical and optical overlaps cannot be factored independently from these data.

[Weight ranges](overlaps.csv) span six refits using upward, downward or combined data and either equal weight per frequency or spacing-weighted least squares. These ranges measure sensitivity to the analysis choices. They have no coverage-probability interpretation.

## Independent checks

- Fit the two upward records at each frequency, predict the two-record downward mean, then swap directions. Pool the errors and divide by the RMS of the held means. The [full-model errors](ablation.csv) are 12.2%, 10.9%, 6.8% for custom, direct and Sirah. Omitting any one of the five in-band modes and refitting the remaining amplitudes and smooth factors raises the error to at least 22.8%. Omitting the out-of-band 239.29 kHz term changes the errors by less than 0.1 percentage point. Its sign on the small-electrode path is unresolved. These tests evaluate particular fixed response shapes. They do not establish a unique mechanical eigenmode assignment.
- For a [model-independent comparison](direct_comparison.csv), replace the bracket with the measured custom complex response. Fit a smooth multiplicative factor to each of the other two responses. Use complex residuals throughout, avoiding division by a noisy minimum. For the direct electrode the RMS discrepancy is 6.73% against a rough repeat-noise estimate of 6.32%. For Sirah the corresponding numbers are 6.84% and 4.18%. Some extra Sirah variation is visible around 213 kHz. The repeat estimate adds the two scaled variances of the four-record means under independence. Drift, correlations, uncertainty in the custom template and four fitted nuisance parameters limit this comparison.
- A scaled copy of the intermediate optical path gives almost the same local mechanical-to-prompt ratios for the small electrode. Subtracting the two responses to cancel a shared mode could therefore remove much of the desired prompt tuning. A difference of a few percent should be tested with simultaneous measurements before relying on it for control.

Run `python -B overlap.py` in this directory to rebuild the CSVs and figure with NumPy, SciPy, pandas and Matplotlib. The script reads the lab checkout's original optical scans and the December 11 mechanical coefficients.
