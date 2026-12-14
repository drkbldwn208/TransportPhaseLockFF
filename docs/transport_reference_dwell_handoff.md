# Replacing the Spectrum AWG as the transport PLL reference

The transport PLL can generate its reference phase internally. For each shot, the control code sets the idle reference frequency, uploads one sequence of frequency offsets and durations, then lets the existing **external rising-edge trigger** start playback. The FPGA integrates frequency into phase in hardware. BLACS can keep the Spectrum ramp parameters in physical units and compile them once per distinct waveform.

## Arming DMA7 on the PDH5 transport build

Use the transport notebook supplied alongside the PDH5 bit/HWH. Its setup cell accounts for the measured external I/Q rotation of −85 MHz. The signed center word is `0xF4EEAAAB`, and each ramp offset uses the same sign convention. For a static test, select internal reference with that center word. Static operation does not require DMA or arm. [PDH5 transport notebook](../pynq_overlays/20261211_transport_arm_pdh5/transport_reference_250ns_signed.ipynb)

| GPIO | Software operation |
|---|---|
| `axi_gpio_14` channel 2, offset `0x08`, bit 0 | Write ARM low while queuing one DMA7 packet. Write it high after the transfer is submitted and before the external trigger. The FPGA then accepts one debounced rising edge. |
| `axi_gpio_16` channel 2, offset `0x08`, bit 0 | Read DONE. It starts low at reset, goes high after the streamer's final dwell, and stays high until the next accepted arm. |

Run A or B once per shot. After the armed message, send the normal external trigger. Read `bool(ol.axi_gpio_16.read(0x08) & 1)` to check completion. DONE remains low both before trigger and during playback. The DMA can finish sending bytes before the last dwell ends. Let DONE go high before starting the next arm cycle. Writing ARM low before the trigger cancels the arm and leaves the packet queued; writing it low during playback lets the shot finish. Keep the line low for at least a few fabric clocks between successive arm commands. The notebook allows 10 µs for synchronization. [Trigger gate RTL](../TransportPhaseLockFF.srcs/sources_1/new/transport_streamer_arm.v)

## December 9 interface and packet encoding

The December 9 build accepts a trigger without a software arm. The worked compiler examples below use a positive phase convention. For the measured negative I/Q rotation use the signed notebook shipped with your particular overlay.

This handoff describes the [December 9 overlay](../pynq_overlays/20261209_1734/TransportPhaseLockFF.hwh). It replaces the reference **inside the PLL**. Any other instrument that needs a physical RF tone still needs a source. The internal path has no RF amplitude setting or connected DAC output.

## What frequency to request

The comparator forms `2 × selected_reference_phase − measured_transport_phase`. Request the same frequency that the old AWG generated. An 85 MHz reference sets a 170 MHz transport-beat target. Lowering the reference by 1 MHz lowers the target by 2 MHz. If your input is already a Spectrum `ramp_det`, use it directly. Divide by two only when starting from a desired **transport-beat** excursion. [Phase comparator](../TransportPhaseLockFF.srcs/sources_1/new/PhaseUnwrapper_8Lane.sv)

| PYNQ object | Operation |
|---|---|
| `ol.axi_gpio_16.write(0x00, center_word)` | Set the 32-bit idle reference frequency on channel 1. Set this before the shot and leave it steady during playback. |
| `ol.axi_gpio_7.write(0x08, 1)` | Select internal reference phase. Writing `0` at the same offset restores the external reference. GPIO7 offset `0x00` separately controls error unwrapping. |
| `ol.axi_dma_7.sendchannel` | Send one 64-bit AXI-stream packet per shot to `dwell_fcw_streamer_64_1`, which drives `PhaseAccumulator_Wra_1`. |

