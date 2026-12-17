# Transport reference · independent software arm

**15 December pump and phase recorder build** — The [control code handoff](control_code_handoff.md) covers the new DMA5 receiver and GPIO14 phase gain. The ARM/DONE calls and schedule format below still apply.

**RFSoC · 14 December 2026** · Use the matching [bitstream and HWH](../pynq_overlays/latest/build_manifest.json) with the existing PYNQ overlay `ol`. The older December 11 image has the same PDH5 identifier and lacks the power register. The setup cell below replaces the signed 250 ns A/B cell. Run it once in the DMA7 owner, starting with an empty streamer. It compiles the schedules without touching hardware.

## Sequencer calls

| When | Call or action |
|---|---|
| Prepare, with trigger inhibited | `queue_transport_reference(ol, *transport_reference_B)` submits one packet and leaves ARM low. Substitute A for the rounded-center version. |
| Later, before transport | `set_transport_arm(ol, True)` writes ARM high. Keep the trigger low until this call returns. Leave ARM high. |
| Transport start | The next debounced rising edge of the external trigger spends the permission. No Python call at the edge. |
| Monitor asynchronously | `power = beat_power_counts2(ol)` reads unsigned ADC counts². |
| Check completion | Poll `transport_complete(ol)` after the trigger, for example every 2 ms with a 1 s deadline for the default 720 ms packet. Only queue again after it returns true. |
| Disarm | Inhibit triggers, then call `set_transport_arm(ol, False)`. A running shot continues through its final dwell. |

**Known cancellation before any edge** · Call `set_transport_arm(ol, False, before_trigger=True)`. The same packet remains queued. Call `set_transport_arm(ol, True)` again when ready, with no second DMA transfer. Use this option only when the sequencer knows the trigger did not happen.

**Timeout, uncertain trigger or fault** · Inhibit triggers, lower ARM without the optional argument and keep the buffer alive. Log `ol.axi_gpio_16.read(8) & 1` and `hex(ol.axi_dma_7.mmio.read(4))`. DMA status bit 0 means halted, bit 1 means idle and bits 4–6 indicate errors. A low DONE alone cannot distinguish waiting, playing and starvation. There is no abort, packet flush or trigger timestamp register. Do not resubmit, release the buffer or reset a running lock on a timeout. Keep one long-lived worker for queue, arm and completion. A second process should send that worker an arm request. Restarting Python loses ownership information.

## Register contract

| PYNQ access | Function |
|---|---|
| `axi_gpio_14.write(0x08, int(enabled))` | Bit 0, ARM. An idle low-to-high transition permits one subsequent edge. Repeated writes of 1 do not rearm. Low cancels a pending permission. |
| `axi_gpio_16.read(0x08) & 1` | DONE sets after the last dwell and clears on an accepted ARM rise or reset. Disarming leaves DONE unchanged. It may still be high from the last shot while the next one is queued. |
| `pdh_version.read(0x08)` | Beat power at `0xA0280008`. Offset `0x00` still reads `0x50444805`. |
| `axi_gpio_16.write(0x00, center_word)` | Live signed reference center. Use `0xF4EEAAAB` for the current negative I/Q orientation at 85 MHz. |
| `axi_gpio_7.write(0x08, 1)` | Internal phase. Use 0 for external reference between shots during normal PLL reacquisition. Changing source can step phase and does not disarm DMA7. |
| `axi_dma_7.sendchannel.transfer(buffer)` | One packet per transport. DMA idle can precede the trigger on a short packet or precede DONE during the final dwell. |

The PLL compares twice the reference phase to the measured 170 MHz beat. GPIO7 channel 1 controls unwrap and GPIO0 controls the actuator NCO. GPIO14 channel 1 started a different streamer on the 14 December image. On the 15 December build it sets direct phase P gain and shift. Leave these and PI settings GPIO1/2/4 to the lock owner. No DMA5 feedforward is required. Keep the sequencer line low through setup and give it ample high and low time, for example 1 µs each. The 10 µs waits below allow GPIO synchronization before the external trigger. Schedule the ARM call in advance of the edge.

