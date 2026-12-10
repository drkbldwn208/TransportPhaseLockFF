# FALC injection with the optical loop closed

Each of ALL0067–81 contains 500 µs at 5 MS/s in Sample mode. The channel interpretation throughout is CH1 as the injected sine on FALC −, CH3 as mixer IF on FALC +, CH4 as the FALC output witness and CH2 as the offload signal upstream of its fixed pad. MON and MAIN voltage scales should be checked before using CH4 as a calibration of the Sirah input.

## Optical response

Each channel is fitted to sine and cosine at the measured generator setting with an offset and linear background. The phase reference is each record's CH1. Define the signed complex voltage ratio H = CH3/CH1. The inferred optical loop return would be H/(1−H) for equally scaled differential inputs and a linear operating point. A noise amplitude comparable to either numerator or denominator makes that inversion unreliable.

| Scope records | Frequency | CH1 peak | Records | Magnitude of fitted H | Local 95th percentile (V/V) |
|---|---:|---:|---:|---:|---:|
| 67–76 | 60 kHz | 2.9 mV | 10 | 2.63 | 3.96 |
| 77–78 | 60 kHz | 9.0 mV | 2 | 2.40 | 3.06 |
| 67–78 pooled | 60 kHz | both levels | 12 | 2.33 | 3.03 |
| 79–80 | 125 kHz | 9.1 mV | 2 | 0.25 | 2.15 |
| 81 | 225 kHz | 9.1 mV | 1 | 1.29 | 1.37 |

The local comparison uses 24 side frequencies separated by 2 kHz around each tone, combined across records with the same CH1 phase reference and drive weighting. It estimates the size of a chance coherent result against the local mixer spectrum. The percentile is descriptive. The side frequencies have different background levels and are not a formal confidence interval. The pooled estimate additionally assumes linear response across input amplitudes. There is insufficient evidence for a phase-margin estimate from these records.

## Electrical transmission

The broadband signals give high coherence between CH3−CH1 and CH4. Pooled, half-overlapping 250 µs Hann-window cross-spectra give the following response. Band centers have 4 kHz spacing.

| Frequency | CH4/(CH3−CH1) magnitude | Electrical phase | Magnitude-squared coherence |
|---|---:|---:|---:|
| 20 kHz | 2.02 | −54° | 0.983 |
| 40 kHz | 1.33 | −42° | 0.995 |
| 60 kHz | 1.13 | −33° | 0.998 |
| 124 kHz | 0.99 | −21° | 0.997 |
| 224 kHz | 0.92 | −17° | 0.976 |

At 60 kHz, CH2/CH4 is 0.908 V/V at +153°. Applying the previously measured pad factor of +0.031 V/V gives 0.028 V per volt of CH4 at the Matisse error input. The Matisse path's complex tuning coefficient from that jack remains unknown. If CH4 measures the Sirah input directly and the EOM has 0.93 MHz/V there at 60 kHz, roughly 3.3 MHz/V would produce a piezo correction one tenth as large as the EOM correction. Equal magnitudes would require roughly 33 MHz/V. These calculations describe the MON-derived command alone. A second command comes from the FPGA frequency discriminator.

## Branch isolation at the bench

Keep intermediate proportional offload, its integral off, and the EOM settings fixed. Compare bypass → single pole → bypass in the MON offload branch alone, matched in DC gain. For a slow crossover around 1 kHz or below, a 5 kHz pole adds 11° lag at 1 kHz and reduces the 60 kHz command by 21.6 dB. If the slow crossover is unknown, a 10 kHz first test adds 5.7° at 1 kHz and reduces the 60 kHz command by 15.7 dB. Include 1–10 kHz phase noise in the comparison to catch newly introduced slow peaking, together with 30–160 kHz phase noise, carrier power and duration within ±1 rad. Measure the actual filtered voltage at the Matisse input to verify the attenuation.

If this makes little difference, a separate comparison varying only the FPGA frequency branch tests the other path into the Matisse. A direct calibration of the specific Matisse external error jack at 30 and 60 kHz would then be preferable to extrapolating the 500 Hz direct piezo modulation calibration.

For further injection measurements at 60 kHz, the residual mixer noise corresponds to about 20 mV peak phasor uncertainty per 500 µs record. With a measured 18 mV peak sine and independent noise, 32 equivalent records would give an estimated 0.2 V/V RMS uncertainty in H. Use a repeat at 9 mV peak to check linearity. Scope averaging requires a trigger phase-locked to the generator. In raw captures the analysis aligns each record using CH1.

## Paired 136.53 ms I/Q captures

The generator was on the FALC inverting input. Drive amplitudes are measured at CH1. Embedded UTC capture times identify the last two complete archives despite their temporary download names.

| Start UTC | Drive frequency | Drive (mVpp) | Optical phase (rad peak) | Frequency deviation (kHz peak) | Reconstructed mixer / drive (V/V) |
|---|---:|---:|---:|---:|---:|
| 23:35:56 | 60 kHz checked | pre-mod label | unresolved | — | — |
| 23:37:47 | 60 kHz | 5.84, likely pairing | 0.034 | 2.02 | 1.55 |
| 23:52:39 | 60 kHz | 17.92 | 0.110 | 6.58 | 1.63 |
| 23:55:02 | 125 kHz | 18.12 | 0.047 | 5.87 | 0.67 |
| 23:56:38 | 225 kHz | 18.18 | 0.028 | 6.40 | 0.42 |

The coherent tone fit uses 16 blocks with a common phase origin within each record. Phase increments give frequency modulation, converted to phase modulation by division by the drive frequency with the finite-difference correction. The mixer reconstruction applies the sinusoid to the measured phase at every sample, with 184 mV peak amplitude and a zero crossing at the preferred optical phase. Fitting its voltage at the drive frequency accounts for the large background phase motion. Absolute mixer amplitude and zero-crossing calibration add systematic uncertainty. At the 18 mVpp setting the reconstructed 60 kHz voltage gain is 1.63 with complex standard error 0.10 from block scatter. This is an indication of peaking in the effective closed-loop injection response. No common timing match with the generator waveform was established, so these amplitude fits alone leave the optical phase margin and relative actuator contributions undetermined.

[Paired I/Q tone fits](paired_iq_tones.csv) · [Paired I/Q figure](paired_iq_tones.png) · [Scope phasor fits](capture_phasors.csv) · [Scope optical response and local noise](optical_response.csv) · [Electrical response](electrical_transfers.csv) · [Scope figure](closed_loop_injection.png)