For a **static 85 MHz lock test**, select internal reference and set GPIO16 to `0xF4EEAAAB` for the measured negative I/Q rotation, or `0x0B115555` for a positive rotation. An idle streamer contributes zero offset. DMA5 and `PhaseAccumulator_Wra_0` belong to the actuator path. Leave that path and the existing PI settings alone when testing the reference substitution. The source select switches between two running phases, so make the initial switch during setup when a phase step is acceptable. [Reference mux](../TransportPhaseLockFF.srcs/sources_1/new/phase_mux.v) · [Accumulator wrapper](../TransportPhaseLockFF.srcs/sources_1/new/PhaseAccumulator_Wrapper.v)

## DMA7 packet format

There are **two different clocks in the calculation**. Each 245.76 MHz fabric tick produces eight consecutive phase samples. The frequency control word (FCW) therefore uses **1,966,080,000 samples/s**, while the dwell uses **245,760,000 ticks/s**. One FCW count is **0.457763671875 Hz**. One dwell tick is **4.0690104 ns**.

| Bits of a 64-bit word | Meaning |
|---|---|
| 63–32 | Signed two’s-complement frequency offset in FCW counts, relative to GPIO16. Each row independently sets the offset for its entire dwell. |
| 31–0 | Unsigned raw dwell field `D`. See the terminal-word rule below. |

```text
center_word = round(idle_reference_hz × 2^32 / 1,966,080,000)
delta_word  = round(offset_hz × 2^32 / 1,966,080,000)
word        = ((delta_word & 0xffffffff) << 32) | D
```

Use a contiguous, little-endian `uint64` array on PYNQ. If the host sends raw bytes, each word starts with the four dwell bytes, followed by the four signed-offset bytes, both little endian (`struct.pack("<Ii", D, delta_word)`). Send the whole array in one MM2S transfer. The DMA asserts AXI `TLAST` on its final word. There is no header, terminator value, repeat count, slope field, or software trigger in the packet. A staircase of held frequencies approximates a smooth ramp. The DMA's 23-bit **byte** length permits up to **1,048,575 complete words**, or 8,388,600 bytes, per transfer. [Overlay hardware handoff](../pynq_overlays/20261209_1734/TransportPhaseLockFF.hwh)

**Exact dwell convention in this build**, assuming the next word is available when needed:

| Position | Actual clocks at this offset | To request `K ≥ 1` clocks |
|---|---:|---:|
| Any word before `TLAST` | `D + 1` | Write `D = K − 1` |
| Final word, carrying `TLAST` | `max(1, D)` | Write `D = K` |

For example, to request **−1 MHz for 1 ms**, followed by **zero offset for 1 ms**, the two words are `0xFFDEAAAB0003BFFF` and `0x000000000003C000`. Each lasts exactly 245,760 ticks. Hardware simulation with raw dwells `[3, 0, 2]` and `TLAST` on the third word gave `[4, 1, 2]` ticks. Old notebook examples that write the requested clock count directly into every row add one tick per interior row. [64-bit streamer state machine](../hls_sources/dwell_fcw_streamer/dwell_streamer_64_bit/dwell_fcw_streamer_64.cpp)

## What the Spectrum card actually played

The existing Spectrum code defines a quintic smoothstep `S(x) = 10x³ − 15x⁴ + 6x⁵`. Let `f0 = hold_freq`, `d = ramp_det × det_fudge_factor`, `R = tramp`, and `T = transport_duration`. All times are in seconds and all frequencies are in Hz. **`T` includes both ramps**. The separately named `hold_time` is the tail at the original frequency. [Spectrum implementation](/home/levlabcukomen/Desktop/DyControl/labscript_devices/SpectrumAWG/spectrum_logic.py:273)

| Time after ramp start | Reference frequency |
|---|---|
| Before the shot | `f0` |
| `0 ≤ t < R` | `f0 − d × S(t/R)` |
| `R ≤ t < T−R` | `f0 − d` |
| `T−R ≤ t < T` | `f0 − d × [1 − S((t−T+R)/R)]` |
| `T ≤ t < T + hold_time` | `f0` in the triggered segment |
| Afterward | `f0` in idle |