Power is a continuous exponential average of one matched signed I/Q pair from ADC225/0 and ADC225/2 every 3,751 clocks at 245.76 MHz. The weight on each new sum of squares is 1/65,536. Invalid pairs contribute zero. The time constant is 1.00026 s. Noise, offsets and dark intervals count. A 190 ms pulse from dark reaches 17.3% of steady power, so compare at the same shot time. For positive readings the change in dB is `10 * np.log10(power / baseline)`. Absolute dBm needs calibration. Neither power nor DONE proves phase lock.

## Drop-in setup cell

[Open the same code as a single Jupyter cell](../python_scripts/transport_reference_independent_arm.ipynb).

The defaults reproduce the 19 ms down ramp, 152 ms plateau, 19 ms return and 530 ms center tail. The physical beat reaches 166.357798 MHz and returns near 170 MHz at 190 ms. Both packets occupy 176,947,200 clocks, with no lead-in. A uses the rounded 84,999,999.847412 Hz center. B averages 85 MHz through the tail. Both preserve phase and return to the rounded idle word after DONE. For a scan, pass `depth_hz=1_819_281.69 * shot_fudge_factor` once to the compiler and cache each distinct packet.

Each little-endian 64-bit word holds a signed FCW offset in bits 63–32 and an unsigned dwell in bits 31–0. The offset replaces the previous offset. One code is 0.457763671875 reference Hz. A downward ramp uses positive offsets with the present wiring. For K ticks write K − 1 except on the last word, where the DMA supplies TLAST and the dwell is K. Use one aligned allocation, up to 1,048,575 words. Input stalls stretch playback.

