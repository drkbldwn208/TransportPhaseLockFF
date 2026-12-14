# Red Pitaya controller study for the intermediate EOM electrode

The objective is a smaller optical beat phase variance with the 205–225 kHz response kept out of high feedback gain. The three new candidates use the same 22 parallel digital modes and different drive weights. Each includes a limited integrator on the FALC. No deployed files have been changed.

[Switch-off data](switch_off.png) · [Signed I/Q test](../eom_ringdown_20261213/ringdown_comparison.png) · [Alternate zero test](../eom_ringdown_20261213/mirror_comparison.png) · [Loop predictions](comparison.png) · [Noise and guard table](comparison.csv) · [Complex return data](loop_curves.csv)

## What the new data test

Preamp record 223332 has ten frequencies and sixteen shots each at approximately 0.317 Vpp. The optical signal is measured at RP IN1. IN2 is the voltage at the input of the custom preamp. Both the measured response and model use the IN2 phase reference. The archived six-mode model uses a prompt 1.079 MHz/V tuning term, signed damped modes from the previous frequency sweep and 185 ns of delay. For each burst, the actual measured drive is propagated through that model. The simulated mixer is demodulated with the same processing as the data. Times are relative to the end of the burst. The blue shading in the amplitude plot uses the standard error of the complex mean as a guide. At late times the absolute value has a positive noise bias. The signed quadratures are the relevant comparison.

After turn-off, over 25–1000 µs, the RMS complex error in kHz/V is 476 for prompt tuning alone, 132 for the prior six-mode model, and 642 after reflecting just the fitted right-half-plane pair across the imaginary axis. The scatter of the measured mean is about 103 kHz/V. Even giving both models a free complex calibration at every burst frequency using the driven segment, the tail errors are 135 vs 246 kHz/V. These tests support the fitted phase winding. They leave the microscopic origin open. Measurements at the preamp cannot distinguish crystal strain from the loaded amplifier response. The weak point of the fit is the bottom of the dip at 220.44 kHz, where the steady response is 0.192 MHz/V versus 0.265 MHz/V modeled.

## Candidate comparison

All RMS results in the following table are predictions in radians for the second Dec 6 slow-lock-only I/Q disturbance spectrum. The ordering and magnitudes for both records are in comparison.csv. The two noise spectra helped choose candidates. Neither is a blind validation set.

| RP and FALC | 30–50 kHz | 30–300 kHz | 300–380 kHz | 300–580 kHz | 30–580 kHz |
|---|---:|---:|---:|---:|---:|
| Previous eight-mode FLI 9 proposal | 0.816 | 0.929 | 0.130 | 0.185 | 0.947 |
| [Low-frequency priority](main/PI_SLI5D_rms/) | 0.372 | 0.586 | 0.137 | 0.195 | 0.617 |
| [Balanced](main/PI_SLI5D_compromise/) | 0.438 | 0.650 | 0.104 | 0.168 | 0.671 |
| [Upper-band priority](main/PI_SLI5D_band/) | 0.565 | 0.759 | 0.086 | 0.151 | 0.774 |

The model uses the loaded optical frequency response in Hz/V divided by i f in Hz to get radians/V. The detector is 0.18 V/rad. The RP through path has gain 1.036 and delay 219.65 ns. The optical response already includes the preamp and output amplifier. For independent actuators the total complex return is L = L_intermediate + L_fast. Integrate the one-sided disturbance PSD times 1/|1+L|² to get predicted phase variance. A positive 20 log10 |1+L| means rejection. Disturbances in the sensor and offload path need different transfer functions.

