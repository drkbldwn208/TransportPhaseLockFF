# TransportPhaseLockFF verification • 15 December 2026

Read this with the [change report](pump_transport_diff.md) and [control handoff](pump_transport_controls.md). The bench comparison still to make is a normal DMA6 reference shot followed by a zero-cap assisted shot. No RFSoC was programmed for this verification.

## Equivalence at the morning settings

The original PD HLS is still the only photodiode controller. Its four generated HDL files in this build match the test inputs by SHA-256. The reference in the A/B test used the actual pre-edit mux, linearizer and diagnostic probe. The candidate used the new mux. Both paths used the same input filter, PD HLS, DMA6 requests, ADC samples and RFDC output formatting.

| Readback | Condition in the A/B test |
|---|---|
| PD enabled, ADC bias −4, DAC bias 0 | Written via the HLS AXI-Lite interface, then checked in RTL |
| Kp −0.25, Ki −0.020000457763671875 | Signed register words −65536 and −5243 at 18 fractional bits |
| GPIO17 = 0, duration = 4,915,200 ticks | Normal PD mode, unaffected by the 20 ms timer |
| GPIO9 and GPIO11 both zero | DMA6 setpoint, manual override released |
| Diagnostic selects zero, limits 0…32767 | Disabled diagnostic paths with the old output register |
| Photon feedback off | New mux additionally challenged with arbitrary photon words and independent trigger pulses |

**Result** — The two PD paths produced identical RFDC command words and validity on all 15,484 compared clocks, including 10,364 DAC changes, 1,376 upper-rail clocks and eight shutdowns. Manual override zero, code 1234 and release matched after synchronization. This comparison covers the normal mode with the supplied settings and synthetic inputs. Manual transitions now cross a synchronizer and have a different latency. GPIO10 and GPIO12 remain outside the tested command path. Gain and bias values are runtime settings that must be restored after a download.

## Photon control tests

| Test | Result |
|---|---|
| HLS algorithm | 131,072 randomized C++ steps agree with an independent implementation in modes 1–3. The packaged IP was rebuilt and its generated HDL matched. |
| Generated photon stream | All 309 bins accepted with nine clocks from handshake to handshake, including 256 back-to-back bins. The mux keeps ready high. The HLS schedule accepts one bin per clock. |
| Standalone photon mode | Old and new photon cores matched cycle by cycle over 107,670 clocks, 81,936 accepted bins, 50 parameter combinations. This compares the controller output. Mode 1 now keeps DMA6 idle. |
| New shot logic | Actual DMA6 HLS plus photon HLS. Tested external and threshold modes, 16-bin qualification, threshold equality, trigger glitches, extra L17, early G13, configuration freeze, disabled correction, zero request and timeout. |
| Physical pulse timing in simulation | Asynchronous 9 ns pulses into the existing synchronizer and 1,230-clock servo counter produced the expected counts. With nominal 2,000, threshold 3 and target 2, the requested codes after counts 6, 3, 0, 4, 2, 0, 3 were 2,000, 2,000, 2,000, 2,000, 2,000, 2,020 and 1,994. The first bin straddled start. |
| Both HLS controllers together | With the user's morning settings and photon PI enabled for the test, a synthetic positive detector response followed the moving baseline. A +12 trim persisted through 1,800 → 2,000 and reversed to −12 after excess counts. Six dark bins at the upper PD DAC rail did not increase the trim. Both timeout and DMA end produced a zero DAC command ten clocks later, about 41 ns in this test. |

The synthetic detector used approximately one PD count per four DAC codes plus the ADC bias correction. It tests direction, limiting, and digital settling. It cannot predict atom dynamics, optical calibration, the 1–3 kHz mode damping, or a stable gain setting. The nested slew limit applies to trim in PD request units. A large programmed step can still move the pump rapidly.

## Transport tests

