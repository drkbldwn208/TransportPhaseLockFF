# Frequency noise preceding escape after long residence

A completed winding is a visit to within 0.1 turn of the preferred phase on a neighboring full-turn branch. For each such winding, find the last exit from within 0.2 turn of the old preferred phase. That exit retrospectively identifies the final departure and provides time zero. The longest residence gives an exit at 131.967627 ms and a completed negative winding at 131.974284 ms. A previously identified moving-window span ends at 131.971077 ms. These different times describe the passage from the old branch to the next one.

For each exit after 100 µs on the same branch, compare up to ten neighboring-in-record-time control dwells which have already lasted just as long and continue for at least another 15 µs. Require at least three available controls, exclude the first millisecond of the recording. There are 319 such exits, including 120 after 300 µs. The longest event is excluded from the matched comparison because no longer control exists. The sampling is conditioned on continued trapping, and controls can be reused.

Predictors are computed from signed I/Q phase increments. A causal antialias filter with 1.04 µs group delay precedes decimation to 3.84 MS/s. Second-order Butterworth bandpass prototypes add approximately 75, 9.0 and 2.2 µs group delay at the centers of the respective 2–8, 180–230 and 100–300 kHz bands. All predictor windows end by the identified departure; no later samples enter them. The slow causal estimator can remember a previous winding, especially with a 100 µs minimum dwell, so the 300 µs comparison is a more informative cross-check. Spectrally narrow predictors also have limited sensitivity to a broadband impulse immediately before departure.

| Minimum dwell | Eligible events | Band | 10–2 µs pre-exit | Age-matched control |
|---|---:|---|---:|---:|
| 100 µs | 319 | 2–8 kHz | 12.3 kHz RMS | 10.6 kHz RMS |
| 100 µs | 319 | 180–230 kHz | 41.8 kHz RMS | 44.5 kHz RMS |
| 100 µs | 319 | 100–300 kHz | 82.7 kHz RMS | 89.8 kHz RMS |
| 300 µs | 120 | 2–8 kHz | 2.5 kHz RMS | 2.8 kHz RMS |
| 300 µs | 120 | 180–230 kHz | 40.3 kHz RMS | 44.1 kHz RMS |
| 300 µs | 120 | 100–300 kHz | 80.9 kHz RMS | 89.9 kHz RMS |

This tests sustained observable precursors. The signed optical frequency is the residual after feedback; the unmeasured disturbance or actuator DC headroom can remain hidden during trapping. Conditional selection of longer dwells preferentially selects records with smaller low-frequency residual motion.

[Phase-noise comparison before escapes](precursors_after_long_dwells.png) · [Per-escape estimates](per_escape.csv) · [100 µs results and descriptive block-bootstrap intervals](timing_by_band.csv)
