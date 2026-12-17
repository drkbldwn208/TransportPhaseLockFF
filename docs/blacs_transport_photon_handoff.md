# BLACS handoff for the transport phase lock and transverse pump

17 December 2026 · RFSoC · [Matched build manifest](../pynq_overlays/latest/build_manifest.json)

[Transport controls](#1-transport-pll-tab) · [Every-shot HDF5 recording](#2-capture-every-transport-shot-into-hdf5) · [Photon servo](#3-transverse-pump-and-photon-counter-tab) · [Acceptance checks](#4-sign-off-before-routine-use)

## Requested work

Please add a **Transport PLL** tab and a **Transverse pump / photon servo** tab. The immediate goal is hardware verification. Keep the existing frequency PI values, make feedforward and direct phase P independent switches, and preserve the normal photodiode ramp.

**During commissioning, record the residual beat phase on every shot that uses transport, including external-reference shots. Put the trace and a phase-noise spectrum in that shot’s HDF5 file.** This replaces the earlier selected-shot, separate-NPZ proposal. A missing trace must be visible in BLACS and the shot record. Shots with no transport should be marked `not_requested`. No automated gain search or atom-number feedback in this release.

| Tab | Operator inputs | Status to show |
|---|---|---|
| Transport PLL | Reference source, ramp parameters, feedforward, frequency PI, phase P, unwrap, separate queue and arm, recording duration | Requested and applied settings, queued, ARM sent, DONE, DMA faults, 170 MHz power history, phase capture and HDF5 result |
| Transverse pump | Four modes, PD settings, ramp, bin clocks, photon target, gains and slew, window, engagement threshold, grouping, trim cap, manual zero hold | Actual bin time and target rate, active units, nominal duration, expected end, trigger information and errors. Hardware does not report actual trim or engagement. |

Keep one persistent RFSoC process in charge of the loaded PYNQ overlay `ol`, DMA memory and register writes. Route both tabs through it. Snapshot settings per shot and defer edits while buffered. Avoid reprogramming the RFSoC, resetting the converters or reinitializing a locked loop on each shot. The transport and pump triggers are independent.

**Identify this release.** The SHA-256 prefixes are `25d7cc4320350a4c` for the BIT and `2050dd81f6b47cfc` for the HWH. Require receive-only DMA5, `transport_phase_control`, 21-bit GPIO14 channel 1, 32-bit GPIO17 channel 1 and photon HLS v2.0. Older overlays can return the same PDH ID. Refuse a mismatch before writing anything. All addresses below are for this release. Prefer PYNQ object names over physical addresses. Offsets are bytes, relative to the named IP. GPIO channel 1 data is at `0x00` and channel 2 data at `0x08`. Leave the direction registers alone.

## 1. Transport PLL tab

### Initial settings and test order

The loop compares the **170 MHz measured beat** on ADC225/0 and /2 with twice the selected 85 MHz reference. The external I/Q inputs are ADC224/0 and /2. The actuator NCO feeds DAC228/0. The internal reference supplies phase inside the FPGA. It needs no external RF patch.

1. Verify the known working reference and PI first. Keep the established actuator center, unwrap and converter configuration. Start with the new features off. Check the actual gains before applying the following presets, which use the archived transfer-function settings.
2. Verify the internal reference with the same PI and neither new feature. Reacquire deliberately after changing source. A source switch can step phase.
3. Enable internal frequency feedforward alone and verify the ramp sign and return on the beat. Capture a baseline for each configuration.
4. Once locked with a small residual, try **phase P = −64, left shift 10**. If quiet, try −128 at the same shift. Keep the frequency PI fixed. If a new peak, ringing, slips or loss of lock appears, clear only GPIO0 channel 2 bit 0 to restore the preceding configuration. Check with a stationary beat before a full ramp.

| Internal-reference test | Frequency Kp, right shift | Frequency Ki, right shift | Phase P, left shift | GPIO14 +0 | GPIO0 +8 |
|---|---:|---:|---:|---|---|
| Historical PI only | −800, 0 | −8, 14 | 0, 10 | `0x000A0000` | 0 |
| Add ramp feedforward | −800, 0 | −8, 14 | 0, 10 | `0x000A0000` | 2 |
| First phase test | −800, 0 | −8, 14 | −64, 10 | `0x000AFFC0` | 3 |
| Second phase test | −800, 0 | −8, 14 | −128, 10 | `0x000AFF80` | 3 |

For an external reference use GPIO7 +8 = 0 and GPIO0 +8 = 0 for the baseline or 1 for phase P. Internal uses GPIO7 +8 = 1. Set the phase word with the phase path disabled before enabling it. Avoid enabling it with a large unwrapped offset.

**Why start small?** Phase P adds to the accumulated NCO phase. The ordinary PI continues to actuate frequency. For error code `e`, the phase addition is `(e × phase_p) << phase_left` modulo 2³². The detector uses 1,024 codes per turn. With two optical turns per RF turn, shift 10 gives an ideal signed optical command ratio of `phase_p / 2048`. The first step is only −0.03125 rad of commanded beat phase per radian of error, before the physical response.

The [two archived sweeps](../python_scripts/transport_loop_sweeps.csv) give about 18–19° phase margin at 120 kHz with the old PI. Applying the controller change to those sweeps predicts about 20–21° at −64 and 22° at −128, with little crossover change. These are small-signal estimates over 2–200 kHz. The margin is modest and higher-frequency stability is unverified. Compare the 100–200 kHz bump and check 200–600 kHz for new peaks. Expect little change at a few kHz from this first phase step.

### Transport register map

| PYNQ object | AXI base | +0x00 | +0x08 |
|---|---|---|---|
| `axi_gpio_0` | `0xA0070000` | 32-bit **actuator** center FCW. Nominal positive 85 MHz is `0x0B115555`. Preserve the live calibration. | Bit 0 adds phase P, bit 1 enables feedforward. Values 0/1/2/3 mean PI only / PI + phase P / PI + FF / all three. |
| `axi_gpio_1` | `0xA0080000` | Signed 16-bit frequency Kp, −800 = `0xFCE0` | Signed 16-bit frequency Ki, −8 = `0xFFF8` |
| `axi_gpio_2` | `0xA0110000` | Kp arithmetic right shift 0–31 | Ki arithmetic right shift 0–31 |
| `axi_gpio_4` | `0xA0130000` | Feedback enable, 1 in operation | Active-high integrator reset, 0 in operation |
| `axi_gpio_7` | `0xA0160000` | Unwrap enable. Preserve existing setting. | Reference select, 0 external, 1 internal |
| `axi_gpio_14` | `0xA00D0000` | Signed phase P in [15:0], left shift in [20:16] | Bit 0 transport ARM, independent of phase gain |
| `axi_gpio_16` | `0xA00F0000` | Signed **reference** center FCW, `0xF4EEAAAB` for current negative I/Q orientation | Read-only bit 0 sticky DONE |
| `transport_phase_control` | `0xA0580000` | Recorder length [31:8], arm [0] | Read-only recorder status, detailed below |
| `pdh_version` | `0xA0280000` | Read-only ID `0x50444805` | Read-only unsigned measured beat power in ADC counts² |

Validate signed 16-bit gains before masking with `0xffff`. Pack the phase word as `(phase_left << 16) | (phase_p & 0xffff)`. Preserve both mode bits in a single shadow word. GPIO4 enable low gates new PI errors to zero. A previous integral correction can remain. Reset high clears the accumulator and holds other pipeline registers. Neither is a general output mute. Feedforward is independent of loop enable. Leave `perturbation_gen_0` idle during science shots, with `amp_err` +0x18, `amp_nco` +0x20 and `start_r` +0x40 zero.

For the power graph, read `ol.pdh_version.read(8) & 0xffffffff` locally at about 20 Hz with actual monotonic timestamps. Plot a rolling history. The FPGA takes one matched I/Q pair every 3,751 fabric clocks and exponentially averages I² + Q² with weight 1/65,536, giving a 1.00026 s time constant. Invalid pairs contribute zero. Compare equivalent shot times. This is a slow relative power indicator, with no lock flag or absolute dBm calibration.

### DMA7 schedule and source preservation

Use the [independent ARM notebook](../python_scripts/transport_reference_independent_arm.ipynb) for the compiler and state machine. Cache each distinct waveform, then queue one packet per shot through `axi_dma_7.sendchannel` (base `0xA0060000`). The compiler's averaged-center option is a good default. The center choice is independent of feedforward.

**Change the queue helper when integrating it.** The notebook's `queue_transport_reference` unconditionally selects internal. Remove its `ol.axi_gpio_7.write(0x08, 1)` in the BLACS port. Select the source once during setup, then check that the readback matches before transferring. Never toggle the mux briefly during a locked external shot. **Even with Spectrum driving the external reference, queue and arm a matching DMA7 schedule** to generate the accepted recorder start. Give Spectrum its normal synchronized trigger. Check any timing offset between Spectrum and M17 on the bench.

- Fabric clock 245,760,000 Hz. Eight samples per clock give `Hz/FCW = 8 × 245760000 / 2³² = 0.457763671875`. One aligned little-endian uint64 packet, 1–1,048,575 words. Bits [63:32] are the signed offset from center, replacing the previous offset. Bits [31:0] are the dwell. For K ≥ 1 fabric ticks use K−1, except the final TLAST word uses K. DMA supplies TLAST. Stalls stretch the schedule.
- For the measured I/Q orientation, the internal reference runs backward. A downward physical ramp has a **positive** offset. While internal, FF enabled and the streamer active, the actuator center becomes `GPIO0_center − DMA7_offset`. The reference uses `GPIO16_center + DMA7_offset`. Send the offset once in reference units. The beat excursion doubles optically.
- Current example uses a 19 ms quintic down ramp, 152 ms plateau, 19 ms return and 530 ms center tail. Reference depth is `1,819,281.69 Hz × transport_detuning_fudge_factor`, using the shot override when present. At 1.001 the beat goes from 170 to about 166.357798 MHz, returns at 190 ms and finishes at 720 ms. The compiler uses approximately 250 ns moving dwells and 2 µs flat dwells, carrying fractional phase error between words. Idle returns to the rounded center. Phase continues across triggers.
- DMA0/1/2 remain separate short debug receivers for measured phase, external reference before the mux and narrowed summed error. GPIO3 +0/+8 and GPIO5 +0 set their lengths. Leave them out of routine capture. DMA5 is now **receive only**.

## 2. Capture every transport shot into HDF5

### BLACS sequence and ownership

1. **Prepare.** In `transition_to_buffered`, remember the exact H5 path and full filename stem including the repeat suffix. Allocate a unique attempt token so a retry cannot pick up an old reply. Store the requested settings under `/devices/<transport_device>` at compile time. Keep M17 low, confirm the previous shot is resolved, lower GPIO14 +8, allow 10 µs for synchronization and queue DMA7. Keep its contiguous buffer alive. DMA7 idle alone is insufficient to release a buffer.
2. **Prime capture.** Use [transport_phase_capture.py](../python_scripts/transport_phase_capture.py) on the board. Call `record = cap.arm(ol, duration_s=0.190)` **once**, before transport ARM. It starts the DMA5 receiver if needed, transfers into an int32 buffer and arms the recorder. Check waiting bit 0 at `transport_phase_control.read(8)` with M17 inhibited. Read and save the applied settings now. If preparation fails, withhold ready and report the fault. DMA7 may already contain the packet.
3. **Arm transport separately.** A later sequencer hook can call `set_transport_arm(ol, True)` before M17. A low-to-high transition while idle grants permission for one subsequent debounced rising edge and clears DONE. Allow the helper's 10 µs guard and verify DONE low. A low DONE alone cannot prove readiness. Leave ARM high through playback. Repeated writes of 1 do not rearm.
4. **Start.** The accepted M17 edge starts the streamer and any armed recorder together. No Python call is required at that instant. Early, falling and repeated edges cannot substitute. Use idle-low digital triggers with ample high and low times, e.g. 1 µs each. Do not assume a PS timestamp is the hardware edge time.
5. **Collect.** After the expected capture interval call `phase_rad = cap.collect(ol, record, timeout_s=1.0)`. The timeout runs from this call. Allow additional trigger wait if calling early. Collection checks status and byte count, copies the data to float64 radians and releases the DMA5 buffer. It can finish during the reference tail. Return signed codes and shot metadata to the PC as one binary reply or via a temporary shared file. Keep hardware access in the board owner. Do not open the shot H5 there.
6. **Complete independently.** Poll `transport_complete(ol)` for this arm cycle, sticky DONE and DMA7 idle without faults. A 2 ms poll and 1 s deadline from expected M17 suit the 720 ms example. Adjust for other schedules. Then lower ARM. Preserve the helper's completed state for the next queue. DONE can remain high until the next arm. A completed capture does not prove the ramp finished, and DONE does not certify optical lock.
7. **Commit on the PC.** In the transport worker's post-shot hook, normally `transition_to_manual`, verify the reply's shot ID and attempt token, prepare the spectrum, then take the normal labscript HDF5 lock for the short write to this shot. Import `labscript_utils.h5_lock` before `h5py` in the worker. Close the file before reporting success. Avoid holding its lock while waiting on RFSoC transfers. A staging file can be removed after the H5 commit is verified.

**Abort before a known absent trigger.** Inhibit M17, disarm with `set_transport_arm(ol, False, before_trigger=True)` if ARM had been asserted and call `cap.cancel(ol, record)` for an outstanding receiver. DMA7 retains its packet. Reuse only that same verified schedule with a fresh capture arm. Do not queue over it.

**Timeout or unknown trigger state.** Inhibit new triggers, lower ARM without the optional argument, retain DMA7 memory and log DONE plus `ol.axi_dma_7.mmio.read(0x04)` (bit 0 halted, 1 idle, 4–6 errors). Disarm cannot abort playback. Resolve the existing packet before another queue. Cancel an uncollected DMA5 transfer through the helper. A failed `collect` already performs cleanup. Record a fault for this shot and require operator review of unresolved hardware state. Never fill a missing trace with zeros or the last record.

### Data format and checks

`axi_dma_5.recvchannel` at `0xA0040000` records the PI input before the feedback enable gate. This is the in-loop residual, approximately **2 × selected reference phase − measured beat phase** in the configured I/Q orientation. Unwrap and any error injection are included. Do not double it again or subtract the ideal ramp from it. Tracking errors, slips, detector noise and loss of beat light can all appear. A small residual cannot establish absolute optical phase stability.

- The recorder sums eight lanes and decimates by 32 with a third-order CIC. Sample rate 7,680,000 Hz, signed int32, 2π/2²² rad/code. At the tap the first averaging window is centered at `46.9375 / 245760000` s (191 ns) after accepted start. This excludes optical and detector delays. Sample i is centered at `first_sample_s + i/sample_rate_hz`. A wrap inside the averaging interval cannot be undone offline.
- Start with the actual 190 ms illuminated trajectory. Include any extra lead-in between M17 and light in the capture duration and record its offset. The 24-bit limit is 16,777,215 samples, subject to contiguous DDR. For 190 ms, N = 1,459,200 and the exact payload is 5,836,800 bytes. Conversion on the board is `codes = np.rint(phase_rad / cap.RAD_PER_CODE).astype("<i4")`. Send those bytes directly with metadata.
- The helper owns recorder control +0, low then `(N << 8) | 1`. Status +8 bits 0/1/2 mean waiting/running/last word queued, 3/4/5 mean loss/interruption/bad length, [31:8] count queued words. Accept only completed receive DMA, `4*N` transferred bytes and status `(N << 8) | 4`, i.e. `0x16440004` at 190 ms. On fault also log DMA5 S2MM status at +0x34. The monitor cannot pause the loop. Its FIFO covers only about 67 µs of receiver stall.

### Proposed shot-file contract

Use `/data/<transport_device>` for a dedicated group, e.g. `/data/transport_pll`. Use the actual connection-table name consistently. Save the following in the H5 itself. A path to an external file alone is insufficient.

| Entry | Contents |
|---|---|
| `phase_code` | Exact signed little-endian int32 waveform, length N. This is the primary record. |
| `frequency_hz`, `phase_psd_rad2_per_hz` | One-sided Welch frequency grid and density in rad²/Hz for the quick-look plot. |
| Group attributes | `shot_id`, `attempt_id`, `capture_ok`, failure reason if any, `sample_rate_hz`, `rad_per_code`, `first_sample_s`, `n_samples`, `phase_rms_rad` about the full-record mean, PSD method, settings JSON |
| Settings JSON | Build hashes, source, sign, both center FCWs, schedule ID or hash and timing, actual depth, planned trigger and light times, gains and shifts, loop/reset/unwrap, mode, ARM/DONE history, injection state, DMA validation and timing, power with timestamp. Distinguish requested from read-back values. |

The following example takes the **validated** raw payload from the board. Check the token and shot ID against the pending request before calling. Use a fresh group for the shot and reject duplicate data. On a failed acquisition write `capture_ok=False`, the ID and the reason instead. Preserve valid phase data even if a later transport DONE check fails, and record that as a separate playback fault.

```python
import json
import numpy as np
from scipy.signal import welch
import transport_phase_capture as cap

def phase_products(payload, n_samples):
    # PC side, before acquiring the shot-file lock.
    if len(payload) != 4*n_samples or not 2 <= n_samples <= cap.MAX_SAMPLES:
        raise ValueError("Unexpected DMA5 payload length")
    codes = np.frombuffer(payload, dtype="<i4")
    phase_rad = codes.astype(np.float64) * cap.RAD_PER_CODE
    nseg = min(15_360, n_samples)
    f_hz, psd = welch(phase_rad, fs=cap.SAMPLE_RATE_HZ, window="hann",
                      nperseg=nseg, noverlap=nseg//2, detrend="constant",
                      return_onesided=True, scaling="density")
    return codes, f_hz, psd, float(phase_rad.std()), nseg

def save_phase(group, products, shot_id, attempt_id, settings):
    # group is the current shot's dedicated transport group, with the H5 lock held.
    codes, f_hz, psd, rms_rad, nseg = products
    if "phase_code" in group:
        raise ValueError("Existing trace for this shot. Check attempt ID.")
    group.attrs.update(capture_ok=False, shot_id=str(shot_id), attempt_id=str(attempt_id))
    group.create_dataset("phase_code", data=codes, dtype="<i4",
                         shuffle=True, compression="gzip", compression_opts=1)
    group.create_dataset("frequency_hz", data=f_hz)
    group.create_dataset("phase_psd_rad2_per_hz", data=psd)
    group.attrs.update(n_samples=codes.size, sample_rate_hz=cap.SAMPLE_RATE_HZ,
                       rad_per_code=cap.RAD_PER_CODE, first_sample_s=cap.FIRST_SAMPLE_S,
                       phase_rms_rad=rms_rad, psd_nperseg=nseg, psd_noverlap=nseg//2,
                       psd_method="Welch, one-sided Hann, subtract each segment mean",
                       settings_json=json.dumps(settings, allow_nan=False))
    group.attrs["capture_ok"] = True
```

For 190 ms, the quick-look PSD uses 2 ms segments with 50% overlap, 500 Hz spacing and 750 Hz equivalent noise bandwidth. It suppresses very slow motion. Use the raw waveform and `cap.phase_psd` for 5.26 Hz spacing or to examine the two ramps separately. Full-record RMS need not equal the integral of this segmented PSD. The CIC droop is about 0.18 dB at 500 kHz. Store data in radians, without a dBc/Hz conversion.

**Throughput.** A 190 ms shot adds 5.57 MiB raw plus about 120 KiB of spectrum before compression. Budget about 5.55 GiB per 1,000 shots uncompressed. At an effective 10 MB/s the trace transfer alone takes 0.58 s. Start it during the 530 ms tail when possible. Measure capture, transfer and H5 close times under real shot load against the 2 s allowance. If compression slows acquisition, store uncompressed int32 first. Do not silently skip captures.

**Offline check.** A 190 ms synthetic record with a 30 kHz sine at 0.2 rad peak and 0.005 rad RMS white noise gave a 30 kHz PSD peak and 0.14151 rad full-record RMS. All 1,459,200 signed codes survived the HDF5 round trip. The example rejected both a short payload and an attempted duplicate write. This verifies the file format locally. The board-to-PC transfer and BLACS lifecycle still need testing.

## 3. Transverse pump and photon counter tab

Integrate with the existing DyControl `RFSOCTPIntensity/tp_intensity_host_schedule.py` worker or transfer its DMA6 ownership to the replacement. Do not run two uploaders. Keep pump settings and results under `/results/tp_intensity_streamer`, distinct from the Red Pitaya histogram at `/results/photon_counter`. Use the existing photodiode (PD) signal on ADC224/1 and pump command on DAC228/3.

### Mode selector

| GPIO17 [1:0] | Rising edge on L17 | Command during the shot | Packet required |
|---|---|---|---|
| 0 · PD ramp | Start the usual ramp | PD PI tracks the programmed request. Window ignored. Default mode. | DMA6 |
| 1 · Photon only | Start a timed window | Photon PI directly drives DAC codes. Zero output outside the window. The first bin may straddle L17. | **None.** DMA6 is not consumed. |
| 2 · Ramp + external photon engagement | Start ramp and window | PD follows the ramp. A later G13 rising edge permits photon correction. Absent edge leaves the ramp unchanged. | DMA6 |
| 3 · Ramp + count engagement | Start ramp and window | PD follows the ramp. Photon trim engages after the first qualifying count group. Absent crossing leaves the ramp unchanged. | DMA6 |

**Modes 2 and 3 keep the programmed ramp running.** The photon PI adds a signed bounded correction to the PD request. The PD remains the inner loop driving the DAC. The timer starts at L17, so include any delay before engagement. Both the timer and streamer must be active. When either ends, the nested request goes to zero. A timeout does not cancel DMA6. Wait for the full packet and timer before reconfiguration. A mode 1 shot would leave any prequeued ramp pending.

L17 and G13 are separate debounced digital edges. Use idle-low signals, e.g. ≥1 µs high and low, with G13 strictly after the ramp is active. A coincident G13 edge, a pre-existing high level or a second L17 pulse cannot substitute. M14 receives photon pulses. N14 starts the separate histogram. Neither starts the pump. M17 belongs to transport.

### Pump register map and encoding

| PYNQ object | AXI base | +0x00 | +0x08 |
|---|---|---|---|
| `axi_gpio_9` | `0xA0180000` | Live manual DAC override enable | Manual DAC value. For zero hold set +8 to 0 **before** +0 to 1. Release with +0 = 0. |
| `axi_gpio_11` | `0xA00A0000` | PD request source, 0 DMA6, 1 manual. Use 0 for streamed shots. | Manual PD request, 0–32767 |
| `axi_gpio_17` | `0xA0100000` | Packed mode word below | Window in 245.76 MHz clocks, 1–0xffffffff in timed modes. 20 ms = 4,915,200 and 200 ms = 49,152,000. |
| `photon_counting.axi_gpio_1` | `0xA02B0000` | Histogram arm. Leave alone. | Free-running servo bin length in clocks, 1–65535. **Different from top-level GPIO1.** |
| `axi_gpio_15` | `0xA00E0000` | PD ADC monitor, read low 16 bits as signed | — |
| `axi_gpio_10`, `axi_gpio_12` | `0xA0090000`, `0xA00B0000` | Existing demodulation phase and drive amplitude respectively. Preserve the calibrated values. | — |

| HLS object | +0x10 | +0x18 | +0x20 | +0x28 | +0x30 |
|---|---|---|---|---|---|
| `fast_servo_controller_0` · `0xB0030000` | PD enable | ADC bias, s16 | DAC bias, s16 | PD Kp | PD Ki |
| `photon_counter_contr_0` · `0xB0050000` | Photon enable | Target, 1–65535 counts/bin | Photon Kp | Photon Ki | Maximum slew, 1–32767 codes/update |

Both HLS controllers use signed 28-bit gains with 18 fractional bits. Compute `q = round(gain * 2**18)`, reject outside `−2**27 <= q < 2**27`, and write `q & 0x0fffffff`. These gain units differ from the transport registers. Restore the known PD settings at setup, **enable 1, ADC bias −4, DAC bias 0, Kp −0.25, Ki −0.020000457763671875**. Their gain words are `0x0FFF0000` and `0x0FFFEB85`. The earlier photon readback of −8, −2, slew 41 was taken with photon feedback disabled.

```python
def pump_mode_word(mode, cap=0, threshold=0, sum16=False):
    # Integer fields already checked by the tab. Zero all unused fields.
    if mode not in (0, 1, 2, 3) or not 0 <= cap <= 8191 or not 0 <= threshold <= 65535:
        raise ValueError("Check pump mode, trim cap and threshold")
    if (mode < 2 and cap) or (mode != 3 and (threshold or sum16)):
        raise ValueError("Clear inactive fields")
    return mode | (int(bool(sum16)) << 2) | (cap << 3) | (threshold << 16)
```

- Bits 1–0 select mode. Bit 2 selects a single bin (0) or the sum over nonoverlapping groups of 16 bins (1) for mode 3 qualification. Bits 15–3 set the absolute trim limit in PD request codes. Bits 31–16 set the threshold in total counts per group. Example `pump_mode_word(3, 4, 24, True) == 0x00180027` permits ±4 PD codes after **at least 25** photons in 16 bins. Equality does not qualify. Once engaged it stays engaged through a positive ramp even if counts subsequently fall.
- Use `dt_s = bin_clocks / 245760000`. Show both the desired rate and `round(rate_cps * dt_s) / dt_s`, the realizable rate. Reject a rounded target of zero for active control. At 1,230 clocks, two counts/bin means 399.61 kcps and a 16-bin group lasts 80.08 µs. The target is always **per bin**. Only the engagement decision uses the group sum.
- Nested control skips the first potentially partial bin and mode 3 discards its qualifying group. The next control bin seeds the previous error without a jump. The following bin can change trim. With `e = measured − target`, the increment is `Kp*(e − previous_e) + Ki*e`. The stored trim follows the limited correction, retains fractional codes and respects slew, trim cap, PD request limits and PD DAC saturation. A zero nominal request clears trim. Mode 3 must qualify again. Mode 2 remembers a G13 edge until the ramp/window ends.
- Keep separate gain presets. Mode 1 uses DAC codes and the original positional PI with output slew limiting. Modes 2/3 use PD request codes. Kp is codes/count, Ki codes/count/update and slew codes/update. Negative gains assume more request gives more photons. In nested modes only the trim is slew limited. A programmed ramp can move faster.

### Pump shot sequence and first test

1. Inhibit the pump triggers between shots, wait for previous activity to end, apply the GPIO9 zero hold and disable photon control for configuration. A manual hold does not stop the shot timer or DMA. Mode 1 can integrate behind the hold if left enabled.
2. Configure GPIO11, the PD, bin length, photon registers, GPIO17 duration and mode. Keep PD enabled in 0/2/3. The mode and duration latch on shot start. Other settings are live. Allow about 1 ms for synchronization and completion of an old free-running bin.
3. In modes 0/2/3, use `axi_dma_6.sendchannel` (base `0xA0050000`). Each little-endian uint32 word is `(pd_request << 16) | (ticks - 1)` for 1–65,536 clocks. Split longer holds and append a zero word carrying TLAST. Use positive signed PD ADC requests **0–32767**. Validate before casting or packing. The existing host converter defaults to scaling by 65,535 and clipping to uint16. A set sign bit makes a nested request invalid and forces it to zero. Preserve the verified ADC calibration, or use scale 1 for input already in ADC counts.
4. Use [TpIntensityBufferController](../python_scripts/tp_intensity_rfsoc_buffer.py) once at idle with `overlay=ol, shot_recording=None, servo_configuration=None`. Construction restarts DMA6. Call `load_and_arm(words, metadata={"command_units": "adc_counts"})` once per ramp. Skip both upload and wait in mode 1. Remove the retired power LUT, mW upload, `intensity_control`, `intensity_servo_*` and `intensity_shot_*` setup and teardown writes. The separate DMA4 calibration remains available.
5. Enable the photon core in modes 1–3 as intended. Release the zero hold before L17 with triggers still inhibited. Allow the output to settle. After the shot check DMA completion and wait through the longer of the programmed window and nominal packet. The current DMA6 `wait_done` checks transfer idle only. There is no hardware pump DONE or software flush. Keep an untriggered packet accounted for on abort.
6. Log the mode word and decoded fields, window, bin clocks, target, quantized gains, biases, slew, cap, packet ID, trigger timings and worker errors. Report requested/issued triggers separately from measured events. There is no live threshold, engagement or trim readback. The DMA3 histogram is independent and can lose data if backpressured. Its bins are not a synchronized record of the servo state.

**Bring-up.** First compare mode 0 with mode 2 at zero cap on the same PD waveform, using a window covering the light. Then exercise delayed G13 and mode 3 threshold equality/crossing with a small permitted cap. Confirm correction direction on the PD monitor before increasing the cap. For a limited trim test, a suggested starting point is Kp = −0.25, Ki = −0.01, slew = 1 PD code/bin, cap = 4 PD codes, only if ±4 is an acceptable excursion. This is a direction test, not a calibrated damping gain. The photon rate per PD request code has to be measured for that.

## 4. Sign-off before routine use

- [ ] Verify build identity and register readbacks. Switching tabs, reading power and queueing a packet leave the selected reference and the live loop alone.
- [ ] With ARM low, M17 causes no playback or phase record. One fresh ARM accepts a single rising edge. A second pulse without rearming is ignored. Confirm 190 ms return and 720 ms DONE for the example.
- [ ] Confirm a complete HDF5 trace for internal **and** external shots. Reopen each file, verify the shot ID, sample count, scale and RMS. Exercise a cancelled trigger and a missing payload. Neither may reuse an earlier waveform.
- [ ] Check the four pump modes, both engagement methods and timeout. Verify mode 1 consumes no packet. Check concurrent DMA5/6/7 activity with normal imaging and logging. Measure the actual post-shot latency.
- [ ] Review the [simulation and implementation checks](pump_transport_tests.md) separately from physical commissioning. The timings and gain estimates here do not establish optical performance.
