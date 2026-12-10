# EOM resonance compensator for STEMlab 125-14 v1.1

This is a standalone PYNQ overlay for the original XC7Z010 board. Signal flows from IN1 to OUT1 continuously. OUT2 is zero. The optical FRA runs on a separate overlay. The two overlays use the same converter pinout, adapters and clocks. Loading either bitstream replaces the other on that board.

## First measurement

Open the fast optical feedback loop. Connect mixer IF to IN1 with the LV (±1 V) jumper and one 50 Ω termination at IN1. Connect OUT1 to the usual 50 Ω FALC mixer input. FALC MAIN drives the custom preamp directly to retain its full drive range. Use high-impedance scope taps on these terminated nodes. In bypass, compare the fringe amplitude, sign and DC midpoint with the direct mixer connection. For a swept electrical check, substitute a small generator sine for the mixer. Mixer-side placement applies the equalizer and converter delay to every branch downstream of that mixer signal. Check OUT1/IN1 amplitude, sign and phase with the actual load. Compare the electrical response in bypass against a cable and in filtered mode against bypass. In the latter ratio look for about −7.3 dB at 207.62 kHz, −5.8 dB at 209.51 kHz and −11.6 dB at 297.86 kHz. Verify headroom around 295 kHz, where the filter has up to 4.7 dB gain. Keep IN1 and OUT1 in range. Output clipping is sticky until mute; the status bit covers the digital output only.

Extract the ZIP into one Jupyter folder and run this there. Loading programs the board with OUT1 muted. Change modes between measurements with the fast loop open. The three sections are fixed in this build.

```python
from pynq import Overlay
ol = Overlay("eom_equalizer.bit")
eq = ol.eq_control
eq.write(0, 1)             # latency-matched digital bypass
# eq.write(0, 2)           # apply all three sections
# print(bool(eq.read(8) & 1))  # has OUT1 clipped?
# eq.write(0, 0)           # mute OUT1 and clear the clip flag
```

Recheck the optical transfer with the equalizer in circuit and the slow lock engaged before raising fast-loop gain. A second signal source and acquisition instrument can measure this while the equalizer is running.

## Measured and predicted response

The 290–310 kHz fit uses a complex constant background and one stable conjugate pole and zero pair. The pole center is 297.861 kHz with 1.333 kHz full width. The zero center is 295.882 kHz with 1.637 kHz full width. Separate forward and reverse fits place the pole at 297.842 and 297.882 kHz. The complex RMS residual is 0.141 MHz/V, versus 1.134 MHz/V for a straight complex trend and 0.112 MHz/V for half the forward/reverse difference. The two-mode fit from the earlier doublet scan put poles at 207.619 and 209.508 kHz. The hardware coefficient list and the software fit results distinguish the measured plant from the intentionally broadened inverse poles.

| Drive (kHz) | Measured plant (MHz/V) | Predicted equalized plant (MHz/V) |
|---:|---:|---:|
| 207.60 | 3.60 | 1.54 |
| 208.50 | 2.19 | 1.41 |
| 209.70 | 3.08 | 1.58 |
| 213.00 | 2.56 | 2.58 |
| 298.00 | 3.46 | 0.88 |
| 300.00 | 2.17 | 1.10 |

The shoulder at 213 kHz remains significant. Recheck 211–220 kHz with the equalizer and actual electronics before choosing a new crossover. The open-loop actuator data alone do not establish closed-loop margin.

## Filter and delay

The first two numerator pairs use the doublet pole locations from the local two-mode fit. Their denominator centers use the local fitted zeros. The third section uses the stable pole and zero from the 290–310 kHz fit to the new scan. Each denominator width was broadened to limit amplification of the optical dips. See `design.py` for the center frequencies, widths and matched-z mapping. A far, model-dependent background zero is omitted. The optical gain and phase prediction uses the measured response at each frequency, including structure outside the fit bands.

IN1 has a full-rate dry path and a narrow correction in parallel. Only the correction is averaged by four, updated at 31.25 MS/s, and held for four clocks. The implementation decomposes the three-section cascade into three parallel complex poles and a small direct correction, using signed 18-bit coefficients and 25-bit states. The baseband correction includes the boxcar and hold frequency responses. The design targets baseband servo signals; avoid appreciable input energy near multiples of 31.25 MHz that could alias into the correction. The dry path is aligned to the correction and both modes have an 80 ns core delay measured from the input sampling edge to the core output register. Board ADC, DAC, adapters and cables add delay. The gain/phase response of the filter itself is additional and varies rapidly near each mode.

## Reading the RTL

Start in `eom_equalizer.v` and follow one signed sample from `adc_counts` to `dac_counts`. All logic runs on the rising edge of one 125 MHz clock. `sample_phase` counts 0, 1, 2, 3. Its comparisons are clock enables. Every enable refers to the phase **before** the rising edge.