| Test | Result |
|---|---|
| Register and trigger integration | Four scaled shots with actual debounce, arm logic, DMA7 HLS, NCO, mux, phase comparator and recorder. All 384 words matched a direct convolution, including first and last, positive and negative phase wraps, static and ramped cases. Disabled capture produced no data. Early, held, falling, short and repeated triggers produced no unintended capture. |
| Filter and stream | Compared signed extremes, modular CIC wrap, output stalls and TLAST against a direct FIR. Exercised disarm, rearm, bad length, overflow and packet completion. The first output is valid 104 fabric clocks after accepted start. Consecutive outputs are 32 clocks apart. |
| Long packet | 190 ms at 7.68 MS/s with simulated stalls, 1,459,200 signed words, 5,836,800 bytes, final status 0x16440004. This checks the recorder interface, not the physical DDR service rate. |
| Phase calibration and PSD | 2 kHz and 300 kHz synthetic phase tones. Integrated RMS 0.151504 rad against 0.151494 rad from the known tone amplitudes and CIC response. The short tone test used 2 kHz bin spacing. A 190 ms shot gives 5.263 Hz spacing. |
| Previous transport edits in this overlay | 1,536 scaled shots across phase gains, shifts, mode bits and both reference selections. All eight lanes checked over 277,264 clocks. A separate 256 live gain and shift retune test passed over 16,640 clocks. |
| Python | Eight phase-recording tests, three calibration tests and six DMA6 upload tests passed. Cases include odd/even PSD scaling, timeout, cancellation, allocation failure, byte mismatch, DMA faults, buffer release and rejection of retired power units. |

The trigger simulation supplies phase at the detector input. It excludes the physical beat, ADC and CORDIC. XSim needed a name on the existing anonymous phase-unwrapper instance. The runner adds it in a temporary copy only. The measured residual includes any FPGA error injection and detector noise. The recorder cannot undo a discontinuity within its averaging window.

## Independent histogram regression

The separate DMA3 histogram test in `tests/test_pdh_direct_photon.py` fails on **both** the pre-edit and final RTL. The old fixture leaves the histogram's ARM input unconnected and times out at 2 ms. Providing ARM in a temporary fixture exposes a second issue at 2.138785 µs on both versions. The existing histogram changes its AXI stream output during a simulated stall. With ARM asserted and ready continuously high, nine trials each counted all 1,000 asynchronous pulses in the expected 128 bins. An empty capture and the 2,367-word, 28-lane PDH comparison passed in that run.

This is a pre-existing limitation of the histogram source. A stall at that source can lose bin data. The new servo takes its counts directly from the separate free-running counter. The transport recorder has its own FIFO, stall handling and loss flag. No histogram or PDH RTL was changed. There was no physical simultaneous-DMA stress test.

## Implementation and timing

Vivado 2024.1 built the XCZU49DR-2 design from an isolated copy. The workspace block design and all 186 referenced IP configuration files matched the build copy at the time of review. The RF data converter settings in the generated HWH match the previous overlay. All 65 pre-edit CPU windows retained in this project kept their addresses. The PYNQ metadata 0.1.5 parser loaded 155 top-level blocks. The handoff test traced both triggers, the PD request and DAC signals, the AXI stream links, the recorder clocks and the phase tap. The I/O report places the engagement signal at G13, bank 88, LVCMOS18 on the FPGA side.

| Routed constraint | 14 December | This build |
|---|---:|---:|
| Worst setup slack | +0.095 ns | +0.157 ns |
| Worst hold slack | +0.001 ns | +0.010 ns |
| Worst pulse-width slack | +0.534 ns | +0.534 ns |
| Failing setup, hold or pulse-width endpoints | 0 | 0 |
| Routing errors | 0 | 0 |

Vivado routed all 161,019 routable nets. The 117 reported bus-skew checks passed. The tightest setup path runs from PLL2 acquisition GPIO to the second laser handoff. The tightest hold path is internal to the second laser's IIR pole GPIO. Hold margin is still small. This result applies to this route and its constraints. Recheck it after any new build.

| Block | Worst setup ending inside | Worst setup starting inside | Worst hold across either set |
|---|---:|---:|---:|
| Phase recorder | +1.336 ns | +1.336 ns | +0.023 ns |
| Pump mux | +1.019 ns | +0.950 ns | +0.021 ns |
| Photon HLS | +0.560 ns | +0.560 ns | +0.016 ns |
| Transport PI | +0.201 ns | +0.815 ns | +0.019 ns |

### Warnings and scope of signoff

