# Transport reference control on PDH5

For the experiment control maintainer · RFSoC build of 11 December 2026

The FPGA can replace the Spectrum card as the **phase reference inside the transport PLL**. The lock compares twice the selected reference phase with the measured optical beat phase. An 85 MHz reference requests a 170 MHz beat. The internal phase accumulator has no RF output for other equipment.

The shot interface consists of three GPIO channels written by software, one completion bit read by software, and one DMA transmit channel. **Queue one packet, arm it, send one external rising edge, then require playback DONE and DMA idle before reusing the packet.** A shot includes the programmed tail.

## Identify the build

Use the matching `TransportPhaseLockFF.bit` and `.hwh` from `pynq_overlays/latest` with the PDH5 manifest, or the frozen `20261211_transport_arm_pdh5` release. Use the signed `transport_reference_250ns_signed.ipynb` from that release. Its queue function writes ARM. Older cells that only call `transfer()` leave this build waiting.

Run these checks once on the existing overlay. The version check reads the FPGA. The GPIO checks inspect the HWH loaded by PYNQ.

```python
assert ol.is_loaded()
assert ol.pdh_version.read(0) == 0x50444805
for gpio in ("axi_gpio_7", "axi_gpio_14", "axi_gpio_16"):
    params = ol.ip_dict[gpio]["parameters"]
    assert int(str(params["C_IS_DUAL"]), 0) == 1, gpio
assert "axi_dma_7" in ol.ip_dict
```

The version is a PDH build marker. Use the manifest hashes for exact file identity. Replacing files under an existing path does not reprogram the device.

## Reference and shot interface

Offsets are byte offsets within each PYNQ peripheral. Channel 1 data is `0x00` and channel 2 data is `0x08`. Keep GPIO directions as configured by the bitstream.

| PYNQ object | Offset | Access | Role |
|---|---|---|---|
| `ol.axi_gpio_16` | `0x00` | Write 32 bits | Signed idle reference frequency word. This is live throughout the shot. |
| `ol.axi_gpio_7` | `0x08` | Write bit 0 | Phase source. 0 selects external 85 MHz I/Q, 1 selects internal phase. The mux does not gate the streamer. |
| `ol.axi_dma_7.sendchannel` | — | Transmit | One little-endian `uint64` packet of reference offsets and durations. The last word carries AXI TLAST. |
| `ol.axi_gpio_14` | `0x08` | Write bit 0 | ARM. Write 0, queue the packet, then write 1 and leave it high. A synchronized 0 → 1 while idle permits one future trigger. |
| `ol.axi_gpio_16` | `0x08` | Read bit 0 | DONE. Low at reset and after a new accepted arm. High after playback exits the final dwell. Remains high until the next accepted arm or reset. |

**ARM is permission for a trigger.** Writing 1 does not launch playback. The output GPIO can remain high after the hardware has consumed the permission. Its readback cannot tell whether a shot started. Writing 1 again without a low interval cannot rearm it. ARM low cancels a pending permission and leaves the DMA packet in place. It cannot abort a running shot. An arm edge during playback is ignored.

**The external trigger is rising-edge sensitive.** Hold the line low through setup. The input synchronizer and debounce logic require five consecutive samples at the new level, about 20 ns at 245.76 MHz plus synchronization and sampling uncertainty. Allow ample high and low time, for example 1 µs each. A falling edge returns the input to the ready level. A previously accepted high level will not launch a shot when ARM rises. Edges before arming or while busy are not saved.

**DONE is a completion latch.** Zero alone is ambiguous among reset, waiting, playing and stalled. There is no independent armed, trigger-seen, progress or underrun register. A one after the checked arm cycle confirms the streamer finished, without certifying optical lock or precise timing. The phase accumulator runs continuously and returns to its idle frequency after the last word. It does not return to a specified absolute phase.

## Control sequence

1. Give one process exclusive ownership of DMA7. Compile the schedule when its parameters change. Keep the prepared words in memory. Select the internal reference during initial setup using the normal procedure for reacquiring the transport PI. Changing source can step phase.
2. Before a subsequent shot, require the previous DONE and DMA idle with no hardware error. After completion call `sendchannel.wait()` and release or reuse the PYNQ buffer. Waiting immediately after queuing can block until the physical trigger.
3. Hold the trigger low. Set ARM low and allow it to synchronize. Set the idle word and select internal. Fill an aligned `pynq.allocate` buffer, submit exactly one transfer, and keep the buffer alive and unchanged. Then raise ARM, allow synchronization, and check DONE is low. The release helper uses 10 µs waits for both GPIO transitions. The waits happen before the trigger.
4. Only now report ready to the sequencer. Send the external edge. No Python call is required at that edge. The FPGA starts consuming the schedule once triggered and data are available. The printed queue message confirms submission and the ARM write. It is not a trigger timestamp.
5. Check completion with a deadline relative to the expected trigger, including the **entire** packet duration. Log the status on timeout. Only queue the next packet once the previous shot is complete.

