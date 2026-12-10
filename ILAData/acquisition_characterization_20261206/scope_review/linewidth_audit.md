# Independent check of finite-record linewidth analysis

Reviewed `analyze_linewidth.py`, `linewidth/linewidth_results.json`, and the
generated comparison figure. No input, root script or result was modified.

The main-peak FWHM comparison is useful as an **observed finite-record beat
envelope**, not an intrinsic Lorentzian laser linewidth. Frequency-locked
records have 0.348–0.559 MHz FWHM; the usable free-running D3 record has
approximately 1.61 MHz. A narrow reference is still an assumption. Separate
records, optical operating changes, and unequal observation times prevent a
controlled before/after attribution. The script's matched 250 ms subrecords
are a useful check, and the records should remain separate rather than joined.

## D3 free-running record

The dominant beat lies around +11.163 MHz relative to the configured digital
reference, inside the ±15.36 MHz output Nyquist interval. Phase recentering
before taking each phase increment is appropriate. Its amplitude is weaker
than the locked records (median 104 counts versus roughly 600), and a broad
measurement pedestal is visible.

Known filter response alone does not explain that difference: the 32-tap FIR
at the ADC rate is approximately 0.9963 in amplitude at this offset. The
D3 boxcar is approximately 0.7992; combined loss is about 1.98 dB, whereas the
median signal difference is about 15 dB. Across 11.16±0.8 MHz the combined
filter loss changes from about 1.69 to 2.29 dB. Hardware averaging therefore
tilts the line modestly but does not account for its entire measured width.

The main FWHM is 1.611 MHz using raw I/Q, 1.622 MHz using a unit-amplitude phase
field, and 1.641 MHz using the stated boxcar correction. This supports quoting
approximately 1.6 MHz as an indicative main-envelope width. It does not support
precision at the 1% level, nor absence of unrelated aliased signals.

The raw central-90%-power width, 11.22 MHz, is dominated by a broad pedestal.
Only about 88.4% of the measured field spectral power lies within ±4 MHz of
the recentered main line. The pedestal must not be presented as genuine optical
laser wings without an instrument-background measurement. The phase-only 90%
width is much smaller (3.64 MHz), consistent with this sensitivity to amplitude
noise/background. Do not report the raw 90% width as the laser linewidth.

After recentering, `frequency + center` extends beyond the original output
Nyquist interval. Applying a unique hardware-boxcar correction to that entire
span presumes a particular original alias. Noise outside the main line has no
established alias origin. Consequently the deembedded full-band power fractions
and tails are not calibrated physical spectra. Around the resolved main line
the correction is reasonable and small.

The D4 free-running record has widespread ambiguous phase increments and weak
amplitude; it should not supply a trustworthy instantaneous-frequency RMS or
absolute linewidth estimate.

## Quantitative 3–10 kHz frequency-noise comparison

Using the saved one-sided frequency PSDs and their common 1.04 µs frequency
averaging, integration from 3 to 10 kHz gives:

| Record | Frequency RMS in 3–10 kHz | Noise power relative to free D3 |
| --- | ---: | ---: |
| Free running D3 | 32.58 kHz | reference |
| Frequency lock 23:43:03 | 181.99 kHz | +14.94 dB |
| Frequency lock 23:45:21 | 182.03 kHz | +14.94 dB |
| Frequency lock 23:46:33 | 46.41 kHz | +3.07 dB |

This is consistent with feedback-enhanced motion in that band, particularly
for the first two frequency-lock records. It does not prove loop ringing:
measurements are nonsimultaneous and optical noise can change. Meanwhile low
frequency drift is substantially reduced; a narrower total beat envelope can
coexist with higher noise in a limited Fourier band.

## Output IIR decoded directly from recorded words

All three frequency-lock records contain enabled IIR control 3 and:

    b0 = b1 = 34306 / 2^27 = 0.000255599617958
    feedback pole = 2146385856 / 2^31 = 0.999488800764
    update rate = 122.88 MHz
    DC gain = 1
    cutoff ≈ 10000.0585 Hz

Thus the hardware cutoff was **10 kHz**, resolving the text note's ambiguous
“10e3 kHz.” At 8 kHz this pole contributes approximately −38.7° phase lag.
The default 4.167 µs frequency-estimation aperture/hold contributes approximately
another −12°, for about −50.7° together, before actuator/controller phase.
At 3 kHz the corresponding combined lag is approximately −21.2°.

This makes the filter relevant to a hypothesized several-kHz loop crossover.
It is not proof that the quoted 8 kHz is the full external loop crossover.
The FPGA words are identical across these three records, so the filter alone
cannot explain the changed noise between them.
