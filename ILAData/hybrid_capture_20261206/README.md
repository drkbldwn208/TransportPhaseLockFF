# Hybrid laser acquisition: ALL0022–24, analyzed 2026-12-06

The records show strong, fast mixer-phase-detector motion, reproduced at FALC
MON. They do not demonstrate that the EOM has exhausted its voltage tuning
range. The immediate recommendation is to restore the best FPGA frequency
capture setting, isolate the MON-to-piezo compensation branch, and distinguish
fast oscillation from hard actuator saturation before increasing broad-band gain.

## Operating conditions and calibration

User confirms unchanged settings between the records, FPGA output gain 0.05
(previous best frequency-only capture at 0.25), FALC filters at flat-gain
settings, MON compensation enabled with its P branch only. Channel assignments:
CH1 FPGA frequency error; CH2 compensation output; CH3 mixer IF; CH4 FALC MON.

All records contain 2500 samples at 25 MS/s (40 ns spacing), covering 100 us.
This is much faster than yesterday's records. All channels are DC coupled,
scope bandwidth limits off, SAMPLE acquisition rather than averaged samples.
All saved probe factors are 1. Yesterday CH3 was configured as 10; do not
compare yesterday's reported CH3 amplitude directly without checking the
physical probe/cable arrangement. The saved ALL0022 setup says acquisition
was running, whereas ALL0023/24 were stopped. Cross-channel simultaneity of
ALL0022 is therefore less certain, although its waveform correspondence is
consistent with the other two records.

The quantization increments are 4 mV for CH1, 200 mV for CH2/4, and 8 mV for
CH3. The coarse CH4 display quantization causes visible steps. It is not a
digitally stepped FALC output. Recommend approximately 0.2–0.5 V/div on CH2/4
and 5–10 mV/div on CH1 with appropriate display offset for the next captures.

## Measurements

| Capture | Prominent fast IF feature | Mixer IF RMS about mean | MON min / max | MON RMS about mean |
|---|---:|---:|---:|---:|
| ALL0022 | about 180 kHz | 75.0 mV | −0.8 / +0.8 V | 0.264 V |
| ALL0023 | about 730 kHz | 93.6 mV | −0.8 / +0.8 V | 0.309 V |
| ALL0024 | about 370 kHz, plus substantial slower structure | 90.5 mV | −0.8 / +0.8 V | 0.308 V |

Frequency features are from Hann-windowed voltage periodograms, 10 kHz bin
spacing; precision finer than this is not claimed. ALL0024 also has a large
10 kHz bin, poorly resolved by a 100 us record. These are not optical phase
PSDs, measured loop crossovers, or signed optical frequency offsets.

Across the three records, a delay-adjusted descriptive fit gives roughly
`MON(t) = 2.92–3.00 * IF(t − 0.12 us) + 0.046–0.054 V`.
R-squared is 0.70–0.79; residual RMS is about 0.143 V. This is compatible with
the stated P setting. The mixer and MON have the same prominent fast features.
The delay includes the observed signal/monitor/cable/scope paths, and is not
the entire feedback-loop delay or the intrinsic FALC amplifier delay. No
injected independent excitation was used, so no open-loop transfer function
or phase margin is extracted from these correlations.

The mixer spans approximately ±0.15 V with rounded extrema. Its natural
sinusoidal phase response is bounded; reaching those extrema is different
from an amplifier voltage rail. MON does not show yesterday's long −4.2 V
plateau. A known monitor ratio and actual output-limit measurement are still
needed to rule out hidden internal/downstream clipping.

CH2 carries the same fast content. At each prominent feature its amplitude
relative to MON is about 0.77, 1.00, and 0.69 respectively. This establishes
electrical transmission through the nominal offload path, not that the piezo
mechanically responds at those frequencies. It is a useful reason to test
with this branch disabled and later restrict offloading to slow frequencies.

CH2 means are +0.448, +0.312, and +0.373 V; CH1 means are −28.10, −10.62,
and −26.67 mV. These cannot be subtracted to infer the Matisse error without
the summing weights and zero/bias settings. A nonzero compensation bias can
become more influential relative to the FPGA contribution when the FPGA is
faded by a factor of five.

## Why a small slow frequency readout can coexist with fast mixer motion