**A real shot:** the November 24 record specifies 85 MHz idle, `d = 1,819,281.69 Hz`, `R = 19 ms`, `T = 190 ms`, and `hold_time = 330 ms`. The reference ramps down to **83.18071831 MHz**, stays there from **19 to 171 ms**, returns to 85 MHz at **190 ms**, and completes the shot waveform at **520 ms**. The corresponding bottom transport-beat target is **166.36143662 MHz**. [Archived shot, HDF5 group /devices/Spectrum_AWG](/home/levlabcukomen/Downloads/Nov25Shots/0249/2026-11-24_0249_experiment_0.h5)

**Current daemon settings, December 10.** The supplied JSON gives `ramp_det = 1_819_281.69`, `det_fudge_factor = 1.001`, and `hold_time = 0.530`. The [three-cell A/B notebook](../python_scripts/transport_reference_ab.ipynb) uses these values. The effective excursion is **1,821,100.97169 Hz**, the plateau reference is **83,178,899.02831 Hz**, and the plateau transport-beat target is **166,357,798.05662 Hz**. Allow **720 ms** from trigger to the next shot. The Spectrum code rounds its nominal 900 million samples down to 899,999,968 samples in this configuration, ending the dark segment 25.6 ns early. DMA7 uses the nominal tail and then retains its accumulated phase. The worked cells below remain a reproduction of the November 24 archive. [Supplied Spectrum driver and JSON](/home/levlabcukomen/Downloads/SpectrumAWG.zip)

The supplied BLACS worker can also scan the depth multiplier. When its runmanager sync is enabled, it reads `transport_detuning_fudge_factor` from the shot's `/globals` attributes, if present. Otherwise the current daemon value applies. Use the multiplier once, before converting the ramp to frequency words. The JSON’s `output_amplitude_percent = 100` applies to the AWG analog output only.

Both notebook packets were decoded and compared with the supplied generator’s analytic phase, aligned at the start of the ramp and using the nominal sample clocks. At **190 ms**, the calculated doubled-beat phase error is **−20.87428°** for the original-center mode and **−0.00013°** for the averaged-center mode. These are command-level differences; the comparison does not measure the closed-loop tracking error or physical trigger latency. [Frequency and phase comparison](transport_reference_spectrum_comparison.png)

## Jupyter cell 1 · Compile the shot without touching hardware

The example uses 2 µs frequency intervals during transport and a single word for the tail. It rounds absolute interval boundaries to fabric ticks to preserve total timing. It averages the analytic frequency over each interval to preserve the phase integral, and carries fractional FCW rounding error forward. This last step matters on the 152 ms plateau: rounding the entire plateau to a single FCW would accumulate about **12°** of relative phase error in the example. Adjacent FCWs differ by less than half a hertz.