The release notebook's setup cell defines `prepare_transport_reference` and `queue_transport_reference` and prepares the A and B alternatives. Keep its queue helper and buffer in the same long-lived process. The following example uses B.

```python
# Before the shot, after the previous shot has completed
queue_transport_reference(ol, *transport_reference_B)
# Return control to the external sequencer here.
```

```python
# Run this check after the sequencer has issued the trigger.
import time

def wait_transport_done(ol, timeout_s):
    dma = ol.axi_dma_7
    deadline = time.monotonic() + timeout_s
    while True:
        status = int(dma.mmio.read(0x04))
        done = bool(ol.axi_gpio_16.read(0x08) & 1)
        if status & 0x71:
            raise RuntimeError(f"DMA7 halted or faulted, MM2S status 0x{status:08x}")
        if done and (status & 2):
            return
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Transport DONE={done}, MM2S status 0x{status:08x}")
        time.sleep(0.002)

wait_transport_done(ol, timeout_s=1.0)  # Example for the 720 ms packet after trigger
# The release queue helper waits and frees the previous buffer on the next call.
```

DMA7 MM2S status at `0x04` has halted at bit 0, idle at bit 1 and errors at bits 4–6. Length at `0x28` is in bytes. At fresh reset LENGTH is zero and IDLE may be zero before the first transfer. LENGTH is not a progress counter. Use the first-transfer exception only at known initialization. A process restart does not empty hardware.

| Observation | Interpretation and action |
|---|---|
| DONE 0, idle 0 | May be waiting for the edge, transmitting, or stalled. Do not reuse memory. |
| DONE 0, idle 1 | DMA may have handed off all words early, including a long final dwell. Short packets can even prefetch before the trigger. Wait for DONE. |
| DONE 1, idle 0 | Wait for both. Check status and owner if this persists. |
| DONE 1, idle 1, healthy | Previous armed shot complete. Reuse is allowed. |
| Known cancellation before any edge | Keep the same packet and buffer. After ARM has been low long enough, raise it to arm that packet again. Skip the second DMA submission. |
| Ambiguous abort, timeout or error | Inhibit external triggers, lower ARM, keep the buffer, and inspect DONE and DMA status. Do not blindly requeue, free memory, or reset a live lock. |

## Packet format and Spectrum compatibility

The fabric runs at 245,760,000 ticks/s. The phase accumulator produces eight samples per tick, so its frequency word uses 1,966,080,000 samples/s. One FCW count is 0.457763671875 Hz and one dwell tick is 4.0690104 ns.

| Bits | Meaning |
|---|---|
| 63–32 | Signed two's-complement FCW offset relative to GPIO16 channel 1. Each word replaces the previous offset. |
| 31–0 | Unsigned raw dwell D. For K ≥ 1 ticks, encode K − 1 on every nonfinal word and K on the final word. Hardware plays D + 1 ticks before TLAST and max(1, D) on TLAST. |

```python
# Pack one word from a signed offset and its requested duration.
def dwell_word(offset_fcw, ticks, final):
    raw = int(ticks) if final else int(ticks) - 1
    assert 1 <= ticks and 0 <= raw <= 0xffffffff
    assert -(1 << 31) <= offset_fcw < (1 << 31)
    return ((int(offset_fcw) & 0xffffffff) << 32) | raw
```

One transfer has no header or terminator. DMA7 is simple MM2S without scatter-gather or a data realignment engine. Use an entire aligned allocation rather than an offset slice. The 23-bit byte length allows **1,048,575 complete words**. The DMA reads from PS memory while the shot runs. If the next word arrives late the old offset persists and timing stretches. The one-tick encoding limit does not guarantee sustained one-word-per-tick throughput.

For this cabling the external phase rotates backwards. Apply `sign = −1` to the **entire** physical reference trajectory. With `q = 0.457763671875 Hz` write `(−round(85e6/q)) & 0xffffffff = 0xF4EEAAAB` to GPIO16. A downward physical ramp requires **positive** signed offsets. The measured sign can be checked from the unwrapped external DMA1 phase. Use a positive sign only for a verified opposite rotation.

The signed compiler integrates the quintic Spectrum frequency profile over each dwell, rounds dwell boundaries to ticks, and carries the residual integrated phase error into the next offset. It samples moving sections about every 250 ns and flats every 2 µs by default. Apply the shot's `transport_detuning_fudge_factor` once if it overrides the daemon value. A reference depth of 1,819,281.69 Hz × 1.001 gives approximately 83.178899 MHz at the bottom and 166.357798 MHz on the beat. This depth is already in reference Hz.

