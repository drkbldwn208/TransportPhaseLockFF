# FALC trials with the 22-mode Red Pitaya controller

Start with **balanced**, the FALC shaping switches flat, and **0.75 V/V** at 200 kHz. Keep the RFSoC frequency lock on. Use the existing custom preamp and intermediate electrode. Record the upstream lock gain, optical beat power and MON-to-piezo offload setting so they stay fixed between comparisons.

## Set the gain and verify polarity

1. Open fast feedback for setup, loading the overlay and profile changes. Changing profiles briefly mutes OUT1. Keep the normal mixer termination and LV ADC range. Keep the fast electrode in its previous state.
2. With the feedback path open, inject a small 200 kHz sine directly at FALC INV. Measure the **loaded MAIN amplitude divided by the amplitude at the INV connector**, keeping NONINV at zero. For 20 mVpp at INV, 15 mVpp at MAIN means 0.75 V/V. The generator display, MON scaling, RP filtering and preamp gain are separate. At 200 kHz, balanced passes only 0.0412 times the delayed bypass voltage. Including this attenuation in the gain calibration would overdrive the loop.
3. Restore mixer IF → IN1, OUT1 → FALC INV, MAIN → preamp. Retain the known restoring mixer slope and offload polarity. All three RP profiles have positive DC gain. The model uses positive optical FM for positive preamp drive and subtracts INV from NONINV. With this convention a positive phase perturbation must decrease the physical beat frequency near the locked zero crossing. Check for suppression at 40–50 kHz after capture. A mixer can select the opposite zero crossing if its input sign changes.

## Try one change at a time

| FALC configuration | Trial MAIN/input gains at 200 kHz | What to watch |
|---|---|---|
| All shaping flat | 0.75 → 1.5 → 2.2 → 2.6 V/V | Start here. Compare 30–50 and 300–380 kHz against 110–175 and 500–560 kHz. |
| SLI upper corner near 1–2 kHz, others flat | Start one step below the working flat gain | Check MON centering, winding rate and new motion below 10 kHz. |
| SLI upper corner near 5 kHz, others flat | Repeat the preceding comparison at matched gain | Try only if the lower corner helps. Watch for interaction with the piezo. |
| FLI 9 alone | Reduce gain first, then 0.3 → 0.5 → 0.7 V/V | Separate comparison. Check 60–65 kHz before raising gain. |

The SLI model uses a finite 36 dB shelf. A 2 kHz corner adds 7 dB at 1 kHz and 3.8° lag at 30 kHz. Its effect on 300–380 kHz is tiny. [Leese, Table 4.2](https://oro.open.ac.uk/105404/1/Final_Thesis_Tim_Leese.pdf#page=114) reports SLI switch 1 at 5 kHz and FLI 9 at 37 kHz on one FALC. Check your switch chart or locate the SLI upper corner by measuring the switched/flat ratio, about +3 dB there. Do not assume that a frequency in kHz equals a switch number.

### If the proportional setting barely captures

The RP balanced filter has 0.0428 V/V digital DC gain. If the mixer gives 0.18 V peak and the measured bypass gain stays near 1.036 at low frequency, MAIN can deliver only about 6 mV peak of slow correction at 0.75 V/V and 21 mV peak at 2.6 V/V with a flat FALC. Multiply these voltages by the measured low-frequency Hz/V at the preamp input to estimate the steady detuning the EOM can cancel alone. This estimate does not predict dynamic capture. The slow frequency lock and piezo are still needed. If MON stays small while the phase winds slowly, try the 1–2 kHz SLI setting next. Verify its corner and confirm that the offload remains damped.

## Decide whether to continue

After each change, check for RP clipping before muting. Compare undriven I/Q with matched settings. Stop increasing gain if slips, peaking or clipping increase. During a stable lock, use a small injection at NONINV and a fresh through calibration **for the same profile**. The normalized complex tracking ratio is T, and the predicted rejection is −20 log₁₀|1−T|. This assumes matched INV and NONINV transfers apart from sign. Negative rejection means peaking. Check at 40, 60, 90, 130, 175, 208, 213, 219, 225, 300, 350, 359, 528 and 555 kHz, then resolve any local peaks. Through calibration can be weak at deep filter minima. Treat flagged points as unresolved.

At 2.6 V/V with the modeled 2 kHz SLI the predicted band medians favor different profiles.

| Profile | 30–50 kHz rejection | 300–380 kHz rejection |
|---|---:|---:|
| balanced | 6.0 dB | 1.4 dB |
| low | 7.6 dB | −0.8 dB |
| upper | 4.0 dB | 2.7 dB |

Try **upper** if the broad 359 kHz bump dominates, or **low** if 30–50 kHz dominates. The modeled 5 kHz SLI is also compatible with all three profiles above 30 kHz. The measured FLI 9 MON response, used as a proxy for MAIN, lowers the calculated gain limits to 1.05, 0.89 and 1.57 V/V respectively. A flat or SLI-only stage gives about 3.11 V/V across profiles. Use the trial gains above and keep below the model limits. Gains assume a mixer slope of 0.18 V/rad and RP bypass gain 1.036. Scale by 0.18 divided by the actual absolute mixer slope in V/rad if it changes.

![Predicted rejection for the trial settings](trial_gain.png)

## Scope of the checks

The calculation scans the entire gain ramp for |1+L| ≥ 0.5 and |L| ≤ 0.25 at 205–225 kHz. It includes ±2 dB, ±10°, ±20 ns, ±500 Hz cluster translations, the ringdown drive phasors, and flat-stage delays from 25 to 130 ns. Data are dense through 580 kHz and sparse through 800 kHz, extended to 990 kHz for flat and SLI models. The piezo, actual FALC response, saturation and behavior below 30 kHz remain unverified. The digital model assumes the same ten-clock bypass plus converters, totaling 219.65 ns.

[Predicted rejection and RMS](predictions.csv) · [Gain limits](limits.csv) · [RP filter relative to bypass](rp_check.csv) · [Calculation and RTL coefficient check](trial_gain.py). CSV stage labels 0D and SLI2D denote flat and a 2 kHz SLI with delay variation, respectively. RMS uses the December 6 second slow-only phase spectrum. Compare profiles under identical conditions before interpreting absolute RMS values.
