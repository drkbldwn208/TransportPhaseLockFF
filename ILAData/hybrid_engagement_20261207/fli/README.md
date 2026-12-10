# FALC fast integrator 9 and the slow frequency lock

The FLI capture at 20:57:59 UTC and the P-only capture at 20:25:58 UTC both contain 136.53 ms of D2 I/Q at 61.44 MS/s. The FPGA settings match. The new note records FLI switch 9 and a small gain increase. The scope and I/Q acquisitions share operating conditions but have independent trigger times. ALL0025 and ALL0026 duplicate one another on every recorded channel.

## Measured changes

| Metric | P only | FLI 9 and gain change |
|---|---:|---:|
| Coherent fraction of total beat power at the reference | 10.32% | 22.30% |
| 100 µs windows with span <1 turn and RMS <1 rad about the preferred phase | 12.9% | 39.6% |
| 100 µs windows meeting the same test at 0.5 rad RMS | 0/1365 | 0/1365 |
| Longest continuous interval spanning <1 turn | 0.569 ms | 1.215 ms |
| Completed windings per millisecond, both signs | 37.6 | 31.7 |
| Signed frequency noise in 2–8 kHz, RMS | 22.8 kHz | 49.3 kHz |
| Signed frequency noise in 200–300 kHz, RMS | 86.4 kHz | 59.1 kHz |

[I/Q comparison](iq/p_vs_fli.png) · [Window counts](iq/window_counts.csv) · [Band powers](iq/noise_bands.csv)

## Timing of the quiet intervals

Fold CH3 on the DAC updates determined from CH1 alone. The longest near-zero intervals in ALL0025, 27 and 28 last 1.81, 2.59 and 2.31 µs with a 1 MHz display bandwidth and ±40 mV interval. The first centers on a plateau midpoint. The other two span an edge. At full bandwidth, pooled occupancy for 0.8 µs intervals within ±60 mV is 9.7% near midpoints and 10.2% near edges. There are three independent 25 µs records.

In the long I/Q record the clock epoch relative to CH1 is unknown. Folding on the common 240 kHz cadence samples 32,512 complete holds per capture. For a 1.6 µs window within ±0.35 rad of the preferred optical phase, FLI occupancy ranges from 0.67% to 0.84% across the 16 clock bins. The variation is compatible with the blockwise randomized clock-phase control. With a looser criterion (3 µs phase span <0.25 turn about any phase) occupancy varies from 39.8% to 41.2%. A small periodic contribution is plausible.

[Scope with edge markers](scope/fli_scope.png) · [Scope voltage windows](scope/mixer_zero_by_update.csv) · [I/Q clock-fold metrics](quiet_iq_vs_update.csv)

## Next settings

Keep FLI 9, optical power, sweep setting, MON offload and X-box gain fixed. Use the same stable Matisse gain for a bypass → 50 kHz → bypass comparison; the prior stable gain with the 50 kHz pole serves as a starting point. The IIR coefficient readbacks in both matched captures give a 10.000 kHz unity-DC-gain pole with bypass selected. Program new coefficients before engaging it between captures. At 50 kHz the pole adds 9.1° of lag at an 8 kHz crossover, suppresses a 240 kHz component by 13.8 dB, and gives a 3.18 µs time constant. The voltage reaches 48% of a step at mid-hold and 73% after one full hold. An 80 kHz pole adds 5.7° at 8 kHz and suppresses 240 kHz by 10.0 dB.

Compare repeated 100 µs dwells and 2–8 kHz noise after settling. If smoothing CH1 has little optical benefit, compare a modest reduction of Matisse gain at fixed FLI settings. Check the actual Sirah input swing and its loaded limits against the large negative MON offsets before increasing FALC gain or adding another integration section.

## Equivalent paper scope trace

The simulated trace uses random Fourier phases and the published out-of-loop solid curve of Fig. 4 at a detector slope of 0.19 V/rad. The band-limited paper-equivalent RMS is 232 µV. The three unique CH3 scope files give 92–94 mV RMS in the same bins. The visualization uses the original 25 µs timebase, accounts for gaps between published frequency ranges, and shows the 8 mV scope quantization separately. [Time-domain comparison](paper/paper_scope_time.png) · [Paper](https://arxiv.org/pdf/physics/0507187#page=3)
