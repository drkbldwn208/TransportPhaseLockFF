# Transport 2:1 phase-lock audit — 2026-11-30

This is a read-only review of the existing transport phase lock, not the newer
laser PLLs. Only files in this analysis directory were created. No RTL, IP,
block-design, notebook, or bitstream was changed, and no build was started.

## What changed in the transport path?

Compared repository HEAD `597cbe5ae7204c0f899ea0135a132a2655e44b42` with
`43473c9` (2026-10-05, before the laser-PLL changes in this conversation):

- No changes to `PhaseExtractor.sv`, `PhaseExtractor_Wrapper.v`,
  `cordic_arctan.xci`, the transport phase-subtraction/controller/NCO source
  files checked, sign extension, or `axis_tlast_gen.v`.
- No changes to relevant transport extractor/controller/DMA component
  parameters or the RFDC settings for ADC224/0, ADC224/2, ADC225/0, ADC225/2.
- The transport phase/error/control datapath connections remain. ILA taps
  were removed; other logic was added to the shared clock/reset networks.
- The shared DMA memory interconnect changed from 8 to 10 slave inputs.
  This does not prove increased contention, but DMA timing need not remain
  identical across builds or concurrent uses.
- The existing November 25 post-route timing report has WNS +0.060 ns,
  WHS +0.010 ns, and zero failing constrained endpoints. This is the saved
  report, not a new timing run or confirmation of the board's loaded image.

Relevant source files are under `TransportPhaseLockFF.srcs/sources_1/new/`.
The BD is `TransportPhaseLockFF.srcs/sources_1/bd/design_1/design_1.bd`.

| Signal | ADC input pair | Extractor | Phase debug DMA |
|---|---|---|---|
| 85 MHz reference | ADC224/0 = I; ADC224/2 = Q | `PhaseExtractor_Wrapp_0` | `axi_dma_1` |
| 170 MHz beat | ADC225/0 = I; ADC225/2 = Q | `PhaseExtractor_Wrapp_1` | `axi_dma_0` |
| 2 × reference phase − beat phase | both above | `ErrorSignal_Wrapper_0` | `axi_dma_2` |

These are the notebook's nominal frequencies; the analysis of overload applies
at other frequencies too. Each input stream supplies eight 16-bit samples per
245.76 MHz clock, corresponding to 1.96608 GS/s.

## Numerical CORDIC overload

The code packs the raw signed ADC words directly as `{Q, I}`. No input scaling
is applied. The IP is AMD CORDIC v6.0, ArcTan, 16-bit SignedFraction input,
12-bit Scaled_Radians output, coarse rotation enabled, automatic precision and
iteration count, truncation, and no scale compensation. It is nonblocking.

The input format has two integer bits: raw code 16,384 represents +1. The
ArcTan specification limits each component to ±1. Therefore the documented
input domain corresponds to each ADC component staying within ±16,384 codes,
or half the ADC full-scale amplitude. This is a guaranteed-domain limit;
it is **not** the amplitude at which this model first shows large errors.

`analyze_transport.py` calls the actual AMD bit-accurate C model shipped with
the generated `cordic_arctan` IP. The small adapter `cordic_model.cpp` applies
the current IP parameters. It sweeps clean balanced quadrature sinusoids,
including 14-bit ADC quantization MSB-aligned to 16 bits. It is not a full RTL
timing simulation or a hardware measurement. Out-of-spec model behavior is
useful diagnostically but is not a vendor guarantee.

The first maximum phase error above 1° occurs near amplitude 0.8588 of ADC FS:
about 28,141 peak codes, −1.322 dBFS. At 90% FS the maximum angular error is
28.30°, despite neither ADC clipping. See `results.json` for the sweep summary.

The output phase conversion for the raw DMA words is:

```python
phase_rad = signed_phase_codes * np.pi / 512
```

The normal sawtooth spans about −512…+511 codes. Its quantization step is
0.006136 rad = 0.35156°. A normal ±π wrap is not a fault. Overload gives
additional steps/plateaus *within* that ramp, repeating versus input phase.
I/Q imbalance makes the vector length vary with angle, and noise near the
overload boundary can make threshold crossings intermittent.

`cordic_overload.png` compares this numerical overload with idealized ADC
hard clipping and 20% I/Q gain imbalance. Those last two curves use an ideal
floating-point atan2 to isolate their effect: they usually bend the ramp
smoothly rather than making the distinctive numerical steps. Severe offset
or a quadrature error that takes the vector near zero can also cause sharp
phase changes; that possibility is not ruled out by these examples.

If confirmed, the minimal proposed RTL correction is an **arithmetic right
shift of both signed components by one before the CORDIC**. This fits the
documented domain across the ADC range, preserves phase apart from input
quantization, and needs no additional pipeline cycle. It has not been applied.

## Approximate RF power thresholds

Use the ZU4xDR table in DS926 v1.14: nominal 1 Vpp differential full scale into
100 Ω with DSA = 0 dB. Assume RFDC digital gain is unity and the ADC stream
uses its full signed range. This is a nominal conversion; analog input
response, attenuation, mismatch, calibration, and cable losses affect it.

For a sinusoid, P = Vpp²/(8 R). Thus:

