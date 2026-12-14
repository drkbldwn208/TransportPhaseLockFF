# Clocked inverse-filter preview

This candidate replaces only the equalizer core of the STEMlab 125-14 v1.1 combo overlay. IN1 supplies signed 14-bit mixer samples at 125 MS/s. OUT1 carries the corrected signal. The recorder and OUT2 injection path belong to the surrounding combo overlay. Mute, bypass, filter selection and sticky output clipping use the existing interface.

## Signal processing

The dry path delays each ADC sample by ten sample intervals (80 ns), matching the previous equalizer. Four ADC samples are averaged for each 31.25 MHz correction update. The inverse supplied in `../inverse_sos.csv` is decomposed into a delayed unity term, a direct correction and parallel damped oscillators. All mode outputs reach the same summing register on each update. Adding more modes therefore does not add a pipeline delay per resonance. The full connector-to-connector analog latency also includes the board’s converter/adapter delay.

Each mode stores the real and imaginary parts of a single state with nine fractional bits in a signed 25-bit register. The recurrence is

    u[n] = u[n-1] + (p - 1) u[n-1] + b x[n].

Here x is the current four-sample ADC average. The real part contributes to the DAC command. Encoding p−1 uses the signed 18-bit coefficients efficiently when the pole lies close to the unit circle. A fixed power of two scales the pair of coefficients for p−1, and a separate power of two scales the two components of the input residue b. The selected scale, signed mantissas, and state headroom adjustments are listed explicitly in `candidate_modes.svh`. The state evolution never uses a divider.

Three registered multipliers per mode compute the real products on phase 0 and the imaginary products on phase 1. A registered sum separates the products from the final rounding. The real state updates on phase 2, just before the output sum is sampled. The imaginary state updates on phase 3, before the next sample begins. A saved signed fractional remainder is carried to the next update of each component. The two-tier sum uses 36 signed bits with nine fractional bits until the final DAC round and saturation.

`modal_design.py` checks the radius of every quantized pole, bounds each oscillator for any legal bounded ADC input including coefficient and rounding truncation, and checks headroom of the wide final sum. A 14-bit DAC still clips if the *requested physical* command exceeds full scale. The peak sine headroom figure in `rtl_metrics.json` is for one tone at a time; multitone headroom depends on crest factor.

## Reproduce the preview

Run from the repository root with NumPy, SciPy and Vivado 2024.1 simulation tools. This compiles and simulates the individual equalizer, with no hardware access.

    python ILAData/eom_inverse_20261211/rtl/simulate.py

The testbench uses a signed random bypass sequence, a coherent multisine spanning the measured frequency bands, a near-full-scale sine at the filter’s gain maximum, subsequent zero input with the filter still running, and mute. `rtl_response.csv` gives complex gain at each excited tone. The reference is a sample-matched bypass, with the common 80 ns core delay removed. The quantized linear prediction includes the four-point averaging and hold. The RTL output includes input/output quantization, integer state rounding, the summing registers, and the final DAC rounding. Fit uncertainty and the inferred optical response are separate.

Optional resource estimation synthesizes the equalizer alone. Run Vivado from a scratch working directory.

    vivado -mode batch -source /absolute/path/to/rtl/check_resources.tcl -tclargs /absolute/path/to/rtl /absolute/path/to/rtl

The resulting timing estimate uses an 8 ns constraint and estimated interconnect. Full-system timing and board measurements are necessary before this design can be treated as a deployed loop filter.


## Results for the December 11 candidate

The 18-mode design used coefficients with SHA-256 `4d80f324dcf55f58c36f7a213ebb5bd0f80730b67a8f5e7b34549bae4d104a6f`.

| Test | Result |
| --- | --- |
| Direct sample-to-sample bypass delay | 10 ADC clocks, 80 ns |
| Clocked multisine | 472 lines from 1 kHz to 1 MHz, 21.04 ms of total simulation |
| Simulated fundamental relative to the quantized linear model | Maximum error 0.00143 dB and 0.00654° |
| Quantized linear model relative to the floating-point target | Maximum error 0.023 dB and 0.122° on a 20 Hz grid from DC to 1 MHz |
| Largest quantized pole radius | 0.999925, corresponding to 425 µs amplitude decay time |
| Conservative internal state bound over every full-range input | 30,165 codes, signed state capacity 32,768 codes |
| Worst-case sinusoidal DAC output headroom | At 167.32 kHz the +8.55 dB correction allows about 3,061 peak ADC codes with matched full-scale voltages |
| Simulation stress tests | Multisine with peak input of 5,200 codes passed unclipped. Near-full-scale sine at the gain maximum asserted the clip flag. Late zero-input output settled to exactly zero DAC codes. |
| Standalone equalizer synthesis, XC7Z010-1 | 55 DSP48s, 3,893 LUTs, 2,525 registers, zero BRAM |
| Estimated standalone 125 MHz setup/hold slack | +0.896 ns / +0.199 ns before place and route |

The 80 ns core delay is included in the earlier approximately 220 ns connector-to-connector bypass measurement. Add the latter once when combining the equalizer ratio with an optical transfer measured directly from electrode drive to mixer output. Frequency-dependent phase contributed by the equalizer itself is already present in `rtl_response.csv`.
