# TransportPhaseLockFF change report • 15 December 2026

This report compares the saved project immediately before the pump and recorder edits with the project used for this build. The working tree already contained the transport feedforward, phase P and GPIO changes. A separate section below identifies those differences from the 14 December overlay.

## What changes for a normal shot

Use **GPIO17 mode 0**, the same photodiode (PD) HLS settings and the same DMA6 waveform in ADC counts. Remove writes to the retired intensity diagnostic and linearization registers, even writes of zero. The current pump and recorder setup is in the [control handoff](pump_transport_controls.md). The [test report](pump_transport_tests.md) gives the scope of the equivalence check.

| Path | Before this task | In this build |
|---|---|---|
| PD sensing | RFDC receiver, 15-tap input filter and HLS | Same receiver, filter and HLS |
| PD request | DMA6 or GPIO11 | Same selection plus an optional signed photon correction |
| Normal DAC command | HLS, mux, disabled linearizer and disabled probe | HLS, mux and one register preserving the old DAC latency |
| GPIO9 manual DAC | Selected inside the probe | Selected in the mux after a clock crossing. Allow it to settle before triggers. |
| Photon-only mode | L17 starts a direct DAC window and the streamer could start as well | L17 starts the DAC window alone. DMA6 remains queued if previously loaded. |
| Photon-assisted ramp | Unavailable | L17 starts DMA6, then G13 or a count criterion enables a bounded additive correction |
| Transport measurement | Independent debug streams | Additional accepted-start phase record. The feedback datapath has no added register. |

## Pump

- [servo_mux.v](../TransportPhaseLockFF.srcs/sources_1/new/servo_mux.v) owns the shot timer, config latch, trigger choice, trim addition and manual DAC override. GPIO17 channel 1 grew from 1 to 32 bits. Its duration channel retains 245.76 MHz clock units.
- [photon_counter_nested/main.cpp](../hls_sources/photon_counter_nested/main.cpp) and the packaged HLS 2.0 IP replace the old photon component at the same instance and AXI offsets. The original standalone arithmetic is preserved for mode 1. The new modes update the PD request once per bin. The original photodiode HLS and both external Vitis projects were left alone.
- The continuing ramp supplies the nominal power. The first complete regulation bin establishes the prior count error. Each later bin adds the incremental P and I terms to the last correction actually allowed by the slew, rail and trim limits. Zero nominal request always overrides the trim. The inner PD controller still has its own dynamics and limits.
- [constraints.xdc](../TransportPhaseLockFF.srcs/constrs_1/new/constraints.xdc) assigns the unused J46 PMOD0_4_LS signal to G13. A separate instance of the existing debounce circuit qualifies the rising edge. G13 never starts a ramp. L17, N14 and M17 keep their original assignments.
- Removed 18 blocks from the [block design](../TransportPhaseLockFF.srcs/sources_1/bd/design_1/design_1.bd). These comprise the linearizer, probe, shot capture, nine control/status GPIOs, two DMAs, two FIFOs, the old AXI interconnect and the orphan constant. Nine obsolete HDL and memory files were dropped from the project fileset. Their original sources remain on disk for historical builds.
- The DMA4 phase calibration helper and notebook accept the new hardware without probing a deleted feature register. The DMA6 upload helper rejects packets explicitly labeled `power_codes` on a design without the calibrated controller. Existing ADC-count packets keep their format. Disable optional intensity shot recording.

## Transport phase measurement

[transport_phase_capture.v](../TransportPhaseLockFF.srcs/sources_1/new/transport_phase_capture.v) taps the signed 8 × 20-bit residual entering the PI. It registers the tap, reduces eight lanes in three pipelined stages and runs a third-order CIC with 32-fold decimation. The 38-bit integrators and combs operate modulo 2³⁸. This width covers the signed 23-bit lane sum and the CIC gain of 2¹⁵. Matching widths cancel integrator wrap in the differences. Each stage has one adder or subtractor. There is no new generated clock.

The recorder emits 32-bit signed samples and uses a 512-word synchronous FIFO. At 7.68 MS/s the FIFO covers about 66.7 µs of blocked output. The recorder never applies backpressure to the transport. If it loses a sample, it finishes the packet with the loss flag set. [transport_phase_capture.py](../python_scripts/transport_phase_capture.py) rejects incomplete or flagged records and computes RMS and the one-sided PSD on the processor.

## AXI map

All 65 retained CPU windows in the pre-edit project kept their base addresses and ranges. Eleven intensity windows were retired. Two windows were added. The 14 December overlay already used the DMA5 address for a transmitter. That old DMA5 role was removed before this task.

| Instance | Base address | Use |
|---|---|---|
| `fast_servo_controller_0` | `0xB0030000` | Existing PD PI |
| `photon_counter_contr_0` | `0xB0050000` | Photon HLS 2.0 |
| `axi_gpio_17` | `0xA0100000` | Mode, trim cap, threshold and duration |
| `axi_dma_6` | `0xA0050000` | Pump schedule, MM2S |
| `axi_dma_7` | `0xA0060000` | Reference dwell schedule, MM2S |
| `axi_dma_5` | `0xA0040000` | Phase samples, S2MM only |
| `transport_phase_control` | `0xA0580000` | Recorder arm, length and status |

The five PDH register connections moved to M12–M16 of `pll_extension_axi` after removing the intensity interconnect. M17 on that interconnect serves the new recorder GPIO. These are AXI port numbers. Physical trigger M17 is separate. DMA5 uses the free AXI control port M10 and DDR SmartConnect S04. Photon DMA3 and laser I/Q moved to S07 and S08 so the memory interconnect shrank from 11 to 9 inputs. The RFDC, photodiode HLS, PDH generator and laser PLL settings are unchanged. Vivado regenerated crossbar IDs, clock metadata and six tap defaults for the disabled PS SD0 peripheral.

## Also present relative to the 14 December overlay

These transport changes were already in the workspace when the pump work began.

- GPIO0 channel 2 bit 1 selects actuator frequency feedforward during an active internal reference ramp. The actuator center word is reduced by the signed DMA7 offset. Bit 0 adds direct phase P to the existing frequency PI. The bits default low.
- GPIO14 channel 1 now holds signed phase P gain in bits 15–0 and a left shift in bits 20–16. The reset word is `0x000A0000`, giving zero gain. GPIO14 channel 2 remains ARM. GPIO16 channel 2 remains DONE.
- The old DMA5 transmitter is gone. Reference scheduling still uses DMA7. Never send an old DMA5 packet to this overlay.

## Review files

The local build archive under `pynq_overlays/20261215_photon_transport/` holds the matched pair, SHA-256 checksums, Vivado reports, simulation logs and a source diff against the pre-edit workspace. The raw diff separates hand-written changes from Vivado-generated block-design and IP data. The local Vivado project and generated top wrapper were updated as well. The repository ignores those generated files and dated archives.
