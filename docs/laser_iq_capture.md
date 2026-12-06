# Shared laser I/Q recorder (B0 + IQ1, 2026-12-06)

Purpose: distinguish amplitude dropouts, phase oscillation and phase slips in
an external mixer/FALC laser lock, without changing its feedback calculations.
The old lean/B0 build has no laser recorder. This build adds one selectable
recorder for ADC224/3 and ADC225/1, sharing one dedicated S2MM DMA.

## Hardware

`laser_pll` exposes registered 24-bit I/Q observations after its existing DDC
and 32-tap FIR, before CORDIC or amplitude rejection. The signed integer representation is ADC counts ×256 (eight fractional bits).
The existing FIR runs while the acquisition output is muted. A seven-clock
qualification shift register preserves the original detector startup timing.
No stage is inserted in the feedback path. The observer registers add one
clock to the recording path only. Reference, capture, sweep, optional IIR,
output gain and direct-actuator controls remain B0-compatible.

`laser_iq_capture.v` selects one source at arm, sums 2^D samples in signed
40-bit accumulators, shifts to form a boxcar mean, and packs two signed int32
values into each 64-bit AXI beat. All eight fractional ADC bits are retained.
A finite record has one TLAST. A 4096-beat FIFO buffers DDR arbitration, then
`laser_iq_dma` writes to PS memory. No ready signal reaches the laser datapath.
A source gap is zero-filled and flagged; a full recorder output is flagged as
sample loss. Such a record is rejected by Python: timestamps are never silently
claimed contiguous after overflow. After the last beat, capture does not restart
until disarmed and rearmed. Arm=0 resets only the monitor and its FIFO.

- `laser_iq_control`: AXI GPIO at `0xA0560000`.
- `laser_iq_dma`: simple S2MM DMA at `0xA0570000`, 26-bit transfer length.
- Control channel at offset 0: bit 0 arm; bits 5:1 D=0..16; bit 6 input0/1;
  bit 7 reserved; bits 31:8 output sample count.
- Status channel at offset 8: bit 0 collecting; bit 1 final beat sent to FIFO;
  bit 2 sample loss; bit 3 invalid source; bits 7:4 format version 1;
  bits 31:8 samples queued. Final DMA completion is checked separately.
- Little-endian memory order: Q int32, I int32. Divide by 256 for ADC counts.
- DDC sample rate before monitor averaging: 245.76 MS/s.
- PYNQ limit: 8,388,607 complex samples, just under 64 MiB. Physical contiguous
  allocation and simultaneous DDR activity may impose tighter practical limits.

| D | Complex sample rate | DDR payload | Example uninterrupted duration |
|---|---:|---:|---:|
| 4 | 15.36 MS/s | 122.88 MB/s | 100 ms at 1,536,000 samples |
| 5 | 7.68 MS/s | 61.44 MB/s | 1 s at 7,680,000 samples |
| 8 | 0.96 MS/s | 7.68 MB/s | several seconds; cannot resolve 730 kHz dynamics |

A boxcar is not a sharp anti-alias filter. Large D can cancel a rotating vector
and imitate an amplitude dropout. Use D=4/5 for the present fast dynamics, repeat
at another rate, and do not concatenate separate captures as contiguous data.
Unwrapping is ambiguous if adjacent phase motion exceeds pi or amplitude drops
toward the noise floor. No absolute cross-device trigger alignment is provided.

## Software

Use `python_scripts/laser_iq_capture.ipynb` and `laser_iq_capture.py`. The helper
changes only its new GPIO and DMA. It works with the selected acquisition output
enabled or muted. The ADC and DDC reference must already be configured. Loading
a bitstream interrupts outputs; attaching with `download=False` does not load it.
The acquisition ID remains B0 because its register meanings are unchanged;
recorder presence plus the independent format 1 status identify this extension.

`capture_iq(ol, samples=..., decimation_log2=4, channel=0, save_path=...)` returns
I/Q float32 arrays (same fractional resolution), sampling metadata and JSON of
settings before/after. It rejects source gaps, overflow, DMA errors and detected
NCO changes. An NCO update followed by restoration within a capture cannot be
excluded by endpoint snapshots: avoid reference writes during records. Capture
interrupts disarm the recorder and stop its receiver before freeing memory.

`phase_response(record, modulation_hz, drive_peak_V=...)` fits offset, linear
drift and sinusoidal phase. For measured peak voltage V and phase amplitude
beta, tuning magnitude is f*beta/V Hz/V. No drive phase is recorded, so this
is not a complex actuator transfer function. The remaining slow feedback must
be negligible at f, or the measured gain includes its response. Check amplitude,
phase increments, fit residuals, half-drive linearity and repeatability.

The notebook explicitly documents the existing optional output low-pass. It
was bypassed by B0 `configure()`; recording does not enable it automatically.
The example 50 kHz filter must be selected between acquisition attempts.

## Changes and verification

Only two pre-existing RTL sources are edited: `laser_pll.sv` and its Verilog
wrapper. The new capture module, build/preservation scripts, testbenches, Python
helper, notebook and this document are additions. No transport, intensity,
photon, PDH or other handwritten controller sources are edited. Existing AXI
addresses/connections and RFDC settings are checked against the saved B0 design.
The necessary shared-memory interconnect gains one master input; PLL control
interconnect gains two slave slots. DDR contention can affect other DMA traffic,
so measure one high-rate recorder at a time initially.

Functional checks cover signed means/extrema, FIFO backpressure flags, invalid
samples, channel selection, lengths beyond the previous 20-bit limit, one-shot
TLAST, interrupted host cleanup, and FM fitting with known drift/amplitude noise.
A full laser datapath comparison with the saved B0 source checks identical
feedback after enable, disable/re-enable, source gaps and DAC stalls. The FFT
is stubbed identically in that comparison; the actual vendor FFT is synthesized
unchanged. Full routed timing and resource results are in the build package.

## Routed implementation results

Vivado 2024.1, xczu49dr-ffvf1760-2-e: setup slack **+0.035 ns**, hold
**+0.010 ns**, pulse-width **+0.534 ns**; no failing timing endpoints or
routing errors. Minimum checked bus-skew slack is +3.409 ns. Setup margin
remains small (previous B0 build: +0.054 ns). These are implementation timing
results, not measured ADC-to-DAC latency. Existing clock-methodology and legacy
CDC warnings remain; their constraints were not changed by this addition.

| Resource | Whole design | Board usage | Increase from B0 |
|---|---:|---:|---:|
| LUT | 82,528 | 19.41% | 2,937 |
| Flip-flops | 104,558 | 12.29% | 4,720 |
| BRAM tiles | 330.5 | 30.60% | 2.5 |
| UltraRAM | 3 | 3.75% | 2 |
| DSP | 412 | 9.64% | 0 |

The recorder arithmetic itself uses 392 LUTs and 221 flip-flops. The FIFO
maps to two UltraRAM blocks; DMA and its shared interconnect account for most
of the remaining increase. The frequency-control feedback has no extra
pipeline stages. Hardware DDR throughput still needs verification on the board.

A separate RTL check restored gain from 0.5 through 0.05 to 0.5 and enabled
then bypassed the exact 50 kHz filter. All 20,978 baseline/restored comparisons
were bit-identical for the prescribed input. This checks digital state
restoration; it does not imply that the external laser/piezo loop returns to
the same dynamical state.
