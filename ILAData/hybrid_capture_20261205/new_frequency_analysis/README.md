# Scope frequency limits and detector comparison

Inputs: ALL0016–ALL0021, read without modification. Channel assignments are CH1 old FPGA stage-2 error, CH2 MON-fed compensation PI, CH3 mixer output, CH4 FALC MON. User reports no intentional setting changes between captures.

## What the records can establish

| Capture | Sample rate | Nyquist | Duration | MON ≤ −4 V | Compensation/MON slope |
|---|---:|---:|---:|---:|---:|
| ALL0016 | 10 kS/s | 5 kHz | 249.90 ms | 83.2% | -0.258 V/V |
| ALL0017 | 10 kS/s | 5 kHz | 249.90 ms | 73.3% | -0.255 V/V |
| ALL0018 | 100 kS/s | 50 kHz | 24.99 ms | 54.7% | -0.253 V/V |
| ALL0019 | 25 kS/s | 12.5 kHz | 99.96 ms | 92.8% | -0.257 V/V |
| ALL0020 | 25 kS/s | 12.5 kHz | 99.96 ms | 96.2% | -0.242 V/V |
| ALL0021 | 10 kS/s | 5 kHz | 249.90 ms | 70.6% | -0.255 V/V |

All records use SAMPLE mode and only 2500 points. A MHz mixer beat is severely undersampled. The scope analog bandwidth limit was OFF, so these are not valid low-pass/anti-aliased samples of the mixer error. A spectrum broader than the analyzer RBW establishes real spectral content and is consistent with frequency modulation, but phase/amplitude modulation can also broaden it. Neither that width nor these CSVs uniquely determines the instantaneous frequency trajectory or its sign.

Even a clean apparent 3 kHz sinusoid in ALL0018 could be a 2.003 MHz sinusoid: the two give identical samples at 100 kS/s (see alias_ambiguity_example.png). More generally, frequencies n·fs ± f_alias are indistinguishable; a real mixer also loses the sign of rotation. A Hilbert transform here would report an aliased/interpolated phase, not the physical optical beat phase. There is no finite upper bound on detuning from these samples alone.

FALC MON is near the observed lower plateau in 55–96% of each record. The compensation output approximately follows −0.25×MON plus a small offset; all but the nearly flat ALL0020 have R²=0.927–0.977. This is a descriptive correlation, not a separately measured controller transfer function. It establishes that the compensation branch moves strongly with MON. It does not determine whether the full piezo/EOM polarity is restoring, because their actuator signs are not calibrated.

For opposite-sign equal-weight summing, the piezo input would be CH1−CH2 ≈ CH1+0.25 MON−offset. Therefore the two controllers can keep pushing the internal piezo integrator while MON is near a rail. Actual summing weights, internal integration, offsets and actuator responses remain uncertain. The plateau is an observed electronic voltage limit, not a measurement of remaining EOM frequency tuning range.

CH3 has a configured 10× probe factor; its actual physical attenuation is unconfirmed. CH3 RMS values in the CSV are scope-scaled volts and must not be used as a calibrated mixer conversion gain. No lock-duration, MHz excursion, or coherent-fraction claim is inferred from these records.

## Why old stage 2 is not a frequency-only readout

At phase gain 1 and frequency weight 64, before polarity inversion and clipping:

    V / Vpp = wrapped_phase / (2π) + 64·frequency_error_Hz / 245.76e6

Here Vpp denotes the full DAC voltage span. Dividing this voltage by its frequency slope produces:

    frequency_equivalent_Hz = frequency_error_Hz + wrapped_phase_turns·3.84e6

The phase term alone spans ±1.92 MHz in these equivalent units; each wrap produces a 3.84 MHz jump. The example plot holds the actual detuning at exactly +100 kHz while the old output swings almost full scale every 10 µs. The new frequency-only estimate remains at +100 kHz after settling. This is an algebraic detector illustration, not a simulation of the unknown closed-loop laser plant.

The numerical illustration uses the same frequency-to-voltage slope for both detectors and clips at ±1.92 MHz equivalent. If the measured full span is 5 Vpp, that slope is 1.302 V/MHz (before external scaling/polarity). Do not substitute the earlier nominal 2 Vpp without checking the current chain. The new build allows its slope to be selected separately.

The new N=1024 frequency estimator has a 4.167 µs measurement aperture. Including aperture and held-output delay, low-frequency effective delay is approximately 4.17 µs plus the existing front end and short pipeline. A truly smooth 1 MHz/s drift therefore introduces only about 4 Hz of lag from this averaging/holding. This does not predict acquisition stability when the controllers themselves drive rapid large excursions.

## A useful next measurement

For a physical few-MHz mixer oscillation, capture CH3 at 25–100 MS/s with DC coupling and known attenuation. With this scope’s 2500-point record, 25 MS/s gives only 100 µs of history; use a short record near a MON excursion to resolve individual fringes, and a separate slow record for the millisecond controller evolution. An IQ measurement or independent frequency sign is needed for signed detuning. Triggering on a MON excursion can align the acquisitions statistically but not reconstruct a missing continuous record.

Once the new frequency-only output is running, calibrate its volts/Hz and capture that output alongside MON/PI. That directly provides a band-limited frequency-error observable; keep the bandwidth within the scope’s sampling limit. Check both no-feedback drift and enabled-controller motion with identical detector slope.

Files: scope_frequency_limits.csv/json contain measured sampling and controller statistics with original-file SHA256 provenance; old_stage2_vs_frequency_only.png and its CSV contain the explicitly idealized detector comparison; alias_ambiguity_example.png is a mathematical alias example. The script reproduces all new files. Existing mon_compensation_detail.png in the parent folder shows the best-resolved controller excursion.

Alias-example numerical identity check: maximum difference = 5.32e-13.
