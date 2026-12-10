# Compensation-input injection with the hybrid laser lock engaged

ALL0082–86 and ALL0087–90 used two amplitudes of a 60 kHz sine at the compensation controller. CH1 measured raw drive, CH2 measured the summed and attenuated compensation signal, CH3 measured mixer IF and CH4 measured FALC MON. Each scope trace covers 500 µs. Each optical I/Q record covers 136.53 ms at 61.44 MS/s. The notes identify intermediate offload P, FLI 9, other FALC filters flat, X-box 50.6 and the FPGA frequency-error LPF at 50 kHz.

| Input | CH1 sine (V peak) | Optical FM at 60 kHz (kHz peak) | Optical FM near 40 kHz (kHz peak) |
|---|---:|---:|---:|
| Previous pre-modulation record | — | 0.77 ± 0.67 | 0.22 ± 0.29 |
| Previous FALC inverting input | 0.00896 | 6.58 ± 0.43 | 0.29 ± 0.30 |
| Compensation input, ALL0082–86 | 0.2032 | 8.05 ± 0.53 | 4.78 ± 0.46 |
| Compensation input, ALL0087–90 | 0.4040 | 16.17 ± 0.67 | 8.52 ± 0.37 |

The peak optical frequency deviations come from native-sample phase increments followed by low-pass decimation and coherent sine fitting. Errors give the complex standard error across sixteen sections of a record. Fitting the phase progression gave 40,001.7 and 40,001.8 Hz. Both 40,000 and 40,002 Hz fits are exported so the effect of a 2 Hz frequency mismatch during 136 ms is visible. The frequency-resolution result relies on coherent phase progression for well-resolved lines. The scope and I/Q records have no established common trigger. CH1 is only 0.1–0.6 mV peak at 40 kHz across the nine traces.

## Relative size of the two feedback paths at 60 kHz

In scope voltage units let the CH2 phasor be B times MON plus J times raw compensation injection. The local fit gives B = 0.913 V/V at +154° from the lines flanking the tone, and J = 0.925 V/V at −26.4° after subtracting the MON-correlated part at the tone. Thus the independent drive at CH2 is about 0.188 and 0.374 V peak. Both data sets give about 43 kHz peak residual beat-frequency deviation per recorded volt of externally added CH2 signal. This includes the closed EOM and frequency loops. The CH2/MON magnitude resembles the earlier tap ahead of the pad. Establishing absolute jack volts would require verifying the conversion between the current scope reading and that jack. A common scale factor on CH2 cancels from B/J.

Let E and P be the effective optical responses per MON volt delivered along the EOM branch and per CH2 volt along the piezo branch, respectively. Represent the independent FPGA loop consistently in both measurements. In a linearized single-frequency model both external injections have the same feedback denominator. Raw compensation injection acts through JP, and FALC-input injection acts through F(E+BP), up to its input sign. F is the FALC response in MON volts per differential input volt, about 1.13 V/V at this frequency. This yields the magnitude ratio

    |BP| / |E + BP| = |FB/J| × |optical FM per raw compensation V| / |optical FM per FALC-input V|
                      ≈ 1.11 × 40 / 734 ≈ 0.060.

The directed optical phasors have unknown relative phase. Large opposing terms at 60 kHz would give a much larger ratio. This estimate assumes comparable optical operating points and attributable MON response in B. Mean beat amplitudes in the earlier FALC and the two new compensation runs were 742, 564 and 583 ADC counts. Single-tone ratios describe residual same-frequency response with both loops active. Frequency conversion, slips and a change in mixer slope can limit their applicability elsewhere.

The current scope-only check gives roughly 0.068 V/V pooled CH3 per raw injected volt at 60 kHz. Combined with the measured 1.13 MON volts per CH3 volt and B/J, this gives about 0.08 V/V of MON-returned command per independently injected volt at CH2. Record scatter and correlated contributions to CH2 limit the precision.

## Conversion around 100 kHz

The driven optical lines sum to about 100,001.7 Hz. Earlier, high offload gain produced lines at about 6.53 and 93.46 kHz. In an additional check on undriven I/Q, the paired-frequency optical FM coherence was elevated even with the MON offload disabled. In that record the median squared coherence across complementary frequencies was 0.057 for pairs summing to 100,001.7 Hz, versus 0.008–0.015 for four nearby control sums. The check uses 68 nonoverlapping 2 ms windows and lower members of each pair from 10 to 47.5 kHz. It tests correlation of the sum of Fourier phases with the independently estimated 100 kHz clock offset. This statistic does not assign a fraction of noise to a particular actuator.

A 55 and 65 kHz injection should move the second peak to 45 and 35 kHz if it is a difference product. A sampled controller or mixing with a periodic disturbance anywhere along the affected path could produce this. Changing only the offload-output filter in a bypass → filter → bypass comparison measures the net benefit for unforced phase fluctuations.

[Figure](compensation_response.png) · [Optical fits](optical_lines.csv) · [Scope fits](scope_fits.csv) · [Undriven paired-frequency check](undriven_frequency_pairs.csv)
