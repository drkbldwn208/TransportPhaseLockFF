# Optical response of the Matisse intracavity EOM

Read [the seven-page note](eom_response.pdf). The first figure compares the measured frequency modulation after switching off a burst with the prediction from an earlier optical sweep. Page 6 discusses what the phase rotation means for feedback.

## Typesetting

Run `tectonic eom_response.tex` in this directory. The source archive contains the figures and local font files, so typesetting requires no project data. The included Liberation Sans fonts have their license in `fonts/copyright`.

## Reproduce the figures from the lab checkout

The Python scripts use the existing ILAData tree. The measurement archive stays in the lab checkout. With NumPy, SciPy, pandas, Matplotlib and ReportLab available, run

```sh
python3 figures.py
python3 diagram.py
tectonic eom_response.tex
```

The numerical script fits the December 11 sweep on records 1–3, checks repeat 4 and writes `delay_check.csv`. It tests that the nominal zero agrees with the previous result and that reflecting it leaves the frequency-domain magnitude unchanged. Figure 5 matches both complex predictions separately to each measured driven phasor over −650 to −50 µs, and uses no data after turn-off for that step.

## Measurement provenance

Paths below are relative to this directory in the checkout. Times in filenames are instrument timestamps.

* The fit uses `../../eom_inverse_20261211/raw/optical_bypass_20261211_160639_562998.csv`. Drive runs on OUT2 and is observed on IN2. IN1 receives the optical beat mixed to approximately 2 MHz. The sweep observes both ADC channels ahead of the RP equalizer. The delay in the IN1 to OUT1 feedback route is therefore separate.
* The six-mode fit, ordered weights and zeros are in `../../eom_inverse_20261211/noise_optimized/` under `test_mechanical_model.py`, `mechanical_modes.csv`, `mechanical_fit_checks.csv` and `mechanical_zeros.csv`. See `../../eom_inverse_20261211/qc/` for the bootstrap winding check and previous-day comparison.
* The electrode comparison uses `../../eom_electrodes_20261213/raw/custom_150V_electrode_triplet_20261213_201542_638433.csv`, `../../eom_electrodes_20261213/raw/custom_15V_electrode_triplet_20261213_204314_055758.csv` and `../../eom_electrodes_20261213/sirah/sirah_amplifier_chain_triplet_20261213_213656_435235.csv`. Sirah X-box gain was set to 50.6.
* The loaded amplifier results in `../../offload_filter_20261208/eom_sweep/electrical/loaded/loaded_transfer.csv` cover six frequencies from 200 to 213 kHz.
* Burst records live in `~/Desktop/falcmon-rp-data/red_pitaya_eom_ringdown/ringdown_records/preamp_20261213_223332_316910`. The analysis uses `../../eom_ringdown_20261213/analyze.py`. The note uses its main 1,200-code run and the files `traces.csv`, `shots.csv`, `late_tails.csv`, `matched_onburst.csv` and `fixed_prediction.csv`. The earlier amplitude check was `preamp_20261213_222539_340880`.
* The voltage and optical demodulators are in `../../../red_pitaya_eom_fra/eom_demod.py` and `../../../red_pitaya_eom_ringdown/ringdown_analysis.py`. The scalar sensitivity calculation is in `../sensitivity_limit.py`. Its global |S| ≤ 2 ceiling is a design assumption.

The mode fit is local to approximately 192–251 kHz. Extrapolating the six-mode transfer function alone to a wideband stability calculation would omit measured features of the actuator outside that window.
