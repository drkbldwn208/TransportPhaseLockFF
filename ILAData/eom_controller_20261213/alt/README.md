# Flat proportional stage and 22 parallel digital modes

This candidate shapes the intermediate electrode loop entirely on the Red Pitaya. It assumes flat proportional FALC MAIN response, 25 ns of analog propagation, the earlier 219.65 ns RP delay, 0.18 V/rad detector and 1.036 V/V RP through gain. The P-stage calibration needs a bench measurement with FLI and FLD flat. The 185 ns custom amplifier and local response are already present in the optical sweep. Include that response once.

The optimizer works with a sum of six real and sixteen conjugate-pair modes clocked at 31.25 MHz. Frequencies are in kHz in the pole list and Hz in the calculations. The selected starting shape and noise weights are 3 and 1. The optimizer minimizes a combination of normalized phase variances across seven bands, and penalizes approaches to the uncertainty-expanded sensitivity disk, excessive electronics gain, weak low-frequency response and excessive return in 205–225 kHz. All accepted optical data and the drift stress test participate in the guards. The second slow-lock PSD was used to compare candidates, so it is an additional noise record, not a blinded validation run. The sine tests use the original RP RTL with a new coefficient header in an isolated temporary directory.

From this directory with the previous project and data in place, use the frozen coefficients or rerun the optimization.

```sh
OPENBLAS_NUM_THREADS=1 python shape_p.py 3 1 --reuse --rtl
OPENBLAS_NUM_THREADS=1 python compare_p.py
```

Omit `--reuse` to repeat the numerical search. The saved coefficients reside in P_3_1. Gain scaling inside the coefficient generator is 3.0 V/V with a modeled operating gain of 3.056 V/V after common guard evaluation. The maximum nominal waveform estimate is conditional on the flat stage. Above 580 kHz the nominal first marginal crossing uses a sparse sweep, and the near-555 kHz crossing is already in the fitted band. Lower-edge estimates use the 30 kHz complex optical gain held constant below the measurement range, excluding offload and any new low-frequency response. The saved design needs routing/timing verification and an on-board transfer measurement before deployment. The assumed analog stage and complex response especially near 10–30 kHz and 100–180 kHz should be measured first.

At the modeled operating point the first downward unity crossing above 30 kHz is 69.77 kHz. Additional gain lobes exceed unity around 77, 89–114 and 172 kHz. The 22 digital modes improve 30–100 kHz rejection and lower 30–300 kHz integrated RMS at the cost of more noise around 125–190 and 500 kHz. The ±2 dB gain, ±10° phase and ±20 ns stress cases with ±500 Hz cluster translations give a worst 205–225 kHz return of 0.238. The same coefficients could be scaled down if the real analog delay is larger. At 75 ns with another ±20 ns allowed the guarded proportional gain ceiling falls to 2.76 V/V.
