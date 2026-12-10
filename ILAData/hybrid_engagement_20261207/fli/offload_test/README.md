# MON-to-piezo offload measurements

The three ADC224/3 I/Q captures on December 7 each span 136.53 ms at 61.44 MS/s. Their notes give FLI 9, other FALC filters flat, X-box 50.6 and the FPGA frequency-error low-pass at 50 kHz. The FPGA settings read back identically in all three. The external offload box had its integral term off. The comparison uses the filenames for the P settings.

| Metric | Off | Intermediate P | High P |
|---|---:|---:|---:|
| Beat power coherent at the programmed reference | 22.68% | 50.72% | 31.46% |
| Confirmed windings in record | 5,054 | 57 | 1,091 |
| Longest interval between confirmed windings, ms | 1.37 | 24.65 | 1.91 |
| Fraction of possible 1 ms intervals free of a confirmed winding | 0.92% | 71.66% | 4.89% |
| Unwrapped phase RMS at 1–10 kHz, rad | 30.48 | 0.80 | 8.01 |
| Unwrapped phase RMS at 200–300 kHz, rad | 0.231 | 0.227 | 0.226 |

Coherent power is the squared magnitude of the complex mean divided by mean I/Q power. A counted winding requires reaching within 0.1 turn of an adjacent equivalent phase. The interval statistic weights all possible start times equally within the record. It permits crossings of ±π followed by a return, and even an unwrapped peak-to-peak span greater than 2π. Unwrapped phase spectra include windings. Their low-frequency power includes the effects of completed slips as well as disturbances that could have initiated them.

### What CH3 sees during the 24.65 ms gap

The gap between center-change confirmations runs from 86.534 to 111.187 ms in the intermediate-P I/Q record. In its middle 100 µs the phase ranged from −1.62 to +2.55 rad. An ideal quadrature mixer with 184 mV peak would produce essentially the full 368 mV swing. In the whole capture, the longest uninterrupted interval within ±π/2 of a single preferred phase was 182 µs. Zero 1 ms windows met that condition. The 71.66% entry above measures a different property.

The measured CH3 records had 13, 12, 7, 51 and 16 traversals between opposite ±140 mV thresholds per 100 µs (ALL0060–64). The ideal mixer projected from 100 µs slices in the 24.65 ms gap, with phase interpolated to the 25 MS/s scope rate, gives 7–18, median 13. ALL0063 was much busier. The electrical and I/Q records have no shared time stamp for aligning these events and no verified one-to-one gain mapping. [Full-rate phase and mixer comparison](mixer_dwell_audit.png)

The narrow sidebands distinguish changes with offload gain. At high P the optical beat has strong frequency modulation at 6.533 and 93.457 kHz, which sum to 99.990 kHz within the 29.3 Hz spectral resolution. At 186.9 and 200.0 kHz the complex-field lines stand out much more clearly than any corresponding line in instantaneous frequency. Phase modulation can generate these optical harmonics and combinations. The data do not identify the physical source of the 100 kHz relationship.

## Scope scaling

ALL0058/59 contain the older 100 kHz driven test. ALL0060–64 each span 100 µs. Across the pad, CH1/CH2 is +0.0312 V/V in ALL0063 and +0.0303 V/V in ALL0064 over 10–160 kHz. Thus a 1 V AC excursion at CH2 delivers about 31 mV to the Matisse error port in this band. The complex CH2/CH4 gain estimate uses the summed CH2–MON cross-spectrum divided by summed MON power, after mean subtraction and Hann windowing.

| Scope record | CH2/CH4 magnitude at 80–120 kHz (V/V) | Phase | Delivered magnitude using 0.031 V/V pad (V/V) |
|---|---:|---:|---:|
| ALL0060 | 0.86 | +148° | 0.027 |
| ALL0061 | 0.93 | +142° | 0.029 |
| ALL0062 | unresolved | — | — |
| ALL0063 | 0.80 | +146° | 0.025 |
| ALL0064 | 0.79 | +149° | 0.024 |

ALL0060/61 delivered values assume the same pad. Phase near +145° is consistent with inversion plus about 35° of lag. These measurements characterize the electrical box in this band. Ten-kilohertz native scope resolution, noise and unknown exact scope-to-I/Q gain correspondence limit any inference about the knob setting at DC or optical offload crossover.

## Next bench tests

1. Repeat intermediate → high → intermediate in settled runs with the same FPGA and fast-loop settings. Record at least several I/Q traces per setting. Compare duration inside ±π/2 of the preferred phase, center-change rate, coherent power and the 6.53/93.46 kHz lines separately.
2. Check if a 100 kHz source is present at the FALC, offload summer or reference detector. Disable or retune a known source and repeat. The frequency shift of the associated lines is a stronger test than their amplitude alone.
3. Measure the offload return ratio with both locks running, using an independent small sine summed after the offload P box and pad. Measure the injected phasor and the signed offload contribution at the summing node in the same voltage units. With additive injection, the return ratio is minus the offload contribution divided by the sum of the two phasors. The normal FPGA correction stays connected separately. Use long enough records for at least ten periods per point. Include 0.2, 0.5, 1, 2, 4 and 6.5 kHz and check amplitude independence.
4. If a slow crossover near 1 kHz is established and the branch is passing excess high-frequency command, try a single 5 kHz pole only in the MON offload branch at the same DC gain. This adds 11° of lag at 1 kHz and attenuates 93.5 kHz by 25 dB. Recheck the crossover and 6.5 kHz peaking before increasing P. A crossover near 6.5 kHz would merit reducing P before introducing that pole.

## Plots and data

- [Time-domain windings and intervals between confirmed center changes](winding_intervals.png) and [interval fractions](winding_intervals.csv)
- [Beat and phase spectra](spectrum/offload_spectra.png), [narrow spectral lines](spectrum/narrow_lines.png) and [integrated phase and frequency noise](spectrum/phase_bands.csv)
- [Scope voltages](scope/offload_scope.png) and [complex channel ratios](scope/voltage_transfers.csv)
- [Waveforms around intermediate-gain escapes](slips/intermediate_escape_waveforms.png) and [winding statistics](slips/slips.csv)