| Condition | Per-component peak ADC code | Differential Vpp | Power at each ADC differential port |
|---|---:|---:|---:|
| Documented CORDIC component limit | 16,384 | 0.500 V | −5.05 dBm |
| Large-error onset in this C model | ≈28,141 | 0.859 V | ≈−0.35 dBm |
| Nominal ADC full scale | ≈32,768 | 1.000 V | +0.97 dBm |

For an ideal 3 dB quadrature splitter, the common input power is 3.01 dB
higher: the modeled onset is about **+2.66 dBm at the splitter input**, plus
hybrid excess loss, balun loss, and cable loss. The documented-domain upper
level at that same input is about **−2.04 dBm**, plus those losses. Add any
enabled ADC DSA attenuation; account separately for any digital gain.

These are per-ADC powers, not the total across both I and Q converters. If
instead measuring each differential P/N leg separately into matched 50 Ω,
equal opposite legs each carry half the differential power: subtract 3.01 dB
from the table's power. Loading must match for that conversion to apply.

Raw I/Q peak codes are a better threshold check than nominal generator power.
The current phase-only DMAs do not preserve amplitude information.

## A second mechanism: gaps in the debug capture

The following behavior is longstanding, not introduced in this build:

- `PhaseExtractor.sv` ignores the CORDIC output TVALID (lines 78–83).
- `PhaseExtractor_Wrapper.v` passes input TVALID directly to output and
  propagates downstream TREADY upstream (lines 50–52), without accounting for
  CORDIC latency or holding its output while stalled.
- Sign extension and `axis_tlast_gen` also contain no sample buffer.
- The RFDC ADC ignores TREADY; the two input broadcasters have
  `HAS_TREADY=0`. The converters and CORDIC therefore continue while the
  DMA cannot accept a word. Output validity is additionally misaligned if
  input validity changes, although it is normally continuously asserted.

Consequently these phase debug captures are not guaranteed to contain
contiguous ADC samples. Each DMA is presented with 128 bits × 245.76 MHz =
3.93216 GB/s before stalls. A DMA/DDR pause can omit complete eight-sample
words. The buffer has no timestamps to indicate this. It can look like a
phase jump even when the actual phase sent to the feedback arithmetic was
continuous. This mechanism does not by itself explain independently measured
degradation of the real lock.

`dma_gap_fingerprint.png` illustrates a single omitted eight-sample word:

- At 85 MHz, apparent phase offset = +124.51°.
- At 170 MHz, apparent phase offset = −110.98° modulo 360°.

This is an illustrative sample-selection model, not an observed TREADY trace
or a full DMA simulation. It predicts discontinuities at eight-sample word
boundaries; actual gaps can be multiples of eight. The I and Q are not
misaligned by this output-only omission.

## Useful discrimination tests

1. Add 6–10 dB attenuation **before the quadrature splitter**, reducing I and
   Q together. Repeat the same phase capture. Numerical overload should
   disappear once the input is below its threshold. Attenuating one arm alone
   also changes quadrature balance, making the test harder to interpret.
2. Check whether anomalies recur at the same RF phase every cycle, or instead
   introduce persistent offsets at sporadic eight-sample boundaries. The
   former favors overload; the latter favors capture gaps. RF/ADC faults can
   also cause sporadic jumps, so neither fingerprint alone proves the cause.
3. Read ADC224/0, /2 and ADC225/0, /2 FIFO flags and current DSA/mixer/QMC
   settings. Nonzero FIFO flags require separating historical events from
   active faults. Clean FIFO flags do not rule out output DMA sample loss.
4. Compare a single DMA capture with simultaneous captures/other DMA traffic.
   Save the raw signed phase array rather than just a screenshot. The
   reference and beat records need not have identical capture gaps.

## Reproduce

From the project directory, with NumPy, Matplotlib and g++ installed:

```bash
python analysis/transport_phase_audit_20261130/analyze_transport.py
```

The vendor C model is extracted and compiled in a temporary directory. Its
libraries are not copied into this analysis package. `model_sweep.npz` stores
the amplitude sweep and angular-error statistics; the figures are PNGs.

## Sources

- [AMD PG105 CORDIC v6.0](https://www.amd.com/content/dam/xilinx/support/documents/ip_documentation/cordic/v6_0/pg105-cordic.pdf): ArcTan component range, signed fractional / scaled-radian formats, and nonblocking operation.
- [AMD DS926 RF-ADC electrical characteristics](https://docs.amd.com/r/en-US/ds926-zynq-ultrascale-plus-rfsoc/RF-ADC-Electrical-Characteristics): use the **ZU4xDR** table for this XCZU49DR; nominal 1 Vpp, 100 Ω, DSA = 0 dB.
- [AMD PG269 RF-ADC stream ports](https://docs.amd.com/r/en-US/pg269-rf-data-converter/AXI4-Stream-Related-Ports-for-RF-ADCs): ADC TREADY is not used by the IP.
- [AMD PG269 RF-ADC features](https://docs.amd.com/r/en-US/pg269-rf-data-converter/RF-ADC-Features): 14-bit Gen-3 ADC data is MSB-aligned in the 16-bit datapath.