```python
import numpy as np

FABRIC_HZ = 245_760_000
FCW_HZ = 8 * FABRIC_HZ / 2**32
MAX_WORDS = (2**23 - 1) // 8

def pack_dwells(delta_word, ticks):
    delta_word = np.asarray(delta_word, dtype=np.int64)
    ticks = np.asarray(ticks, dtype=np.int64)
    if ticks.ndim != 1 or delta_word.shape != ticks.shape or not 1 <= len(ticks) <= MAX_WORDS:
        raise ValueError("Supply one offset per dwell, within the DMA7 packet length.")
    if np.any((delta_word < -(2**31)) | (delta_word >= 2**31)) or np.any(ticks < 1):
        raise ValueError("Check signed FCW offsets and positive dwell lengths.")
    dwell = ticks - 1
    dwell[-1] = ticks[-1]                     # TLAST has a different timing rule
    if np.any(dwell > 0xffffffff):
        raise ValueError("Split this long dwell across multiple words.")
    high = (delta_word & 0xffffffff).astype(np.uint64) << np.uint64(32)
    return (high | dwell.astype(np.uint64)).astype("<u8")

def spectrum_packet(params, step_s=2e-6):
    f0_hz = params["hold_freq"]
    depth_hz = params["ramp_det"] * params["det_fudge_factor"]
    R, T, tail_s = params["tramp"], params["transport_duration"], params["hold_time"]
    if not (0 < R <= T/2 and tail_s >= 0 and step_s > 0):
        raise ValueError("Check ramp, transport, tail and sampling times in seconds.")
    if not all(0 < f < 4*FABRIC_HZ for f in (f0_hz, f0_hz - depth_hz)):
        raise ValueError("Reference must stay inside the positive first Nyquist zone.")
    center_word = round(f0_hz / FCW_HZ)

    # Keep both ramp endpoints exactly on the schedule; round absolute clock times.
    boundaries_s = [0.0, R, T-R, T]
    edge_parts = [np.array([0.0])]
    for left, right in zip(boundaries_s, boundaries_s[1:]):
        if right > left:
            n = max(1, int(np.ceil((right - left) / step_s)))
            if n > MAX_WORDS:
                raise ValueError("Increase step_s to fit a DMA packet.")
            edge_parts.append(np.linspace(left, right, n + 1)[1:])
    edges = np.rint(np.concatenate(edge_parts) * FABRIC_HZ).astype(np.int64)
    ticks = np.diff(edges)
    if np.any(ticks < 1) or len(ticks) + int(tail_s > 0) > MAX_WORDS:
        raise ValueError("Increase step_s to fit the clock grid and DMA packet.")

    # Area under the unit-depth down/flat/up profile, in seconds.
    # A is the integral of the Spectrum smoothstep from 0 to x.
    def A(x):
        return x**4 * (2.5 - 3*x + x*x)
    t = edges / FABRIC_HZ
    x_down = np.clip(t / R, 0, 1)
    x_up = np.clip((t - (T-R)) / R, 0, 1)
    area_s = R*A(x_down) + np.clip(t-R, 0, T-2*R) + R*(x_up - A(x_up))
    desired_turns = -depth_hz * np.diff(area_s)

    # Set the nearest integral phase at the end of each dwell, relative to idle.
    delta_word = np.empty(len(ticks), dtype=np.int64)
    residual_turns = 0.0
    for i, (n_ticks, turns) in enumerate(zip(ticks, desired_turns)):
        turns_per_code = n_ticks * FCW_HZ / FABRIC_HZ
        delta_word[i] = round((turns + residual_turns) / turns_per_code)
        residual_turns += turns - delta_word[i] * turns_per_code

    tail_ticks = round((T + tail_s)*FABRIC_HZ) - int(edges[-1])
    if tail_ticks:
        ticks = np.append(ticks, tail_ticks)
        delta_word = np.append(delta_word, 0)
    return center_word, pack_dwells(delta_word, ticks)

params = dict(hold_freq=85e6, ramp_det=1_819_281.69, det_fudge_factor=1.0,
              tramp=0.019, transport_duration=0.190, hold_time=0.330)
center_word, words = spectrum_packet(params)

# Decode the packet as the hardware does. These also check sign and TLAST timing.
dw = (words >> np.uint64(32)).astype(np.uint32).view(np.int32)
ticks = (words & np.uint64(0xffffffff)).astype(np.int64) + 1
ticks[-1] = max(1, int(words[-1]) & 0xffffffff)
total_s = ticks.sum() / FABRIC_HZ
turns = np.dot(dw.astype(float), ticks) * FCW_HZ / FABRIC_HZ
expected_turns = -params["ramp_det"] * params["det_fudge_factor"] * (
    params["transport_duration"] - params["tramp"])
assert ticks.sum() == round((params["transport_duration"] + params["hold_time"])*FABRIC_HZ)
print(f"{len(words):,} words, {words.nbytes:,} bytes, duration {total_s:.9f} s")
print(f"Center 0x{center_word:08X}, actual idle {center_word*FCW_HZ:.6f} Hz")
print(f"Integrated offset {turns:.6f} turns, error {turns-expected_turns:+.3g} turns")
```

For the archived settings, this cell produces **95,002 words (760,016 bytes)** covering exactly **520 ms**. Decoding the packet gives **−311,097.168990 turns** relative to the programmed idle frequency. The final phase-integral error from the dwell approximation and FCW encoding is below one millionth of a turn in this example.