The previous FLI 9 comparison uses MON as a proxy for MAIN. The three new shapes model flat FLI, FLD and XSLI and a finite gain SLI with upper corner 5 kHz and a 36 dB DC shelf. The nominal flat stage delay is 77.5 ns. The nominal gain is about 3.05 V/V at 200 kHz from FALC input to loaded MAIN, measured without the RP. This gain is an optimization scale. Measure MAIN and adjust the design before closing at high gain. See [reported FALC settings](https://oro.open.ac.uk/105404/1/Final_Thesis_Tim_Leese.pdf#page=114) for an example switch mapping. Verify the switched to flat ratio on this unit.

For the same digital filter aimed at 300–380 kHz, switching in a 5 kHz SLI alone changed predicted 30–300 kHz RMS from 0.748 to 0.769 rad after guard adjustment. The SLI has about 14 dB gain at 1 kHz, 0.12 dB gain and 9.3° lag at 30 kHz. Restoring the missing 30–100 kHz gain requires shaping the RP response. See [add-on study](main/add_integrator.csv). The benefit in the lower band comes primarily from new digital weights.

The scalar guard checks the distance to −1 along the gain ramp up to +2 dB error, rotating each measured return toward −1 by up to 10° plus a timing tolerance. The proportional stage delay range for the three new designs is 25–130 ns plus ±20 ns. The FLI 9 reference uses ±20 ns around its measured response. The required minimum distance is 0.5, with a separate |L| ceiling of 0.25 in 205–225 kHz. The test includes a ±500 Hz translation of the cluster, the fitted grid every 25 Hz from 30–580 kHz, and individual repeat sweeps with sparse coverage to 800 kHz. The ten new driven phasors are also checked. This is a sampled engineering guard. Offload, response outside the measured band, signal-dependent saturation, mode drift beyond the stress cases and gain transients can still change stability. In particular the piezo and SLI can interact below 10 kHz.

A warning about absolute accuracy comes from [the older measured phase spectra](../eom_inverse_20261211/noise_optimized/phase_psd_integrals.csv). The December 9 installed system with offload had 0.640–0.651 rad measured in 300–580 kHz. Replaying the earlier disturbance spectra through a model of that installed system at the assumed guarded gain gives about 0.20 rad. Those were different days, gain settings and loop conditions. Measure a matched slow-only and engaged pair, preferably interleaved, before attributing the difference to any actuator. An injected sensitivity measurement is needed to separate the reference PSD from changes in rejection.

## Fundamental limitation of the fitted zero

In this scalar linear model a zero at z/(2π) = 4.429 + i 219.281 kHz in the plant imposes S(z)=1 with S=1/(1+L) for any internally stable loop. By the [Poisson sensitivity argument](https://ocw.mit.edu/courses/6-245-multivariable-control-systems-spring-2004/803667684d36e45f3df9a41d4e65f85c_lec5_6245_2004.pdf#page=7), the weighted average of ln |S| is at least zero. In kHz the weighting function is x/[π(x²+(f−y)²)] with x=4.429 and y=219.281. Include both signs of frequency. If the controlled band carries weight w and sensitivity magnitude is globally at most 2, the maximum uniform rejection in the band is 6.02(1−w)/w dB. Over 30–300 kHz, w=0.978 and this bound is only 0.135 dB. It applies to the worst point in a continuous band. Substantial rejection on both sides is permitted.

[sensitivity_limit.py](sensitivity_limit.py) also minimizes weighted residual power using each measured PSD as the disturbance, allowing a separate sensitivity in every 117 Hz bin and 6 dB peaking everywhere outside the cost band. Minimizing the sum of q S² subject to the log constraint gives S² proportional to w/q before clipping. The optimistic 30–580 kHz lower estimate is 0.112–0.113 rad, or 0.120–0.123 with the extra |L| ≤ 0.25 rule in the stopband. These are conditional limits under the fitted single-input zero, global sensitivity cap, baseband linear model and those specific noise spectra. Lower source noise, a genuinely independent actuator or a disturbance measurement for feedforward can change the result. The physical loop has no verified global peak bound.

## Reproduction

Run the following from this folder using the existing Python and Vivado installations. Saved residues avoid rerunning the optimization. Each RTL test copies the unmodified RP sources into a fresh temporary directory with the candidate coefficients. All three passed 400,000 samples against the fixed-point reference, including 209 tones. Maximal deviations from the linear quantized models were below 0.029 dB and 0.13°. The tests assume a 125 MS/s bypass with a 31.25 MS/s correction bank.

```sh
export OPENBLAS_NUM_THREADS=1
python ../eom_ringdown_20261213/analyze.py
python main/integrator.py
for weight in rms compromise band; do
    python main/integrator.py SLI5D "$weight" --reuse --rtl
done
python compare_designs.py
python sensitivity_limit.py
```

Remove `--reuse` to repeat the local search from the saved upper-band design. The search uses a stable pole basis, optimizes the real and imaginary mode weights by weighted phase variance, and penalizes violations of the gain clearance, stopband, and voltage constraints. It does not establish global optimality. Other folders in main and alt are exploratory fits. Use only the three linked designs for this comparison. The [two-output study](split/conditional_fast.png) uses a different intermediate controller, with two assumed extensions of the measured fast electrode response beyond 235 kHz. Its gains cannot be combined directly with these designs.

## Bench priority

[Archived I/Q comparison](historical_noise.png) · [RMS per record](historical_noise.csv). Run `python historical_noise.py` to regenerate these. In the two Dec 9 fast-loop records the 300–380 kHz band accounts for 41% of the measured 30–580 kHz variance. The much narrower 205–225 kHz band contributes about 6%. These observations favor testing the upper band rather than spending the entire loop gain budget reducing the 30–50 kHz disturbance from another day.

1. Keep the upstream lock and beam powers unchanged. Alternate slow-only, current closed loop, slow-only. Preserve the same I/Q sample rate and measurement bandwidth. Record the actual offload setting. Look for the broad peak near 359 kHz in the slow-only case.
2. Measure loaded FALC MAIN divided by input with the rest flat, then SLI enabled. Verify the 5 kHz corner and the phase up to 800 kHz. Check at least 40, 75, 130, 175, 208, 219, 225, 300, 350, 360, 528, and 555 kHz. Include a few low-frequency points to verify how the piezo offload and integrator interact.
3. Compare the balanced and upper-priority shapes using the same offload settings. Begin with the SLI flat and low proportional gain. Recheck the measured complex sensitivity and the 500–560 kHz shoulder as gain rises. A new peak at 528 or 555 kHz uses up the expected advantage. Start the SLI well below 5 kHz if the offload already has significant gain.
4. Before adding a second amplifier, measure the fast electrode from 235 kHz through 1 MHz under the intended loading. Use the full return sum to choose its sign, passband and delay. See [response and phase of high-pass choices](split/fast_isolation.png). The old electrode data do not constrain this extrapolation.

## FPGA feasibility

For the balanced case, the unchanged equalizer RTL and the new header routed in isolation in Vivado 2024.1 on xc7z010clg400-1. [Timing](timing/timing.rpt) shows +0.056 ns setup and +0.151 ns hold on the 8 ns internal clock. The worst path goes from a replicated sample-phase register into the mode 4 state increment. [Resources](timing/resources.rpt) are 62/80 DSPs, 4,412 LUTs, 3,057 registers and zero BRAM. [Route status](timing/routing.rpt) shows all 8,701 routable nets routed. The first attempt crashed at report generation. The repeat wrote all reports, with the normal limitation that clock insertion and port timing remain unverified in this isolated run. The full overlay including converter interface, timing skew, RP shell, trigger and recorder still needs implementation. This margin is small. Two full 22-mode banks would exceed the DSP budget of this RTL. A smaller dedicated fast bank or multiplier sharing would be needed.

To reproduce the isolated implementation, copy `complex_mode.v` and `falc_equalizer.sv` from the RP controller RTL, `main/PI_SLI5D_compromise/controller_modes.svh` and `timing/ooc.tcl` into an empty scratch directory. Run Vivado 2024.1 in batch mode there with `-source ooc.tcl`. The run that produced these reports preloaded the host libudev.so.1 to resolve a library conflict.
