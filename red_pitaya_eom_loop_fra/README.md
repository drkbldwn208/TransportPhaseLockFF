# Red Pitaya equalizer and loop FRA on STEMlab 125-14 v1.1

Extract the deployment ZIP into one Jupyter folder and open **EOM_loop_FRA.ipynb**. Open the fast phase feedback before first programming. Both outputs start muted. Select the desired equalizer mode before engaging the lock.

## Wiring for the closed-loop sweep

| Connector | Connection |
|---|---|
| IN1 | Your optical mixer IF, as in the standalone equalizer setup |
| OUT1 | The FALC input normally driven by the equalizer, assumed NONINV here |
| OUT2 | Small swept sine to the other FALC input, assumed INV |
| IN2 | High-impedance tap on a tee **at the driven FALC INV input**, measuring the actual injected sine |

Keep the usual termination at each FALC input. Leave IN2 high impedance and keep its cable short where practical. If the tee or cable changes loading, that can change analog gain or phase. Use the mixer LO at the lock frequency. With this wiring the four connections stay in place for the complete closed sweep. The two simultaneous recorder columns are signed **[IN1, IN2]** at 15.625 MS/s after identical decimation. The probe DDS and converters share the board clock. Sweeping or muting the probe changes only OUT2.

IN1 → OUT1 uses the standalone equalizer, coefficients, converter channels, and pipeline. Matched bypass delays the digital path by 10 clocks (80 ns at 125 MHz). Filter mode adds the frequency-dependent phase of the three corrections. The board also has analog and converter delay; the 80 ns describes only the digital dry path.

## Measuring a physical loop gain

1. **Record directly in the locked configuration.** Select role `closed` with IN2 at the injection tee. The raw complex ratio M is the mixer voltage at IN1 divided by the simultaneously measured injection at IN2. This is a useful driven response on its own. IN1 samples the mixer upstream of the equalizer; the FALC receives the signal downstream of OUT1.
2. **Calibrate the equalizer in each mode used for loop gain.** With optical feedback open, temporarily disconnect the mixer from IN1, connect OUT2 → IN1 and leave OUT1 driving its normal load. Move the IN2 tap from INV to the loaded OUT1/NONINV node and take a `through` sweep. This records M_cal = IN1 / IN2 when IN2 sees the output of the equalizer. Match the frequency grid, mode, jumpers, and the reference tap cable. Restore the live wiring for the closed sweep. The stored through may be reused for that wiring and mode.
3. **Recover the complex return.** For equal differential FALC input gains, T = M_closed / M_cal is the NONINV voltage divided by INV voltage. With negative feedback and the indicated injection, S = 1 − T and L = T/S. The measured calibration includes the physical OUT1 conversion, input-channel mismatch and the installed equalizer. A shared sample clock alone does not remove their phase. At high return gain T approaches 1 and subtraction can leave S unresolved. A separate branch driven from elsewhere in the system affects the interpretation of the measured return.
4. **Optional electrical bypass/IIR check.** With optical feedback open, split OUT2 to IN1 and IN2 at the same physical node. Take a `split` sweep with the same mode and ADC ranges as the through. M_split / M_cal gives the loaded electrical voltage transfer of IN1 → OUT1, with the differential ADC response removed. The slope of unwrapped bypass phase against frequency gives total delay: τ = −(dφ/df)/(2π). Compare filter vs bypass under the same loads.

The notebook offers 150–600 kHz with finer sampling at 204–216 and 294–302 kHz. Check first at 200 kHz, then halve the modulation to test linearity. Around a narrow feature allow several decay times before acquisition; a starting settle time is 5/(π × linewidth in Hz). Reverse the scan to check for drift. Each CSV records the mode, channel ranges, complex data and flags. The old digital-reference through files use different units and geometry.

## Optional optical actuator measurement

For the earlier **open-loop** optical actuator sweep, use different wiring. Keep the FPGA frequency lock, open the fast FALC feedback, connect OUT2 → IN1, OUT1 → actuator amplifier and mixer IF → IN2. Set the optical mixer LO about 2 MHz below the beat for the example sweep. IN1 now supplies the physical drive reference and IN2 is the optical response. The equalizer acts at the modulation frequency. The notebook saves complex rad/V and Hz/V referred to the actual IN1 voltage. Any correction for independently measured differential detection delay must preserve the equalizer and actuator delay being characterized.

## Build

Run Vivado 2024.1 from a fresh scratch directory with `vivado -mode batch -source /absolute/path/to/red_pitaya_eom_loop_fra/build.tcl`. The script uses the sibling projects' equalizer, converter RTL, recorder and board constraints. The register map and routed timing are in `overlay/build_info.txt`. Bit 3 of eq_control input channel 2 identifies this physical two-ADC routing. The measurement helpers check it before enabling the tone.
