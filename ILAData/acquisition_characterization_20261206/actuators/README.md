# Actuator modulation measurements, 6 December 2026

These are offline measurements from supplied I/Q records. No FPGA, helper,
notebook, or hardware configuration was modified. Generator amplitudes were
subsequently clarified to be display readings; voltage at the driven input was
not measured. Neither a simultaneous drive waveform nor a synchronized drive
phase was recorded, so only magnitudes can be estimated, not transfer phase or
polarity. This is two single-frequency tests, not a measured frequency response.

## Direct fast piezo: useful calibration at 500 Hz

`FastPiezoMod_ch0_D2_20261206_234951_394946.npz` contains a resolved 500.029 Hz
modulation with **1.207 MHz peak frequency deviation**. A separate fit to phase
with quadratic drift gives 1.195 MHz, agreeing within 1%. Six approximately
22.8 ms segments give 0.899–1.497 MHz peak (standard deviation 0.229 MHz). This
variability reflects nearby free-running laser noise, not a precision gain
measurement. A simultaneous fit including harmonics 1–5 gives 1.206 MHz
fundamental and <=4.61 kHz at any harmonic 2–5; this is encouraging but is not
an amplitude-linearity test.

For the stated generator display **100 mV peak-to-peak**:

- If 100 mVpp was delivered, |K_piezo(500 Hz)| ≈ **24.1 MHz/V**.
- If the generator assumes a 50 ohm load and the high-impedance input received
  200 mVpp, the gain is instead **12.1 MHz/V**.
- Approximately 19% segment-amplitude scatter is present in addition to that
  factor-of-two voltage ambiguity. There is no extra integrator in this direct
  modulation input according to the user.
- Do not extrapolate this one AC measurement to a guaranteed DC tuning range
  across the complete ±5 V input. A small slow voltage scan can establish that.

The beat sits at -20.27 MHz residual relative to the digital reference. Before
unwrapping, adjacent-sample complex products are derotated by this constant
frequency. This reduces phase increments >0.8 pi from 8.27% to 5 in 8.39 million.
The extracted slow frequency remains approximately -23.33 to -17.40 MHz; a
constant unknown alias offset would not change its 500 Hz modulation amplitude.
Amplitude is noisy but <0.1 times median only 51 samples out of 8.39 million.
A repeat with the digital reference near the mean beat would be preferable.

`FastPiezoMod_ch0_D4_20261206_235107_700831.npz` is **not a reliable absolute
calibration**. It has large near-Nyquist increments even after recentering
(6.13%), deep amplitude fades, and an inconsistent apparent modulation gain.
Software cannot undo the prior hardware averaging or identify arbitrary
integer aliases from this record. The stable-looking fitted 500 Hz line does
not rescue its gain calibration. Recenter the reference and use D2 or D3 again.

## EOM: no resolved 50 kHz calibration tone

All three distinct EOM records have healthy I/Q amplitude and substantial
sampling margin: roughly ±1.1 MHz single-step frequency at 7.68 MS/s, with no
large phase increments or deep fades. Thus failure to find a driven line is
not explained by phase-unwrapping failure or D5 aliasing in these records.

At the stated 50 kHz, fitted frequency deviations are only **265, 116, and
165 Hz peak**, comparable to stochastic coherent estimates. Searching ±5 Hz
finds statistically weak peaks with complex signal-to-noise ratios 1.6–2.3 and
inconsistent frequencies; these are NOT valid Hz/V calibrations. The plotted
50 kHz neighborhood has no resolved narrow line. Significant natural features
instead occur near 1.044 kHz and a drifting ~9.43 kHz harmonic family.

The input was described as 500 mVpp on the generator at the FALC output/Sirah
chain, with slow frequency lock still operating. User thinks FALC was off.
Check the actual sine at the Sirah input, with the intended enable state and
normal load, then repeat injection off/on and half/full amplitude. A missing
line does not establish that the EOM is intrinsically weak, nor provide a
reliable upper limit without establishing that drive voltage reached it.
The X-box value 22.7 is a software setting, reportedly the same across all
three records; it must not be interpreted as an amplifier voltage gain.

The files `EOMMod_ch0_D5_20261207_000308_201607.npz` and its `(1)` copy have
identical SHA256:
`7c2e21bfa63399b0e423d171c81ae32ae6b1c667e4023afa97969050849420f1`.
They are one record, not independent repetitions.

## Methods / outputs

`analyze_actuators.py` extracts adjacent-sample phase differences, recenters
before taking their argument, then averages the **frequency estimates** in
software. It does not average I/Q again before phase extraction. A sine/cosine
least-squares fit includes constant and linear drift; an independent phase fit
includes quadratic drift. The small software averaging attenuation at the
fitted frequency is corrected analytically. No hardware response is de-embedded.
Unrecorded drive phase prevents inference of a complex transfer function.

`actuator_results.json` contains raw fit outputs, quality flags, per-segment
amplitudes, conditional gain conventions, and the original capture metadata.
All gain-like EOM and D4 piezo fields are numerical fit diagnostics only; read
the `quality` field before using a value. The PNGs give amplitude, frequency
versus time, frequency-noise PSD, and the nominal drive neighborhood. Reduced
NPZs contain time/frequency traces and one-sided PSDs for combined figures.
