# December 11 EOM sweep quality

The raw CSV and its settings note were copied from the workstation’s mounted Red Pitaya share at `~/Desktop/falcmon-rp-data/red_pitaya_eom_loop_fra/loop_fra_records`. The CSV SHA-256 is `476086850077f7ec3df35b18f04b94ab51e6196aa625a41bc70fdbd1c47bdb5a`. The drive is referred to the preamp input. The slow frequency lock was on, the fast loop open, and the RP set to bypass. The measured optical FM response excludes the RP feedthrough delay. The median measured drive was 39.5 mV peak-to-peak, and the median accepted mixer IF was 2.016 MHz.

There are 5,206 records at 1,302 frequencies. Of these, 5,087 records passed the acquisition checks. All four repeats passed at 1,239 frequencies. The last dense point was 789 kHz (two rejected records). The earlier upper survey retained coarser points through 990 kHz. The highest point with three valid records was 915 kHz. All 119 rejected records carry the sideband-coverage flag. The measured mean IF of each accepted block lay between 2.011 and 2.021 MHz. This flag accounts for the measured IF excursions within each block as well as the modulation frequency. A fluctuation of the underlying laser can reject a high-frequency test point even when the mean IF stays close to 2 MHz.

![Optical gain, phase, and repeat count](raw_response_quality.png)

## Structure reproducible between measurements

At 186 common, adequately resolved points from 205 to 215 kHz, the median Dec 11/Dec 10 transfer ratio was +0.13 dB and +0.65°. The middle 80% spanned −0.27 to +0.57 dB and −1.71° to +2.97°. A horizontal registration of the 206–214 kHz complex traces gives a +37 Hz shift when an unknown common complex scale is allowed. This is a comparison of the two measured line shapes. It gives no independent error bar on each individual pole frequency.

![Day comparison](day_comparison.png)

| Region | Measurement and interpretation |
|---|---|
| 30–105 kHz | The broad gain change at 50 kHz is gentle. The fine structure is at 75–90 kHz, reaching 0.41 MHz/V near 75.75 kHz and 1.99 MHz/V near 90 kHz. |
| 155–185 kHz | Two distinct maxima at 172.0 and 174.25 kHz both approach 5.8 MHz/V. A sharp trough between them reaches 1.50 MHz/V at 173.5 kHz. The deeper minimum on the low-frequency side, 0.09 MHz/V at 167.5 kHz, is near the 0.07 MHz/V complex SEM. |
| 195–235 kHz | All four measured phase traces have roughly one negative turn from 195 to 235 kHz. At 220.625 kHz the mean response magnitude is 0.05 MHz/V with a complex SEM of 0.08 MHz/V. A filter that chases that minimum needs large boost and its phase estimate is especially uncertain. The recovery peak near 225.75 kHz reaches 3.22 MHz/V. |
| 288–307 kHz | Reproducible maximum near 298.2 kHz, 3.61 MHz/V. Seen on both days. |
| 315–440 kHz | Considerable repeat scatter. Some smaller changes are visible, but no comparable high-gain peak. |
| 515–580 kHz | At 541 kHz, 0.46 ± 0.04 MHz/V. At 555 kHz, 1.84 ± 0.03 MHz/V. Several smaller features are now apparent inside this band. |
| 580–990 kHz | Modest structure around 588–609 kHz. A coarser feature near 850 kHz reaches 1.58 ± 0.04 MHz/V, then falls to 0.78 ± 0.04 MHz/V near 890 kHz. The scout spacing was 5 kHz here. Occasional single valid points past 915 kHz provide limited evidence for new cancellation sections. |

The uncertainties above are the SEM of the complex mean in MHz/V. A bootstrap of the four repeats independently at each frequency classifies 954 of 1,000 empirical traces as −1 turn, 42 as −2, and four as zero over 195–235 kHz. This test quantifies local phase ambiguity where the signal passes close to the origin. Inferring the physical pole/zero locations requires the complex fit and its background model. Absolute phase at the exact minimum has little weight.

[Per-frequency records](frequency_quality.csv) · [Day-to-day shared-frequency statistics](day_comparison.csv) · [Registration](alignment.csv) · [Reproduce](sweep_qc.py)

## Frozen inverse applied to the earlier measurement

The December 11 inverse and its smooth optical background were held fixed and evaluated on the valid December 10 records below 585 kHz. At least three valid records were required on each date for each shared frequency. Both the dry path and compensated multi-rate FIR response are included in the filter correction. All values below are relative to the same smooth frequency-actuation background. The extra broadband Red Pitaya propagation delay cancels in this relative comparison. These are predicted optical transfer functions obtained from real measured plant responses; an in-loop sensitivity or optical test with the filter physically installed is a separate measurement.

| Band (kHz) | Dec 10 points shared with Dec 11 | Dec 10 maximum, before → corrected (dB) | Dec 10 RMS wrapped phase relative to smooth response, before → corrected |
|---|---:|---:|---:|
| 155–185 | 7 | +12.9 → −0.7 | 56° → 15° |
| 207–214 | 141 | +12.1 → −1.5 | 74° → 41° |
| 219–230 | 3 | +8.6 → −1.1 | 74° → 108° |
| 288–305 | 43 | +11.0 → +1.3 | 53° → 19° |
| 515–570 | 12 | +4.5 → +1.4 | 17° → 11° |

Including **all 281 old frequencies within 207–214 kHz** adds 140 interleaved points absent from the new grid. The largest predicted residual is −1.46 dB (210.450 kHz). This lends confidence to suppression of the gain peaks in this specific band. In 219–230 kHz the December 10 data exist only at 220, 225 and 230 kHz. Their corrected phases are +112°, +121°, +88°, respectively; their gains are −11.9 dB, −2.2 dB, −1.1 dB. A unity crossing through those shoulders still calls for a measured complete open-loop response. The seven old points from 155 to 185 kHz cannot independently test the precise tops of the newly resolved doublet.

The [table](previous_day_inverse_test.csv) includes empirical 5th–95th percentile uncertainty in each band's reported corrected maximum, evaluated at its fixed frequency by resampling the three or four repeats. It does not include the uncertainty of locating a maximum between measured tones or drift of the hardware. The separate [all-points check](previous_day_all_frequencies.csv) probes frequency interpolation independently.

![Cross-day inverse response](previous_day_inverse.png)

Frozen coefficient SHA-256: `4d80f324dcf55f58c36f7a213ebb5bd0f80730b67a8f5e7b34549bae4d104a6f`. [Evaluation script](previous_day_test.py) · [Per-frequency corrected values](previous_day_inverse_points.csv)
