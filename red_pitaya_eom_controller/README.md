# Intermediate EOM feedback with FLI 9

This Red Pitaya STEMlab 125-14 v1.1 image shapes the mixer phase error before it reaches the analog FALC. The measured custom preamp, high-voltage amplifier and intermediate EOM electrode are the plant used for this design. The filter and delayed bypass run on physical **IN1 → OUT1**. OUT2 is an independent test tone. The board starts muted.

## Bring up the lock

1. Extract the deployment ZIP into one directory on the Red Pitaya. Open `EOM_intermediate.ipynb` there. Open fast optical feedback before downloading the overlay. Leave the slow frequency lock at its working setting.
2. Connect mixer IF → IN1, OUT1 → FALC INV, FALC MAIN → custom preamp → high-voltage amplifier → intermediate EOM electrode. Use the input range and single mixer termination from your previous measurement. The modeled calibration uses the LV ±1 V ADC range. Keep the same fast-electrode termination and restoring polarity.
3. Set FLI 9, with FLD and other optional shaping flat. With feedback open, use a small 200 kHz sine to set the FALC gain. Measure the loaded MAIN voltage divided by the voltage **at the FALC input** in V/V. Start near 0.7 V/V. The model used 1.13 V/V. The X-box, RP attenuation and downstream preamp gains are separate.
4. Select filter, reconnect feedback, and compare against the previous configuration at the same operating point. Record undriven I/Q for phase noise, winding rate and carrier fraction. The notebook also measures closed-loop sensitivity using the spare FALC input. Increase analog gain only while those measurements improve. Open feedback before changing between filter and bypass. Check sticky clipping after a shot.

## Digital and modeled response

The FPGA sums a delayed full-rate signal and five parallel IIR mode contributions. The pole states update at 31.25 MHz on a four-sample average. The feedthrough and delayed bypass use the same ten-clock digital latency at 125 MHz (80 ns). The frequency-dependent phase of the filter adds to the bypass phase. The loop model used the prior measured connector-to-connector bypass delay of 220 ns. Measure that delay on this board for a precision phase-margin budget.

The design uses a broad cut at 210 kHz (15 dB relative to the surrounding shaping) and a second at 336 kHz (18 dB). It includes a lead zero at 13.5 kHz and pole at 329.4 kHz, low-frequency gain recovery near 9.8 kHz and roll-off near 1.91 MHz. The intent is to improve integrated residual phase noise while limiting sensitivity peaks across the measured plant and its uncertainty. The 336 kHz section shapes the composite response over a band. Its center is a controller parameter and carries no physical mode identification.

| Test frequency | Expected filter/bypass voltage gain |
|---|---:|
| 50 kHz | −17.1 dB |
| 100 kHz | −11.5 dB |
| 175 kHz | −12.0 dB |
| 210 kHz | −20.7 dB |
| 300 kHz | −8.7 dB |

For one measured slow-lock-only record, the linear model gives 1.072 → 0.941 rad RMS over 30–300 kHz and 0.512 → 0.445 rad over 50–300 kHz. Some of the 100–300 kHz band gets slightly worse. A sinusoidal mixer simulation gives about 1 rad over 30–300 kHz. These estimates apply to the custom amplifier and the recorded operating point. The design supplies a testable improvement, with considerable noise still above a 0.1 rad target.

## Files and diagnostics

- `EOM_intermediate.ipynb` downloads or attaches, selects the operating mode, and optionally measures closed-loop response.
- `eom_intermediate/` contains the PYNQ control and paired ADC capture functions. The recorder streams IN1 and IN2 at 15.625 MS/s each.
- `overlay/` contains the matched bitstream, HWH and post-route reports. The unique status word in `falc_control` verifies the running design.
- `validation/rtl_bode.csv` gives simulated filter gain and phase relative to delayed bypass. `rtl_checks.json` gives the integer RTL regression results.
- In the source project, `coefficients.py` derives the fixed coefficients, `rtl/falc_equalizer.sv` sums the parallel sections, and `build.tcl` builds for xc7z010clg400-1. Each mode keeps updating through mute and bypass. The final DAC command saturates at the 14-bit rails. Mute clears the sticky clip flag.
