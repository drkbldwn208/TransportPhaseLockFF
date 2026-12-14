# Quieting the Matisse beat with one Red Pitaya

The objective for this test is to minimize the **relative optical beat phase**. The referenced laser stays in the loop. Noise originating in either laser counts against this goal. A quieter beat by itself does not determine the absolute Matisse linewidth.

## Bench sequence

1. Use the STEMlab 125-14 v1.1 with PYNQ. Extract the entire deployment ZIP together. Open [EOM_profiles.ipynb](EOM_profiles.ipynb). Leave the slow RFSoC frequency lock on and open the fast feedback. Keep the same optical power, reference lock gain, offload and mixer termination throughout the comparison.
2. Use the existing LV ±1 V inputs. Connect mixer IF → IN1, OUT1 → FALC INV, loaded MAIN → custom preamp → intermediate amplifier → intermediate electrode. Keep the normal mixer LO at the lock frequency. OUT2 is an independent test tone, muted by default.
3. Load once with `program_board = True`, then revert to `False`. Select `profile = "balanced"` and `mode = "filter"`. Check the printed applied state. A profile change mutes OUT1, clears its state and waits about 524 µs. **Open fast feedback before changes.** Bypass has much higher gain than filtered operation in several bands.
4. Set FALC shaping flat. With the fast path open, measure the 200 kHz voltage ratio from the actual INV input to loaded MAIN. Disconnect OUT1 from INV for this calibration. With 20 mVpp at INV, 15 mVpp at MAIN gives 0.75 V/V. Reconnect OUT1 and try 0.75, 1.5, 2.2 and then 2.6 V/V, stopping for clipping, growing sidebands, frequent loss of capture or excessive MON motion. The scale assumes a mixer slope of 0.18 V/rad. Scale by 0.18 divided by the measured slope magnitude in V/rad.
5. Record a slow-only baseline and then undriven I/Q at each stable setting. Check the sticky clip status **before** muting. Compare balanced → upper → balanced at a common gain. If 30–50 kHz dominates, include low. Watch 110–175 kHz, 205–225 kHz and 500–560 kHz in addition to 300–380 kHz.
6. These filters attenuate DC by about 27–28 dB. The low-gain flat trial can fail to capture even when the high-frequency design is stable. If drift or slow slips dominate, try an SLI upper corner near 1–2 kHz with other shaping flat. Begin one gain step lower. Monitor the piezo interaction and only then try 5 kHz. FLI 9 alone calls for a separate, much lower 0.3 → 0.5 → 0.7 V/V gain ladder. See the [trial guide](commissioning/README.md).

## Decide which trace wins

Use the same RFSoC channel, reference, decimation and duration. On the analysis computer with NumPy and SciPy, run

```sh
python beat_metrics.py balanced*.npz upper*.npz low*.npz > comparison.csv
```

Pass only filenames or patterns that exist. Rank usable shots by high coherent power, low wrapped phase RMS and few windings per second. Use 30–580 kHz RMS and the individual bands to diagnose why. Keep all shots, including failed captures. Compare medians over repeats and log failed captures separately. An apparent improvement that disappears on returning to the first setting may be upstream drift.

The coherent power fraction at the programmed reference is |mean(I+iQ)|² / mean(I²+Q²). This includes any receiver DC leakage. The wrapped RMS is centered on the mean phasor. The winding proxy counts entries into adjacent 2π phase zones with ±π/2 hysteresis. A strong carrier can coexist with windings. Treat fades, near-π increments or a weak center as warning flags. Welch spectra use unwrapped phase, including excursions, and remove a linear trend in each window. The first two [old-lock traces](validation/old_lock.csv) are examples from December 9. No measurements of the new image are included.

## What the three filters do

Each profile deliberately keeps the loop return small across the measured mode cluster. The controller leaves a gap in rejection there because the prompt and resonant responses can nearly cancel. See the [physical model and switch-off experiments](eom_response.pdf).

| Profile | Nominal 30–50 kHz median rejection | 300–380 kHz rejection weighted by the old bump shape |
|---|---:|---:|
| balanced | 6.1 dB | 1.34 dB |
| upper | 4.1 dB | 2.84 dB |
| low | 7.6 dB | −0.71 dB |

These are small-signal estimates for a flat FALC at 2.6 V/V. Negative rejection means peaking. The plot varies the input RMS in the upper band alone. It uses the *shape* of the old closed-loop bump with adjustable amplitude and the mean of two December 6 slow-only PSDs elsewhere. It cannot infer the upstream noise level from an old closed-loop trace. See [numerical results](commissioning/beat_target.csv).

![Predicted rejection and phase RMS](commissioning/beat_target.png)

At this gain the lowest predicted 30–580 kHz RMS changes from low to balanced near 0.46 rad and from balanced to upper near 0.91 rad of **slow-only** 300–380 kHz input. Those boundaries move with the disturbance elsewhere, the actual loop and the analog gain. A same-day comparison is more useful than these thresholds. Below 30 kHz, offload, drift and capture are outside this calculation.

## Implementation and limits

The 125 MHz signal path adds a correction to a delayed copy of the ADC input. It averages groups of four samples, runs 22 parallel complex modes at 31.25 MHz, sums their real parts and a direct correction, and holds each correction for four clocks. The 10-clock digital bypass latency is 80 ns. The model uses the earlier 219.65 ns connector delay including converters. Recheck it with the optional through sweep. Phase of the filter response is additional and frequency dependent.

For each mode the recurrence is u[n] = p u[n−1] + b x[n]. All profiles share p. Each bank selects b and the direct weight. The 18-bit constants represent p−1 and b with per-mode binary points. The 25-bit signed state uses nine fractional bits. Carrying the discarded rounding remainder into the next update reduces bias. The sum clips at the signed DAC limits. Internal state range was checked on the test sequence, without a guarantee for every possible input. [Weights](validation/profile_weights.csv) and [RTL response](validation/rtl_bode.csv) are included.

`falc_control` at 0x40030000 uses offset 0 bits 3:2 for balanced, low or upper (0, 1, 2), bits 1:0 for mute, bypass or filter (0, 1, 2). A bank change is accepted only with a mute request. At offset 8 bits 15:6 equal 0x357, bit 5 means settling, bits 4:3 indicate active bank, bits 2:1 indicate applied mode and bit 0 latches digital clipping until mute. The independent DDS uses OUT2. Optional DMA records IN1 and IN2 as paired signed 16-bit words at 15.625 MS/s.

The release includes [post-route timing](overlay/timing_summary.rpt), [resource usage](overlay/utilization.rpt), [DRC](overlay/drc.rpt) and [simulation checks](validation/rtl_checks.json). Setup and hold slack are small. The DRC includes DSP pipeline and generated AXI logic warnings. Vivado checks internal paths and ADC input timing. The inherited board constraints have no external output delays for the 18 DAC pins. The package check therefore compares the [reported DAC pin delays](overlay/pin_timing.rpt) with the [previous loop FRA](validation/loop_fra_pin_delays.csv) at both routing corners. This comparison detects changes in clock skew. Board-level setup and hold still depend on trace delays and converter timing. See [AD9767 interleaved timing, p. 25](https://www.analog.com/media/en/technical-documentation/data-sheets/ad9763_9765_9767.pdf#page=25). Analog stability, actual converter latency and the optical lock still require bench tests.