```python
import time
import numpy as np
from pynq import allocate

# Current Spectrum daemon settings. With runmanager sync on, use the shot's
# /globals attribute transport_detuning_fudge_factor if it overrides the daemon.
spectrum_ramp_det_hz = 1_819_281.69
spectrum_det_fudge_factor = 1.001

# External 85 MHz I/Q rotates backward with the measured transport cabling.
# Use +1 only if DMA1 shows a positive unwrapped phase slope for the external tone.
reference_phase_sign = -1

def prepare_transport_reference(average_center, *, idle_hz=85_000_000,
                                depth_hz=spectrum_ramp_det_hz * spectrum_det_fudge_factor,
                                ramp_s=0.019,
                                transport_s=0.190, tail_s=0.530, ramp_step_s=250e-9, flat_step_s=2e-6):
    # Units here are reference-tone Hz; the transport beat excursion is doubled.
    fabric_hz = 245_760_000
    hz_per_code = 8 * fabric_hz / 2**32
    center_word = round(idle_hz / hz_per_code)
    assert 0 < ramp_s <= transport_s/2 and tail_s >= 0 and min(ramp_step_s, flat_step_s) > 0
    assert all(0 < f < 4*fabric_hz for f in (idle_hz, idle_hz - depth_hz))

    # Identical time grid during transport. A uses one zero-offset word for the
    # tail. B continues adjusting between adjacent frequency words during the tail.
    boundaries_s = [0, ramp_s, transport_s-ramp_s, transport_s]
    if average_center:
        boundaries_s.append(transport_s + tail_s)
    pieces = [np.array([0.0])]
    for start_s, stop_s in zip(boundaries_s, boundaries_s[1:]):
        if stop_s > start_s:
            moving = start_s == 0 or stop_s == transport_s
            step_s = ramp_step_s if moving else flat_step_s
            n = int(np.ceil((stop_s-start_s) / step_s))
            pieces.append(np.linspace(start_s, stop_s, n + 1)[1:])
    edges = np.rint(np.concatenate(pieces) * fabric_hz).astype(np.int64)
    ticks = np.diff(edges)
    assert np.all(ticks >= 1)
    t = edges / fabric_hz

    # Integral of the Spectrum quintic smoothstep. Its slope is the unit-depth
    # frequency ramp. Integrating across each dwell preserves the commanded phase.
    def A(x):
        return x**4 * (2.5 - 3*x + x*x)

    x_down = np.clip(t/ramp_s, 0, 1)
    x_up = np.clip((t - (transport_s-ramp_s))/ramp_s, 0, 1)
    area_s = (ramp_s*A(x_down) + np.clip(t-ramp_s, 0, transport_s-2*ramp_s)
              + ramp_s*(x_up - A(x_up)))
    desired_turns = -depth_hz * np.diff(area_s)
    center_shortfall_hz = idle_hz - center_word*hz_per_code
    if average_center:
        desired_turns += center_shortfall_hz * (ticks / fabric_hz)

    offset_codes = np.empty(len(ticks), dtype=np.int64)
    residual_turns = 0.0
    for i, (n_ticks, turns) in enumerate(zip(ticks, desired_turns)):
        turns_per_code = n_ticks * hz_per_code / fabric_hz
        offset_codes[i] = round((turns + residual_turns) / turns_per_code)
        residual_turns += turns - offset_codes[i]*turns_per_code

    if not average_center:
        tail_ticks = round((transport_s + tail_s)*fabric_hz) - int(edges[-1])
        if tail_ticks:
            ticks = np.append(ticks, tail_ticks)
            offset_codes = np.append(offset_codes, 0)

    # Above this line all frequencies describe the physical positive RF tone.
    # Apply the measured I/Q orientation to the complete NCO phase trajectory.
    assert reference_phase_sign in (-1, 1)
    gpio_center_word = (reference_phase_sign * center_word) & 0xffffffff
    offset_codes *= reference_phase_sign

    # DMA7: signed offset in upper 32 bits; dwell in lower 32 bits.
    dwell = ticks - 1
    dwell[-1] = ticks[-1]   # Final word uses the TLAST timing convention.
    assert np.all((offset_codes >= -(2**31)) & (offset_codes < 2**31))
    assert np.all((dwell >= 0) & (dwell <= 0xffffffff))
    high = (offset_codes & 0xffffffff).astype(np.uint64) << np.uint64(32)
    words = (high | dwell.astype(np.uint64)).astype("<u8")
    assert words.nbytes < 2**23

    # Decode and compare with an ideal 85 MHz center plus the same Spectrum ramp.
    delta = (words >> np.uint64(32)).astype(np.uint32).view(np.int32)
    # Convert the decoded signed NCO words back to physical RF for the checks.
    decoded_center = gpio_center_word - (1 << 32) if gpio_center_word & (1 << 31) else gpio_center_word
    assert reference_phase_sign * decoded_center == center_word
    delta = reference_phase_sign * delta.astype(np.int64)
    count = (words & np.uint64(0xffffffff)).astype(np.int64) + 1
    count[-1] = max(1, int(words[-1]) & 0xffffffff)
    end_tick = np.cumsum(count)
    assert end_tick[-1] == round((transport_s + tail_s)*fabric_hz)
    ramp_turns = -depth_hz * (transport_s - ramp_s)
    for endpoint_s in (transport_s, transport_s + tail_s):
        k = int(np.searchsorted(end_tick, round(endpoint_s*fabric_hz)))
        assert end_tick[k] == round(endpoint_s*fabric_hz)
        offset_turns = np.dot(delta[:k+1].astype(float), count[:k+1]) * hz_per_code / fabric_hz
        beat_error_deg = 720 * (offset_turns - ramp_turns - center_shortfall_hz*end_tick[k]/fabric_hz)
        print(f"{end_tick[k]/fabric_hz*1000:.1f} ms: predicted beat phase error {beat_error_deg:+.6f}°")
    print(f"DMA7 packet: {len(words):,} words, {words.nbytes / 2**20:.2f} MiB")
    return gpio_center_word, words

# Run in the existing DMA7 owner. Keep state if the cell is rerun.
if "_transport_state" not in globals():
    reference_buffer = globals().get("reference_buffer")
    _transport_state = "idle" if reference_buffer is None else "unknown"

def beat_power_counts2(ol):
    if int(str(ol.ip_dict["pdh_version"]["parameters"]["C_IS_DUAL"]), 0) != 1:
        raise RuntimeError("This HWH lacks the power register.")
    return int(ol.pdh_version.read(0x08)) & 0xffffffff

def _dma7_idle(ol):
    sr = int(ol.axi_dma_7.mmio.read(0x04))
    if sr & 0x71:
        raise RuntimeError(f"DMA7 halted or faulted, status 0x{sr:08x}")
    return bool(sr & 2)

def transport_complete(ol):
    idle = _dma7_idle(ol)
    done = bool(ol.axi_gpio_16.read(0x08) & 1)
    return _transport_state == "arm_sent" and done and idle

def set_transport_arm(ol, enabled, *, before_trigger=False):
    global _transport_state
    if not enabled:
        ol.axi_gpio_14.write(0x08, 0)
        time.sleep(10e-6)
        # Only return the same packet to the queue if no edge could have arrived.
        if before_trigger and _transport_state == "arm_sent":
            if ol.axi_gpio_16.read(0x08) & 1:
                raise RuntimeError("Playback already finished.")
            _transport_state = "queued"
        return

    if _transport_state != "queued":
        raise RuntimeError("Need one queued, disarmed packet.")
    _dma7_idle(ol)  # Check faults. A queued DMA can be busy or idle.
    _transport_state = "unknown"
    ol.axi_gpio_14.write(0x08, 1)
    time.sleep(10e-6)
    if ol.axi_gpio_16.read(0x08) & 1:
        raise RuntimeError("DONE did not clear. Inhibit the trigger and inspect DMA7.")
    _transport_state = "arm_sent"
    print("ARM asserted. Waiting for the external rising edge.")

def queue_transport_reference(ol, center_word, words):
    global reference_buffer, _transport_state
    if not ol.is_loaded():
        raise RuntimeError("Check the loaded overlay.")
    for name in ("axi_gpio_7", "axi_gpio_14", "axi_gpio_16", "pdh_version"):
        if int(str(ol.ip_dict[name]["parameters"]["C_IS_DUAL"]), 0) != 1:
            raise RuntimeError(f"Missing channel 2 on {name}. Check bit/HWH.")
    words = np.asarray(words, dtype="<u8")
    if words.ndim != 1 or not 0 < words.nbytes < 2**23:
        raise ValueError("DMA7 expects 1 to 1,048,575 uint64 words.")

    dma = ol.axi_dma_7
    tx = dma.sendchannel
    if _transport_state == "idle":
        _dma7_idle(ol)
        if dma.mmio.read(0x28):
            raise RuntimeError("Prior DMA7 transfer detected. Check ownership.")
    elif transport_complete(ol):
        tx.wait()
    else:
        raise RuntimeError(f"Previous packet unresolved ({_transport_state}).")

    set_transport_arm(ol, False)
    if reference_buffer is None or reference_buffer.shape != words.shape:
        new_buffer = allocate(shape=words.shape, dtype=np.uint64)
        if reference_buffer is not None:
            reference_buffer.freebuffer()
        reference_buffer = new_buffer
    reference_buffer[:] = words
    ol.axi_gpio_16.write(0x00, int(center_word) & 0xffffffff)
    ol.axi_gpio_7.write(0x08, 1)
    _transport_state = "unknown"
    tx.transfer(reference_buffer)
    _transport_state = "queued"
    print(f"Queued {words.size:,} words. ARM is LOW.")

print("A — original center")
transport_reference_A = prepare_transport_reference(average_center=False)
print("B — averaged center")
transport_reference_B = prepare_transport_reference(average_center=True)
```

**Commissioning check** · Queue B and verify that an edge while disarmed produces no motion. Return low, arm separately, then send one rising edge. Verify the return at 190 ms and completion at about 720 ms. A second rising edge without another arm should have no effect. The firmware and example have been checked offline. Confirm physical trigger timing and the power scale on the bench.
