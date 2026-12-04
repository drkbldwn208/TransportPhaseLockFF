# Measured 85 MHz transport phase capture

Input: `/home/levlabcukomen/Downloads/85_MHz_mon.csv`, unchanged.
The SHA256 and numerical results are recorded in `capture_summary.json`.

Assumptions: signed CORDIC phase codes with pi/512 radians per code;
1.96608 GS/s; eight samples per fabric word. The CSV contains no timestamps
or raw I/Q amplitudes. It has 128,000 samples, nominally 65.104 µs of data
excluding any unrecorded time.

## Findings

- One large discontinuity occurs between zero-based samples 31 and 32,
  exactly after four eight-sample DMA words. It differs from the expected
  phase increment by +176.93°. Fitting the initial block to the steady
  periodic distortion gives a relative initial offset of −177.42°.
- No further step errors exceed 15° anywhere in the record. Beyond the
  initial discontinuity, every wrapped sample-to-sample phase increment is
  negative, as expected for this descending sawtooth. Ordinary ±pi wraps
  were removed when identifying anomalies.
- The steady fitted frequency is approximately −85.000 MHz; the sign is
  the I/Q orientation, not a fault. The extra decimal digits in the JSON
  are numerical fit results, not a claim of absolute frequency accuracy.
- Relative to a constant-rate phase ramp, the steady error has 4.13° RMS.
  Its dominant component is a smooth second harmonic of carrier phase,
  5.61° peak. The first through eighth phase harmonics explain 92.7% of
  the error variance. The residual is 1.12° RMS, including measurement
  noise and any remaining distortion; this is not an independent laser
  phase-noise measurement.
- A pure I/Q gain mismatch producing this second harmonic would have an
  amplitude ratio near 0.822 (1.70 dB mismatch). Alternatively, pure
  quadrature-angle error would be about 11.2°. These are equivalent limiting
  examples; the phase-only data do not distinguish their contributions.

## Interpretation

The isolated jump after four stream words strongly favors a capture-start
discontinuity: an initial buffered block followed by later live samples, or
a DMA acceptance pause. It is consistent with the existing continuously
running ADC/CORDIC and unbuffered phase-debug connection discussed in the
parent audit. It does not establish which buffering element caused it.
The missing elapsed time cannot be determined uniquely from the phase of
a single periodic tone.

The smooth steady distortion is consistent with an elliptic I/Q trajectory
from quadrature-coupler/cable/channel imbalance. It lacks the repeating
abrupt steps of the modeled balanced-tone CORDIC overload. This is evidence
against overload as the main explanation for this particular record, not
proof that the ADC amplitudes are within the CORDIC's specified range.

This record does not show repeated physical reference-phase jumps, and does
not by itself establish degraded transport-lock performance. It is only a
65 µs observation and cannot rule out rarer disturbances.

## Next checks

1. Repeat several captures and compare the discontinuity indices. Repeated
   jumps specifically at sample 32 would be strong evidence of a capture-start
   artifact. For inspecting steady behavior in this record, dropping the
   first 64 samples is sufficient; that is not a general DMA continuity fix.
2. Reduce the common input power by 6–10 dB before the quadrature splitter.
   Overload should diminish/disappear. A linear I/Q imbalance should persist
   with similar phase ripple, until measurement noise becomes important.
3. Capture raw I/Q if available to measure component peak codes, relative
   gain, DC offset, and the quadrature ellipse. Phase-only data cannot give
   the input power or uniquely diagnose gain versus angle error.

Plots: `capture_diagnosis.png` and `steady_state_detail.png`.
Reproduce with `python ../analyze_capture.py` from this directory, or run
the script by its absolute path. Only analysis files were created; no RTL,
block design, notebook, or bitstream was edited.