## Jupyter cell 2 · Select the reference and queue one shot

Use the existing `ol` for the matching, loaded overlay. For initial setup, keep the experimental trigger idle and allow for a phase step when switching sources. Once the internal reference is selected, leave it selected across shots. Treat the notebook and the BLACS worker as alternative owners of DMA7.

```python
from pynq import allocate

assert ol.is_loaded()
if globals().get("reference_buffer") is not None:
    raise RuntimeError("Finish the previously queued shot before queueing another.")
dma7 = ol.axi_dma_7.sendchannel
ol.axi_gpio_16.write(0x00, int(center_word))
ol.axi_gpio_7.write(0x08, 1)
reference_buffer = allocate(shape=words.shape, dtype=np.uint64)
reference_buffer[:] = words
dma7.transfer(reference_buffer)
print("Reference schedule queued. The next external rising edge starts playback.")
```

The timing system can now run the shot. Queue a fresh packet before **each** shot, even if BLACS caches and reuses the compiled array. The Spectrum card could replay its resident waveform on subsequent triggers. DMA7 consumes its packet once.

## Jupyter cell 3 · Finish after the shot

Run this after the timing system reports the shot has passed the end of the reference schedule.

```python
dma7.wait()
reference_buffer.freebuffer()
reference_buffer = None
```

DMA completion means that the stream accepted the bytes. The last dwell can still be playing. Conversely, calling `wait()` before allowing the trigger can block the notebook because the streamer buffers only a few words before playback. Keep the PYNQ buffer alive until the transfer finishes. A trigger during playback is ignored. An idle streamer triggered **without a packet** can wait for data, then play the next upload immediately. Prevent unpaired triggers in shot preparation and abort/retry handling. An input underrun during a packet extends the previous frequency until data arrives. [Streamer state machine](../hls_sources/dwell_fcw_streamer/dwell_streamer_64_bit/dwell_fcw_streamer_64.cpp)

## What to compare on the bench

1. **Idle and ramp sign.** Verify 170 MHz at rest and about 166.36144 MHz on the plateau for the archived shot. DMA0 observes measured transport phase. DMA2 observes error against the selected reference. DMA1 taps the **external** reference upstream of the mux, so it still shows the old source if connected. [Block design](../TransportPhaseLockFF.srcs/sources_1/bd/design_1/design_1.bd)
2. **Time origin.** Compare the first ramp against the same experimental edge used with the Spectrum. The Spectrum idle segment repeats 4,000 samples at 1.25 GS/s (3.2 µs per segment), with an end-loop-on-trigger sequence. The RFSoC has a synchronized start and a fixed pipeline. In RTL simulation with the packet ready and a nonzero step in its first word, the reference phase slope first changed seven fabric clocks (28.5 ns) after the streamer sampled its internal start event. Physical edge-to-response alignment includes input synchronization and the downstream loop. Measure that offset once if timing relative to another device matters.
3. **Accumulated phase.** For this profile the ideal excursion relative to uninterrupted idle is `−d × (T−R)` turns, or **−311,097.16899 turns** in the archived example. This leaves **−60.84°** modulo a turn at the reference. DMA7 returns to center frequency and retains that relative phase. The Spectrum builds the ramp as a separate sine segment and later returns to a precomputed idle segment. The RFSoC trigger has no phase-reset or preload, so frequency and dwell matching alone cannot guarantee the same absolute RF phase at shot boundaries. Also, 85 MHz rounds to **84,999,999.847412 Hz** on the RFSoC. Compare to the programmed RFSoC idle when testing the relative integral, and check the two instruments’ timebases when comparing their absolute phases.

The timing rules above were checked against the exported streamer RTL in Vivado simulation. The reference profile and cell arithmetic were checked against the archived shot. A side-by-side bench acquisition is still needed to establish the physical phase and trigger offset of the particular Spectrum card being replaced.