Assuming the default `averaging_log2=10`, the FPGA averages frequency over
T = 1024 / 245.76 MHz = 4.1667 us and updates at 240 kHz. For a sinusoidal
component in instantaneous frequency, the boxcar magnitude is

`abs(sin(pi*f*T)/(pi*f*T))`.

At 180, 370, and 730 kHz this is 0.300, 0.205, and 0.0137 respectively.
An illustrative 1 MHz-amplitude frequency oscillation at 730 kHz therefore
appears as only about 14 kHz amplitude after this averaging, and aliases
near 10 kHz at the update rate. This is an example, NOT an inferred amplitude
of the measured laser noise. A sinusoidal mixer output does not necessarily
mean sinusoidal instantaneous frequency. A genuinely constant 730 kHz beat
offset would remain 730 kHz after averaging: the boxcar does not suppress DC.
Python polling/averaging reduces observability further. CH1 voltage data also
have insufficient calibration/resolution to establish tens-of-kHz excursions
independently at the faded gain.

## Controller interpretation and next tests

For an intracavity EOM that tunes frequency, define Knu [Hz/V] at the actual
actuator drive. The corresponding phase plant is `2*pi*Knu/s` at frequencies
where that tuning coefficient is approximately constant. Thus a proportional
phase-feedback controller already has an integrator in the laser phase plant.
It can phase lock with a nonzero static detector phase error. Adding integral
controller gain can improve low-frequency phase suppression, but consumes
phase margin and does not increase the physical voltage tuning range.

1. Restore FPGA gain 0.25 with a smooth fade. Keep the scan centered. Establish
   the best frequency capture with compensation and FALC feedback disabled.
2. Enable FALC at the largest reliably stable P gain while keeping the MON-fed
   compensation disabled for a short comparison. Observe whether the fast
   features vanish or persist. Do not infer stability from average frequency
   alone; look for a persistent coherent beat and quiet mixer output.
3. Keep that high-frequency P gain fixed. Try one low-frequency PI/limited
   integrator rather than increasing all-frequency gain. A 5–10 kHz upper
   flattening/PI transition is a conservative starting trial, not a measured
   optimum. For ideal PI, `C(f)=Kp*(1 + fi/(j*f))`: fi=10 kHz gives about
   20 dB boost at 1 kHz but only 3.2 degrees of extra lag at 180 kHz. Actual
   FALC sections are finite-gain lead-lag sections; choose corners by their
   measured response, not by treating every integrator label as a pure 1/s.
4. Once fast phase lock holds, reintroduce slow offloading with a low bandwidth
   (initially a few hundred Hz if sufficient for drift, below the estimated
   8 kHz piezo bandwidth). Account for the Matisse internal integration; do not
   automatically add another integrator to that path. Check its zero and
   direction. Fade the FPGA only after offloading is demonstrably working.
5. To test the available EOM frequency range, measure Knu and the allowed
   voltage swing at the actual drive, including any downstream amplifier.
   The available range is approximately `abs(Knu) * available_voltage_V`.
   Ensure the piezo servo does not cancel the calibration perturbation.

The relevant literature example is Le Gouet et al., who combine low-frequency
integral correction with a separate fast phase-lead correction and explicitly
discuss the gain/bandwidth tradeoff:
https://arxiv.org/html/0809.3763v1 (sections 2 and 3). This supports controller
shaping, not transferring their laser-specific gains to this apparatus.

## Files and reproducibility

- `mixer_mon_time.png`: focused 20 us comparison.
- `overview.png`, `fast_detail.png`: all four channels.
- `spectra.png`: voltage spectra, not phase-noise spectra.
- `mixer_mon.png`: IF-to-MON relationship.
- `metrics.json`: numerical measurements and SHA256 hashes of all sources.
- `analyze_captures.py`: NumPy/SciPy/Matplotlib analysis; does not modify inputs.

Source files are `F0022CH1.CSV` through `F0022CH4.CSV` in
`/media/levlabcukomen/3FB4-E9C2/ALL0022/`, and the corresponding four-channel
files in `ALL0023/` and `ALL0024/`. The `.SET` files supply acquisition state,
coupling, and probe settings. No FPGA, helper, notebook, or controller
configuration was changed for this analysis.
