# EOM unity feedback for STEMlab 125-14 v1.1

This PYNQ image lets you compare the December 8 three-section equalizer with two new filters while keeping the same signal path and converter clocks. All three have positive, near-unity DC gain. Use the RP on the mixer side of the FALC. The two new filters target the custom intermediate electrode amplifier with **FLI 9 only**.

## Start the comparison

1. Open fast feedback and reduce the FALC gain. Keep the usual slow RFSoC frequency lock. Use the normal beat LO, no sweep. Keep the offload settings fixed for the comparison.
2. Connect the terminated mixer IF to IN1 on the LV ±1 V range. Use one 50 Ω termination. Connect OUT1 to FALC INV as before. MAIN drives the custom 2× preamp and the intermediate amplifier. OUT2 is an independent test tone, zero at boot. No change to the fast electrode is required.
3. Extract the entire ZIP together. Start a fresh notebook kernel in the extracted directory and open [EOM_unity.ipynb](EOM_unity.ipynb). Set `program_board = True` for the first cell once, then return it to `False`. Programming mutes both outputs. On a new load the helper should report profile `restored`, mode `mute`.
4. For a direct comparison with the original RP, choose `profile = "legacy"` and `mode = "filter"` in the second code cell. For the new design choose `"restored"` instead. Check the profile, mode and busy flag before engaging feedback. Keep the same restoring polarity. Never carry the former Balanced gain into this image. Open feedback before switching profiles. A switch mutes OUT1 for at least 524 µs and clears the active filter state.
5. Check `ctrl.status(ol)` before muting. The clip flag reports digital OUT1 saturation only. Check the actual mixer fringe amplitude, FALC MON centering and downstream amplifier headroom independently. Use the same analog gain first, then optimize each separately. Repeat 250 ms RFSoC records with D4 and no probe. Save FALC settings and the upstream lock state. Track the carrier fraction, signed full turns per second and the 1.043 kHz FM amplitude together.

The notebook defaults to read-only attachment. Its optional FRA cells require a fresh through calibration for that profile and mode. For the old hardware baseline without any RP, connect the mixer directly to the FALC. RP bypass still adds the converter and logic latency.

## What changes with profile

All table entries are **voltage ratios to the latency-matched bypass** from the quantized coefficients. Balanced is shown for comparison only. The [gain plot](commissioning/gain.png) and [complex response table](commissioning/response.csv) show the frequency dependence.

| Frequency | Previous Balanced | Legacy | Restored | Damped |
|---|---:|---:|---:|---:|
| 1.043 kHz | 0.042 | 1.000 | 0.994 | 0.990 |
| 20 kHz | 0.039 | 1.000 | 0.567 | 0.549 |
| 50 kHz | 0.180 | 1.000 | 0.882 | 0.798 |
| 90 kHz | 0.119 | 1.000 | 0.957 | 0.876 |
| 175 kHz | 0.035 | 0.990 | 0.389 | 0.399 |
| 213 kHz | 0.017 | 1.008 | 0.230 | 0.230 |
| 298 kHz | 0.022 | 0.255 | 0.650 | 0.578 |
| 350 kHz | 0.142 | 0.963 | 0.958 | 0.875 |
| 528 kHz | 0.208 | 0.988 | 0.950 | 0.520 |
| 674 kHz | 0.350 | 0.991 | 0.751 | 0.371 |

- **Legacy** uses the original quantized three-pole-pair transfer including the dip at 297.86 kHz. The new arithmetic carries rounding remainders, so individual codes can differ from the 2026-12-08 image.
- **Restored** recovers the feedback voltage near 1 kHz without cancelling the internal modulation or modifying its feedforward. Gain dips near 20 kHz to allow about 22° lead at 30 kHz. Gain is slightly above unity around 100–150 kHz. It stays below 0.242 across 205–225 kHz including the former 213 kHz shoulder. It gives up some attenuation at exactly 298 kHz. Watch 150–195 and 290–320 kHz when raising gain.
- **Damped** further reduces drive in the 500–900 kHz band. Try this if the upper bump returns. It adds phase lag in other bands, so reduce the FALC gain and tune again.

## Analog gain and limits

The old FLI 9 recordings say “higher FALC gain” without a calibrated setting. Measure the loaded MAIN amplitude divided by the amplitude at INV, using a small 200 kHz test tone directly at INV with fast feedback open. Keep the RP out of that ratio. MON amplitude and RFSoC I/Q counts are separate quantities.

For **Restored with FLI 9** an initial, model-based trial is **0.05 → 0.10 → 0.15 → 0.20 V/V** at 200 kHz, provided the mixer slope is near 0.18 V/rad and the known polarity and preamp are unchanged. For 0.10 V/V, 40 mVpp at INV would produce 4 mVpp at loaded MAIN. If the measured mixer slope has increased, scale the trial gain down in proportion. Stop on growing sidebands, increased windings, clipping or sustained MON excursions. Recheck gain before returning to Legacy or Damped. This ladder is specific to Restored.

The [loop calculation](commissioning/gain_screen.csv) checks a family of optical sweeps, the ringdown drive points, and ±500 Hz shifts of the main feature. It assumes the earlier measured FLI 9 MON response represents loaded MAIN, mixer slope 0.18 V/rad, loaded RP bypass 1.036 V/V and 219.65 ns delay. The calculation requires distance from −1 of at least 0.5 over the gain ramp, allowing +2 dB and ±(10° plus 20 ns). It also requires return magnitude ≤0.25 from 205 to 225 kHz. Restored passes those numerical tests up to about 0.26 V/V. The tightest cases for Legacy and Damped are at the 30 kHz measurement boundary. These are conservative model checks at the available frequencies. They omit the slow lock, frequencies below 30 kHz, and the response beyond the measured range. The dense fitted grid ends at 580 kHz and individual sweeps extend to 800 kHz. The FALC proxy holds its endpoint values outside its 50–580 kHz calibration. The actual lock can still peak or lose capture. No on-board test has been performed for this release.

## Hardware checks

The 125 MHz direct path has ten clocks of digital latency. Four samples are averaged per correction update at 31.25 MHz. Each parallel mode computes a damped complex exponential and contributes its real component. The correction is held for four clocks. Digital bypass and filter use the same direct path. The front end and independent OUT2 probe plus paired IN1/IN2 capture are retained. The live identity is 0x358 in bits 15–6 of `falc_control.read(8)`. The helper rejects the older Balanced ID.

[RTL checks](validation/rtl_checks.json) compare every output sample and sticky clip bit with the fixed-point recursion and check 214 tones for each profile. [Headroom](commissioning/headroom.csv) includes conservative arbitrary-waveform input bounds. The smallest unclipped bound across profiles is 2041 ADC counts peak including offset. A ±0.18 V input on the nominal LV range is about ±1475 codes. Inputs above the bound may still work, so check actual clipping.

[Build report](overlay/build_info.txt) lists timing. The board constraints omit external output delays for the 18 DAC pins. Packaging compares both reported clock-to-pin corners against the prior loop FRA. These values agreed to the reporting precision. A loaded loopback measurement remains the check for actual converter polarity, gain and delay.
