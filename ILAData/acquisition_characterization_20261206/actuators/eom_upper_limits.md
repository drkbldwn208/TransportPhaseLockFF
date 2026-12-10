# Conditional EOM response limits and search for a mistaken modulation frequency

## Coherent 50 kHz response

Twenty nonoverlapping 54.6125 ms blocks were analyzed per record. A linear trend
is removed per block, then Hann-weighted complex sinusoid phasors are calculated.
The coherent response is their complex mean, not the mean positive amplitude.
A two-dimensional Hotelling confidence ellipse estimates the unknown phase and
amplitude of that mean. The reported upper magnitude is the mean magnitude plus
a circle enclosing the ellipse; this is conservative within the statistical
model. These are **nominal 95% bounds assuming approximately independent,
stationary block noise and a steady coherent tone**. Without a recorded drive
reference, they do not include unknown modulation-frequency jitter or source
phase noise. The small software averaging attenuation is corrected.

| Record suffix | Upper FM peak at exactly 50,000 Hz | Conditional gain if actual 500 mVpp | Conditional gain if actual 1 Vpp |
|---|---:|---:|---:|
| 000009 | 676 Hz | 2.70 kHz/V | 1.35 kHz/V |
| 000149 | 453 Hz | 1.81 kHz/V | 0.91 kHz/V |
| 000308 | 597 Hz | 2.39 kHz/V | 1.19 kHz/V |

An unknown but stable frequency between **49,990 and 50,010 Hz** was searched on
81 templates, with a conservative Bonferroni adjustment for the search. Upper
FM amplitudes were 1.048, 0.994, and 1.090 kHz at the tested frequencies. Allowing
a few percent for a tone between templates and rounding upward gives a useful
conservative summary of **1.2 kHz peak**, or **4.8 kHz/V at 500 mVpp actually
delivered** (**2.4 kHz/V at 1 Vpp**). The voltage ambiguity is the generator's
50-ohm versus high-impedance display convention, not a measured gain variation.

**These are limits on a coherent response in the recorded signal, conditional
on the stated drive actually reaching the live actuator input.** They are not
an unconditional upper bound on intrinsic EOM tuning. The undetected line may
still reflect an incorrect frequency, muted/disabled signal path, missing
voltage, amplifier operating mode, or another unverified physical condition.
They also do not bound broadband modulation distributed over unknown
frequencies. The slow frequency loop was active, so even a detected response
would be a closed-loop measurement unless its effect at 50 kHz is negligible.

## Search for other prominent lines

The three EOM records were compared with frequency-lock-only records 234303 and
234633. All spectra use the **same 480 kS/s software frequency stream, 131072-point
Hann windows, 50% overlap, and 3.662 Hz bins**. Phase is extracted before software
averaging. A moving ~9.4 kHz harmonic family is compared around its measured
frequency separately in each record; comparing a fixed frequency window would
mistakenly label its drifting harmonics as new modulation.

- **~1.044 kHz:** about **101 kHz equivalent peak FM** in each EOM record and
  101–104 kHz in the frequency-lock baselines. It is already present, not evidence
  of the injected drive.
- **~9.43 kHz:** about **64–66 kHz equivalent peak FM**, with substantial harmonics.
  The clean baseline 234633 already has the same family near **9.397 kHz**, about
  65 kHz fundamental. Its second through fifth harmonics are approximately
  52, 46, 41, and 22 kHz peak, compared with 55, 49, 44, and 23 kHz in the EOM
  records. Thus the family mostly shifted in frequency rather than appearing
  with the purported modulation. Baseline234303 is less stationary/noisier.
- Lines around **49.043 and 50.958 kHz**, each about **4.3–4.6 kHz equivalent peak
  FM**, are also present with similar strength in the clean baseline. They do
  not provide evidence that the generator was set near 50 kHz but misread.
- The broad search covered **10 Hz–200 kHz**. It does not identify a convincing
  new isolated drive line at one of the obvious alternative decade settings.

For specific possible mistaken settings, integrated band powers converted to
an *equivalent sine peak* are:

| Band center and half-width | EOM records | Clean baseline234633 |
|---|---:|---:|
| 50 Hz ±10 Hz | 2.37–2.50 kHz peak equivalent | 1.15 kHz |
| 500 Hz ±10 Hz | 24.9–36.0 kHz | 24.4 kHz |
| 5 kHz ±10 Hz | 182–206 Hz | 214 Hz |
| 50 kHz ±50 Hz | 1.36–1.53 kHz | 1.43 kHz |

These values integrate all noise in the band and are **not fitted coherent
sines**. The increased 40–60 Hz power is a possible change worth noting, but not
proof of a mistaken 50 Hz drive or of any actuator calibration; slow drift and
mains-related changes can contribute. The 500 Hz and 5 kHz comparisons show no
clear new driven feature. The 50 kHz band is essentially unchanged from the
clean baseline, corroborating the coherent-tone non-detection.

## Minimal next measurement

1. Observe the actual waveform at the Sirah modulation input while normally
   connected, recording frequency and peak-to-peak voltage. Confirm amplifier
   enable/mode and whether any DC/AC input selection is involved.
2. Record short consecutive injection-off / injection-on / injection-off IQ
   captures. Keep all controller settings fixed. Use a distinct frequency away
   from the existing 1.044 kHz and 9.4 kHz families, for example 30 kHz, provided
   the measured drive reaches that input and the slow loop is negligible there.
3. Repeat at half voltage. A valid linear response should halve in FM amplitude
   and reduce line power by a factor of four. Only then infer Hz/V and use that
   gain to calculate EOM voltage headroom.

`eom_against_baseline_matched.png` shows the comparison.
`eom_conditional_bounds.json` stores the full estimates and alternative-line
integrals. `eom_bounds_and_lines.py` reproduces them. No hardware or original
measurement files were modified.