| Time after trigger | Reference target with the supplied defaults |
|---|---|
| 0–19 ms | Quintic ramp down from 85 MHz |
| 19–171 ms | Hold at the bottom |
| 171–190 ms | Quintic ramp up to 85 MHz |
| 190–720 ms | 530 ms at center, still part of playback |
| After DONE | Idle center with zero offset until the next playback |

The compiler adds no pre-transport delay. Account for any experimental lead-in in trigger timing or in an explicit initial dwell. A static test needs only the signed center and mux set to internal while idle, with ARM low. To restore external operation, complete the shot, disarm and write `ol.axi_gpio_7.write(0x08, 0)` during reacquisition. Switching the mux alone does not cancel a packet.

| Release example | Words | Idle and tail behavior |
|---|---:|---|
| A | 228,002 | Center is 84,999,999.847412 Hz. One zero-offset terminal dwell covers the 530 ms tail. Predicted beat phase error at 190 ms is −20.874°. |
| B | 493,001 | Alternates adjacent FCWs as needed to average the center to 85 MHz through the shot and tail. Predicted beat phase error at 190 ms is below 0.001° in magnitude. After DONE the rounded idle word applies again. |

These are compiler checks relative to an ideal trajectory with the same starting phase. They exclude analog tracking error and trigger jitter. Both schedules total 176,947,200 fabric clocks. Neither resets phase on a trigger.

## Other transport controls to preserve

The reference scheduler should leave these settings under their existing owners.

| Object | Channel 1, `0x00` | Channel 2, `0x08` |
|---|---|---|
| `axi_gpio_0` | Actuator NCO base FCW, 32 bits, feeding DAC228/0 | — |
| `axi_gpio_1` | Signed 16-bit Kp | Signed 16-bit Ki |
| `axi_gpio_2` | Proportional right shift, 0–31 | Integral right shift, 0–31 |
| `axi_gpio_4` | PI enable. Low gates new input error to zero. Existing integral correction can remain. | Active-high integral accumulator reset. Other pipeline registers hold during reset. Release low to operate. |
| `axi_gpio_7` | Error unwrap enable | Reference select, as above |
| `axi_gpio_14` | Legacy DMA5 streamer start | DMA7 ARM |
| `axi_gpio_16` | Reference center FCW | DMA7 DONE, read-only |

`axi_dma_5.sendchannel` feeds the other dwell streamer. The actuator wrapper's `active_in` is tied to zero in PDH5, so its scheduled offset is gated out. The PI still corrects the actuator. Do not mirror the reference packet to DMA5 expecting feedforward. The separate `perturbation_gen_0` is for transfer-function measurements. Keep test injections off during normal shots.

| Debug receiver | Packet length register | Data |
|---|---|---|
| `axi_dma_0.recvchannel` | `axi_gpio_3` channel 1 | Measured transport beat phase, ADC225/0 and /2 |
| `axi_dma_1.recvchannel` | `axi_gpio_3` channel 2 | External reference phase from ADC224/0 and /2, tapped before the mux even when internal is selected |
| `axi_dma_2.recvchannel` | `axi_gpio_5` channel 1 | Summed phase error after optional injection, narrowed to sign and low 15 bits. Large errors can be ambiguous. |

Each accepted debug beat carries eight signed 16-bit lanes, 1,024 phase codes per turn. The DMA length field is 20 bits in bytes, up to 65,535 complete 16-byte beats. The packetizers compare a counter against the programmed length L. It starts at 0 after reset and restarts at 1 after TLAST, so the first packet can be L + 1 beats. Allow space and check received byte count. They are free-running debug taps without a common trigger. They do not provide synchronous raw I/Q or proof of playback. DMA4 and DMA6 serve the intensity system. GPIO17 controls the photon servo. None is required to arm DMA7.

## Release and verification

The PDH5 RF assignment is independent of the reference mux. DAC230/0 drives the PDH sum, DAC230/2 carries its demodulation reference and DAC228/2 carries the separate LP tone. GPIO16 does not retune that physical LP tone. Keep converter startup and recovery outside the shot code.

Verified against the release HWH and `transport_streamer_arm.v`. The XSim test `tests/transport_streamer_arm_tb.sv` exercises the gate and generated HLS streamer with early and busy edges, cancellation, input starvation, final dwell, sticky DONE and rearm. The test starts from a synchronized trigger pulse. Physical TTL timing, RF lock and on-board throughput require a bench check. For commissioning, leave the trigger low after arming, confirm no movement, send one edge, confirm the 190 ms return and 720 ms completion, then verify a second edge without rearming has no effect.
