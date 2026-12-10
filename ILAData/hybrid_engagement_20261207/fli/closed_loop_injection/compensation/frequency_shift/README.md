# Optical response to compensation drive above 50 kHz

The 01:52:28 and 01:57:58 UTC I/Q notes specify 55 and 65 kHz, respectively. CH1 in ALL0091–93 and ALL0094–97 measures about 0.302 V peak in both cases. ALL0089–90 are part of the earlier 60 kHz series. CH2 follows the summed, attenuated compensation output, CH3 the mixer, and CH4 FALC MON. The optical and scope records are independent acquisitions.

| Drive (kHz) | Optical line (Hz) | Optical mirror (Hz) | Direct and mirrored optical FM (kHz peak) | Mirrored/direct FM | Ideal zero-order-hold voltage ratio |
|---|---:|---:|---|---:|---:|
| 55 | 54999.72 | 45001.91 | 7.11 ± 0.48 and 5.07 ± 0.39 | 0.71 | 1.22 |
| 60 (larger drive) | 59999.84 | 40001.80 | 16.18 ± 0.65 and 8.53 ± 0.35 | 0.53 | 1.50 |
| 65 | 64999.86 | 35001.81 | 7.01 ± 0.56 and 4.57 ± 0.35 | 0.65 | 1.86 |

The moving pair sums to about 100001.65 Hz. A real signal at a frequency above Nyquist and a signal at its complementary frequency produce the same sampled sequence up to phase. At the output of an ideal zero-order hold the amplitude ratio of the lower-frequency and higher-frequency copies equals the ratio of their sinc magnitudes, or simply the higher frequency divided by the lower frequency. An input filter evaluated at the injected frequency multiplies both copies. Their ratio does not identify that filter. The measurements also include output reconstruction, voltage-to-optical-frequency dynamics, and disturbance rejection by the active loops. Measuring optical FM avoids the extra frequency-dependent factor that conversion to optical phase would introduce.

To measure input rejection, drive both members of a pair in separate runs at equal calibrated external amplitude at the sampled input. Compare their response at the same output frequency. For instance compare 45→45 and 55→45 kHz. This isolates relative input attenuation when there is a single sampled input path and linear, reproducible operating conditions. A parallel analog path would complicate the result.

## Noise and return ratio

In ALL0091–97 the generator signal at the complementary frequency is below 0.4 mV peak. For a local estimate of ordinary MON noise entering the compensation path, project CH4 on both tones, remove them, and estimate its neighboring amplitude spectral density using the 500 µs scope segments. The measured MON and external-injection gains into the compensation summing node are close in magnitude. Scale the observed independent optical FM per generator volt by the nearby MON voltage noise. This gives 6–15 Hz/√Hz for individual image or direct contributions near the new tones, against 76–213 Hz/√Hz observed locally. This is a perturbative scale estimate using in-loop correlated signals. It excludes other analog inputs and higher-order images.

The optical phase PSD comparison uses the historical frequency-only and free-running records and two undriven hybrid records. Separate acquisitions do not establish the transfer from a common disturbance. In the 45–55 kHz band frequency-only phase RMS is 0.414–0.429 rad versus 0.224–0.225 rad hybrid. In the 55–65 kHz band it is 0.178–0.267 rad versus 0.289–0.294 rad. The median background near 50 kHz overlaps across runs. Several narrow peaks contribute disproportionately to integrated power.

At 60 kHz the earlier closed FALC input injection gave 0.734 MHz/V optical FM per generator volt and approximately 1.63 V/V reconstructed mixer output per generator volt. For equal differential input scale, T = mixer / injected reference and S = 1 − T, as complex phasors. A provisional cross-check assumes 1.125 FALC MON V per differential input volt, equal MON and Sirah input voltage scales and the historical 0.93 MHz/V actuator calibration at 50 kHz remains applicable at 60 kHz. Then |S| ≈ 0.734/(1.125 × 0.93) ≈ 0.70. Different slow-loop settings, frequency dependence, mixer operating point and MON/loading uncertainty limit this estimate. The phase margin of the optical loop remains unmeasured.

[Driven line fits](driven_lines.csv) · [Undriven optical noise by band](undriven_noise.csv) · [MON contribution estimate](offload_noise_scale.csv) · [Scope fits](scope_fits.csv) · [Comparison figure](drive_and_noise.png)