1. `adc_sum` collects the first three IN1 samples. On phase 3, `average_q9` takes their sum plus the fourth sample, multiplied by 128. The numeric value equals 512 times the four-sample mean. For a constant +100 ADC codes expect `average_q9 = 51200`.
2. `lower_doublet_mode`, `upper_doublet_mode`, and `high_frequency_mode` each update one complex state in `complex_mode.v`. At each **31.25 MHz** update, the equation is `state_next = pole * state + drive_gain * average`. The imaginary state provides the quadrature component of the recursion. Only its real part goes into the output sum.
3. `doublet_sum_q9` adds the first two modes. `high_and_direct_q9` adds the third and the small direct correction. One clock later `correction_q9` takes their sum and holds it for four fabric clocks. The small direct correction is part of the partial-fraction expansion; the full-scale broadband signal travels separately through `input_delay`.
4. `command_q9` selects zero, delayed IN1, or delayed IN1 plus the correction. `dac_counts` applies the limits and rounds to 14 signed bits. Both bypass and filter use delay tap 8. With one isolated input impulse in bypass, the output code appears ten rising-edge intervals after the edge that sampled IN1 at the core.

### Follow one correction sample in simulation

Call the phase-3 edge that finishes a group of four samples edge 0. The same edge also sums the modes from the **preceding** group. Multiple groups overlap in the pipeline.

| Edge | Phase | Value from this group available just after the edge |
|---:|---:|---|
| 0 | 3 | `average_q9` |
| 1 | 0 | Six products in each oscillator, including `drive_real_product` |
| 2 | 1 | `rotated_real`, `rotated_imag`, and the aligned input-drive terms |
| 3 | 2 | `state_real_q9` and `state_imag_q9` commit |
| 4 | 3 | `doublet_sum_q9` and `high_and_direct_q9` |
| 5 | 0 | `correction_q9` updates |
| 6 | 1 | `command_q9` includes this correction in filter mode |
| 7 | 2 | `dac_counts` includes this correction |

The first corrected output sample and the baseband delay describe different things. The input averaging window is centered 1.5 clocks before edge 0. Holding the correction for four output clocks places its output center 1.5 clocks after edge 7. The interval between centers is ten clocks, matching the broadband path.

### Coefficients, widths and readback

`design.py` starts with three numerator/denominator pairs specified in Hz. It forms the cascade on paper, normalizes DC gain, and expands it into parallel poles. Each instance takes four signed integer coefficients from `modes.vh`. Divide by 131072 to recover the real and imaginary parts of the digital pole and its drive coefficient. The oscillator rotates at the **compensator denominator** frequency. The rejection at the plant pole comes from summing the correction with the broadband path. Edit `SECTIONS` and regenerate the header to change the filter.

| Signal | Signed representation | How to interpret it |
|---|---|---|
| `adc_counts`, `dac_counts` | 14-bit integer | −8192 through +8191 converter codes |
| `average_q9`, oscillator states | 25 bits, 9 fractional | Divide by 512 for ADC-code units |
| Oscillator products | 43 bits, 26 fractional | 25-bit state × 18-bit coefficient |
| `rotated_real/imag` and input-drive registers | 44 bits, 26 fractional | Guard bit for rotation sum/difference |
| `correction_q9`, `command_q9` | 28 bits, 9 fractional | Divide by 512 before comparing with a DAC code |

The state update removes 17 fractional bits by adding half an LSB and arithmetic-shifting. The direct correction uses an arithmetic shift alone. At the DAC, the pre-rounded command is checked against the rails; an in-range value is rounded to the nearest code, with ties toward positive infinity. The state-bound check in `check_rtl.py` uses the quantized pole radius and drive coefficient for each mode and the full allowed ADC input.

GPIO channel 1 at byte offset 0 selects the mode. Channel 2 bit 0 at offset 8 reports sticky digital clipping. Mode 0 mutes and clears the flag once pending commands drain. Mode 1 selects matched bypass, mode 2 selects the filter, and reserved mode 3 mutes without requesting a flag clear. Mute and bypass both keep the oscillator state tracking the input. Reset clears the states. Allow the input delay line to fill after reset before enabling output. GPIO reads do not expose intermediate waveforms.

For waveform debugging in XSim, inspect `/tb/dut/sample_phase`, `average_q9`, `lower_doublet_mode/state_real_q9`, `lower_doublet_mode/state_imag_q9`, `correction_q9`, `command_q9`, `dac_counts` and `clipped`. Use signed decimal radix for sample and state signals. For a bypass mismatch, check the ten-clock sample alignment first. For a filter-only mismatch, find the first stage in the table that disagrees. For clipped spectra, check both the sticky flag and the raw analog input level.

## Reproduce

Run `python design.py` to regenerate `modes.vh`. From a new scratch directory run Vivado 2024.1 with `vivado -mode batch -source /absolute/path/to/red_pitaya_eom_iir/build.tcl`. Outputs go under `overlay/`. The sibling `red_pitaya_eom_fra` directory supplies the board-level sources.

From a simulation scratch directory generate stimulus with `python /path/to/check_rtl.py stimulus`, compile `complex_mode.v` and `eom_equalizer.v` with xvlog and the include directory set to its source directory, and compile `test_equalizer.sv` with `xvlog -sv`. Run `xelab -timescale 1ns/1ps tb -s sim`, `xsim sim -runall`, and `python /path/to/check_rtl.py verify`. The test covers the bypass delay, nine tones, clipping and muting. The state bound assumes a legal signed 14-bit ADC sample.

To reproduce the fit and figure run `python fit_and_plot.py doublet_combined.csv new_forward.csv new_backward.csv` with the three measurement files. The predicted phase includes the digital core delay. Absolute connector-to-connector phase and achieved closed-loop performance require measurement on the board.