- The ordinary routed design rule check found 363 warnings and 38 advisories, for 401 total findings versus 423 previously. There were no errors or critical DRC warnings. Three of the warnings recommend internal multiplier registers in the photon HLS. These paths meet the fabric period.
- The separate methodology report retains the previous TIMING-3 critical warning about the primary clock defined at `clk_wiz_0/inst/clk_in1`. It also retains an unknown clock-domain crossing warning. No clock definitions or path exceptions were relaxed for this release.
- The existing asynchronous grouping of `clk_pl_0` and `RFADC1_CLK` overrides some maximum-delay constraints. Vivado reported 119 TIMING-24 notices versus 115 previously. Both directions appear as asynchronous in the final clock-interaction report. The clocks are unavailable to the initial top-level synthesis pass while IP is black-boxed. The complete implementation resolves them. The new recorder, its control GPIO, FIFO and receive DMA use the same RF clock.
- The additional TIMING-18 input-delay warning is the new G13 input. The edge arrives asynchronously. Its first destination is the first stage of the two-register synchronizer. No source-synchronous input timing was assumed. Use a defined idle level and pulses well over five clock periods.
- The existing laser I/Q FIFO reset, unused inputs and zero tie-off width in the reference phase accumulator drew BD warnings. The generated phase capture uses the fabric reset. No new pump or phase inputs were left unconnected.

## Hardware cost

These are the two complete **placed** designs, measured at the same implementation step. The difference includes prior edits to transport actuation and removal of the old transmit DMA5 as well as the pump and recorder work. These totals also match the final routed utilization.

| Resource | 14 December | This build | Change | New device use |
|---|---:|---:|---:|---:|
| CLB LUTs | 83,147 | 78,120 | −5,027 | 18.37% |
| CLB registers | 106,133 | 97,020 | −9,113 | 11.41% |
| Block RAM tiles | 336.5 | 276 | −60.5 | 25.56% |
| UltraRAMs | 3 | 3 | 0 | 3.75% |
| DSPs | 419 | 416 | −3 | 9.74% |

The routed hierarchy gives the following sizes. The recorder, its GPIO, its FIFO and DMA5 together use 1,910 LUTs, 3,327 registers and 3.5 RAM tiles, excluding shared interconnect. The phase filter alone synthesized to 443 LUTs and fell to 439 after optimization.

| Block | LUTs | Registers | Block RAM tiles | DSPs |
|---|---:|---:|---:|---:|
| Phase tap, CIC and packetizer | 439 | 752 | 0 | 0 |
| Recorder control GPIO | 92 | 382 | 0 | 0 |
| 512-word phase FIFO | 57 | 53 | 1 | 0 |
| DMA5 receive engine | 1,322 | 2,140 | 2.5 | 0 |
| Pump mux | 222 | 464 | 0 | 0 |
| G13 synchronizer and debounce | 5 | 7 | 0 | 0 |
| Photon HLS v2 | 1,294 | 1,196 | 0 | 3 |

The recorder runs entirely on the 245.76 MHz clock. Registering the eight lanes before the addition tree limits the extra work on the live PI input wires. Each arithmetic stage has its own register. DMA traffic at 7.68 MS/s is 30.72 MB/s. Hardware PSD processing is unnecessary for these record lengths.

## Repeating the checks

Run these in the project root using Vivado 2024.1 and the original Vitis PD IP on this workstation. The HWH check reads the staged overlay. No command in this list programs a board.

```bash
bash tests/run_intensity_mode0.sh
bash tests/run_photon_shot.sh
(cd hls_sources/photon_counter_nested && bash run_stream.sh)
bash tests/run_transport_trigger_capture.sh
python3 tests/test_transport_phase_capture.py --full-shot
python3 tests/test_transport_phase_capture_python.py
python3 tests/test_intensity_phase_calibration.py
python3 tests/test_intensity_power_upload.py
python3 tests/check_pump_transport_hwh.py
```

The [HLS README](../hls_sources/photon_counter_nested/README.md) explains how to repeat C simulation and regenerate the packaged core. The dated archive includes the nested detector fixture and logs from the additional side-by-side simulations. The release manifest in `pynq_overlays/latest` identifies the two deployed files by hash.

## First hardware checks

1. With a defined zero hold, restore the morning PD gains and biases. Run a mode 0 ramp with the usual ADC-count packet and compare the monitor against a known shot.
2. Select mode 2 with zero trim cap. Set a window that covers the ramp. Check that L17 starts the same ramp. Then use a small allowed cap and a separate G13 pulse well inside the positive ramp. Check correction direction and that the output shuts off.
3. For mode 3, compare the engagement time against independently measured counts. The qualifying group is omitted and there is one additional seed bin. A group and the servo target have different units if grouping is on.
4. For the transport record, arm DMA5 before arming DMA7. Start with injection off. Verify 1,459,200 samples and status 0x16440004 for 190 ms. Compare ramp and no-ramp records at matched power. A first known error tone is a useful independent scale check.
