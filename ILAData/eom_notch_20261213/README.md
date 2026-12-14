# Custom EOM stopband with FLI 9

The design goal is to reduce relative laser phase noise while passing most of the external disturbance through the lock uncorrected at 205–225 kHz. The comparison uses the custom preamp and loaded intermediate EOM electrode, FLI 9 only, 0.18 V/rad mixer slope, the archived FALC MON/error response as a proxy for MAIN/error, and 219.65 ns of RP bypass delay. The candidate headers in this directory are design outputs. The deployed RP images have their own fixed coefficients.

## Recommended for a first hardware test

The eight-mode controller in [alternate/](alternate/) retains the prior broad-notch design and adds three sections. In order of center frequency, their center gains are +7.23 dB at 99.31 kHz, −9.56 dB at 173.69 kHz and −10.35 dB at 217.51 kHz. Their denominator damping bandwidths are 16.70, 7.20 and 43.80 kHz. Each section approaches unity at DC and high frequency. The three additional sections and the earlier design are converted into one parallel modal bank. The prewarped filter coefficients are in [sos_31p25_MHz.csv](alternate/sos_31p25_MHz.csv) and the RTL parameters are in [controller_modes.svh](alternate/controller_modes.svh). The digital bypass latency remains ten ADC clocks in RTL. Post-route timing for these new coefficients still needs a build.

At a modeled FALC gain of 1.059 V/V at 200 kHz, this design reduces the peak triplet amplification and improves integrated 30–300 kHz and 50–300 kHz RMS on both slow-lock-only noise records, with worse rejection in part of 100–200 kHz. The five-mode alternative in the parent directory prioritizes the upper shoulder and can operate at 2.493 V/V with larger RP attenuation. It gives better rejection at 300 kHz but sacrifices some integrated 30–300 kHz performance. The experimental parallel-residue solution in parallel/ was also tested and is not the recommendation.

## How to reproduce the comparison

Run the following commands in this directory with the analysis dependencies already used in this project.

```sh
python make_coefficients.py --rtl
python validate.py
python alternate/verify_extra_sections.py --rtl
python plot_rejection.py
```

The modeled return is L(f) = K_mixer H_FM(f)/(i f) × H_FALC(f) × H_RP(f). For an external phase disturbance the residual PSD is the measured fast-open relative phase PSD multiplied by |1+L|⁻². For each controller the operating point uses 98% of the earliest gain at which |1+L| reaches 0.5 in the validation sweeps under ±2 dB, ±10° and ±20 ns delay error. The new candidates must additionally keep |L| at or below 0.25 across 205–225 kHz, testing a ±500 Hz shift in that cluster. The original three-mode overlay and the previous five-mode broad-notch overlay are distinct baselines. The comparison checks complex measured curves and individual repeats within the available 30–800 kHz coverage. Unmeasured frequencies, the actual piezo handoff, nonlinear phase slips and detector noise limit an inference about the full physical lock.

[Rejection plot](compared_rejection.png) · [Eight-mode predicted noise by band](alternate/validation_noise.csv) · [Eight-mode gain guard](alternate/validation_gain.csv) · [Clocked multitone simulation](alternate/rtl_test.csv)
