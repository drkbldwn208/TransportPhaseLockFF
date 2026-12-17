# RFSoC control handoff for transport and the transverse pump

16 December 2026 · [TransportPhaseLockFF build manifest](../pynq_overlays/latest/build_manifest.json) · [Verification and bench checks](pump_transport_tests.md)

Use the matched bitstream and HWH with SHA-256 prefixes `25d7cc43` and `2050dd81`. This build has `transport_phase_control`, receive-only DMA5, 32-bit GPIO17 and `photon_counter_contr_0` v2.0. The PDH version word alone also matches older builds with incompatible controls.

| Feature | Recommended starting point |
|---|---|
| [170 MHz power history](#1-power-history-for-the-transport-beat) | Read on the RFSoC at 20 Hz, timestamp there, redraw at 5–10 Hz. |
| [Transport phase noise](#2-recording-transport-phase-during-the-sequence) | Opt into individual shots. Record the illuminated 190 ms, [save signed codes to this PC](#saving-selected-records-directly-to-the-pc), calculate spectra on the PC. |
| [Two-second budget](#will-this-fit-in-two-seconds) | At an effective 10 MB/s allow about 0.8 s after illumination, or 1.3 s if collection waits for the reference tail. Verify under shot load. |
| [Transverse pump](#3-photon-servo-gui-for-the-transverse-pump) | Default to the usual photodiode ramp. Test photon assistance with zero allowed correction first. |

Keep one long-lived PYNQ owner of the loaded overlay `ol`, its DMA buffers and its register writes. Have the two GUIs request settings and receive telemetry from that owner. Snapshot the requested settings into each shot before arming. Defer edits until the next idle interval. The examples below describe worker integration. No new GUI or server commands are installed.

## 1. Power history for the transport beat

Read `int(ol.pdh_version.read(0x08)) & 0xffffffff`. This is the **170 MHz measured beat** in unsigned ADC counts². Offset zero is the PDH identifier. No trigger, DMA or register write is involved.

The [power monitor](../TransportPhaseLockFF.srcs/sources_1/new/beat_power_monitor.v) samples one matched lane of I and Q every 3,751 clocks at 245.76 MHz. It updates every **15.263 µs** and weights each new I² + Q² by 1/65,536. Invalid pairs contribute zero. The output is an exponential average with **1.00026 s time constant** and approximately **0.159 Hz** bandwidth. A 190 ms burst from dark reaches only 17.3% of its continuous value. Include the dark part of the sequence in the plot and compare identical times in successive shots. Allow about five seconds after a step for 99% settling.

**Can the PS poll every millisecond?** A 1 ms interval is a reasonable best-effort test locally. There is no guaranteed polling period in this PYNQ/Linux worker. [Python scheduling](https://docs.python.org/3/library/time.html#time.sleep) can delay a read, and the GPIO holds only the current value. It has no history or FPGA timestamp. Polling at 1 kHz cannot recover the unsmoothed waveform. A deterministic millisecond trace of the actual power would require a faster hardware average and timestamped or uniformly sampled capture in the FPGA.

Use the worker's timer to append one point per tick. Keep the graph window bounded, send batches to the PC and show gaps instead of interpolating over stalls. Use measured time on the x-axis. For relative dB use `10*log10(power / reference_power)` with both values positive. Label zero as below range. Absolute dBm needs calibration. Power alone cannot certify phase lock.

```python
# RFSoC, run once. Then call sample_power() from the worker's 50 ms timer.
from collections import deque
import time
import numpy as np

read_power = ol.pdh_version.read
history = deque(maxlen=20 * 600)  # 10 min at 20 Hz
def sample_power():
    t0 = time.monotonic_ns()
    power = int(read_power(0x08)) & 0xffffffff
    t1 = time.monotonic_ns()
    history.append(((t0 + t1) // 2, power, t1 - t0))
```

To test 1 ms polling, temporarily request that interval under normal shot and disk load. After collecting points, inspect `np.percentile(np.diff([p[0] for p in history])*1e-6, [50, 99, 100])` for actual gaps in ms. The third field measures read duration in ns. Schedule against absolute monotonic deadlines and skip missed ticks. Keep network calls, plotting and file writes out of this callback. Monotonic time is local to the board. Log a UTC anchor separately for cross-machine plots.

For planning, allow tens to a few hundred microseconds of wake-up lateness for a lightly loaded local Python worker, with occasional millisecond-scale gaps under load. These estimates have not been measured on this RFSoC. A fixed delay shifts the trace in time. Its variation from read to read causes jitter. The FPGA keeps updating during either one. If a point is plotted at its scheduled time, the apparent error for a short delay is approximately `(instantaneous power − filtered power) × delay_s / 1.00026`. One millisecond immediately after a full on/off step changes the reading by at most about 0.10% of the step. Use the measured read timestamps to remove that plotting error.

## 2. Recording transport phase during the sequence

Use the [independent ARM setup cell](../python_scripts/transport_reference_independent_arm.ipynb) once in the existing DMA7 owner. Put [transport_phase_capture.py](../python_scripts/transport_phase_capture.py) on its import path. The setup cell compiles reference schedules. Reuse the chosen one unless shot parameters change.

| Resource | Function in this build |
|---|---|
| `axi_dma_7.sendchannel` | One frequency/dwell packet per shot. The [reference format](transport_control_handoff.md) and signed center convention still apply. |
| `axi_gpio_7` +0 / +8 | Unwrap enable / reference selection, 1 internal and 0 external. The supplied queue helper selects internal. |
| `axi_gpio_16` +0 / +8 | Live signed reference center / sticky end of final dwell (DONE bit 0). |
| `axi_gpio_14` +0 / +8 | Direct phase P gain, signed bits 15–0 with left shift in 20–16 / independent transport ARM bit 0. |
| `axi_gpio_0` +0 / +8 | Actuator center FCW / bit 1 subtracts the active internal reference offset from that center, bit 0 adds direct phase P to the normal frequency PI. Zero retains frequency PI alone. |
| `axi_dma_5.recvchannel` | Optional phase data to DDR. **Do not send a second ramp to DMA5.** |
| `transport_phase_control` +0 / +8 | Recorder arm and sample count / recorder status. The capture helper owns both. |

The accepted transport edge starts the streamer and any armed recorder together. The recorder measures the PI input, approximately **twice the selected reference phase minus the measured beat phase**, in the configured I/Q orientation. It includes the unwrap setting, detector noise and any injected test signal. Turn injection off for normal measurements. The sign and factor of two are already in the samples. A deterministic tracking error contributes to the measured RMS. A wrap inside a hardware averaging window cannot be undone later.

### Order of events

```text
                         Accepted M17 edge      +190 ms            +720 ms
DMA7   queue → ARM high         |---- transport ----|-- center tail ---| DONE
DMA5   optional recorder arm    |---- phase data ---| collect → save on PC
```

1. With the trigger inhibited, queue one DMA7 packet. ARM stays low. If logging is selected and the previous writer is free, call `cap.arm` now. It reserves DMA memory and primes the receiver. It never arms transport.
2. The sequencer may assert transport ARM later. The next accepted rising edge on M17 spends that permission. Leave ARM high through playback. There is no PS timing call at the edge. A trigger rejected by the transport logic cannot start the recorder.
3. Collect the record after the selected interval. DMA5 can finish while the reference tail is still playing. A 190 ms capture starts at the accepted edge, so include any lead-in in the requested duration if the schedule changes.
4. Independently poll `transport_complete(ol)` until true before reusing DMA7. It checks this arm cycle, DONE and DMA idle. With the example schedule the ramp returns at 190 ms and the 530 ms tail ends at **720 ms**. DMA7 idle alone can occur before the last dwell ends.

```python
# RFSoC hooks. Initialize the optional file writer below once at worker startup.
import time
import transport_phase_capture as cap

def prepare_transport_shot(ol, schedule, record_this_shot):
    # Call once with M17 low. The existing helper leaves transport ARM low.
    queue_transport_reference(ol, *schedule)
    if record_this_shot:
        return cap.arm(ol, duration_s=0.190)
    return None

# Before the shot, after deciding whether to record
# record = prepare_transport_shot(ol, transport_reference_B, record_this_shot)

# Separate sequencer hook before M17 rises
# set_transport_arm(ol, True)

# After the physical sequence has delivered M17 and allowed at least 190 ms
def collect_transport_phase(ol, record, shot_id, settings):
    if record is None:
        return
    t0 = time.monotonic()
    phase_rad = cap.collect(ol, record, timeout_s=1.0)
    collect_s = time.monotonic() - t0
    # DMA5 memory is already released. Only ordinary NumPy data leaves this hook.
    submit_phase(phase_rad, shot_id, settings, collect_s)

# After transport_complete(ol) reports true, including the tail
# set_transport_arm(ol, False)
```

Call `collect_transport_phase(ol, record, shot_id, settings)` in the post-trigger hook. The timeout starts when `collect` is called. Run it outside the GUI and power timer. A diagnostic failure should flag the missing file and leave normal transport completion monitoring active. If allocation fails after queueing, the DMA7 packet is still queued. It can run without a phase record.

- **Certain cancellation before any trigger** — inhibit triggers, call `set_transport_arm(ol, False, before_trigger=True)` if armed, and `cap.cancel(ol, record)` if a record is pending. The same DMA7 packet is still queued. Re-arm the recorder separately before reusing it.
- **Uncertain trigger or timeout** — inhibit further triggers, lower ARM without `before_trigger=True`, keep the DMA7 buffer alive and log DONE and `ol.axi_dma_7.mmio.read(4)`. Disarm cannot abort playback. Cancel any uncollected DMA5 record. A failed `collect` already cleans up DMA5. Never infer permission to requeue from a phase-capture timeout.
- **Corrupt data** — the helper checks byte count and recorder status. At +8 bits 0/1/2 mean waiting/running/final word queued, bits 3/4/5 mean overflow/interruption/bad length, bits 31–8 count words. For 190 ms expect `0x16440004` and 5,836,800 bytes. Reject faults or short records. The tap cannot stall the lock. The 512-word FIFO covers only about 67 µs of receiver stalls, so check under simultaneous DMA traffic.

### Saving selected records directly to the PC

This PC exports `/media/levlabcukomen/6fc91069-45f7-4dfa-8a91-d28250d6547a/rfsoc-data` over NFS to `192.168.1.74`. On the PC, open **`/home/levlabcukomen/Desktop/RFSoC-Data/rfsoc-data/transport_phase/`**. The board may mount the export under a different name. Run `findmnt -rn -t nfs,nfs4 -o TARGET,SOURCE` on the RFSoC to inspect it. The board mount and write speed still need a live check.

Use a unique shot ID from the experiment, including run and repeat. Keep the phase data in a separate file. Put its path relative to the share, acquisition result and timing in the shot log. Save the schedule identifier, gains, shifts, loop enable, feedforward and phase P selections, reference sign, unwrap, injection and build ID alongside the data. Use the sequencer's trigger time if known. The filename timestamp below is the UTC save time.

```python
# RFSoC writer. Its inputs are ordinary NumPy memory and a JSON-safe settings snapshot.
import io
import json
import os
import time
import numpy as np
import transport_phase_capture as cap
from datetime import datetime, timezone
from pathlib import Path

def phase_directory():
    # Require the actual NFS export. Never fall back to a directory on the SD card.
    export = "/media/levlabcukomen/6fc91069-45f7-4dfa-8a91-d28250d6547a/rfsoc-data"
    mounts = []
    for line in Path("/proc/self/mounts").read_text().splitlines():
        source, target, fs = line.split()[:3]
        if fs in ("nfs", "nfs4") and source.rstrip("/").endswith(":" + export):
            mounts.append(Path(target.replace(r"\040", " ")))
    if len(mounts) != 1:
        raise RuntimeError("Verify the RFSoC mount of the PC rfsoc-data export")
    folder = mounts[0] / "transport_phase"
    folder.mkdir(exist_ok=True)
    return folder

def save_phase(phase_rad, shot_id, settings, compress=False):
    t0 = time.monotonic()
    # Recover the exact signed recorder codes from the helper's float64 radians.
    codes = np.rint(phase_rad / cap.RAD_PER_CODE).astype("<i4")
    packed = io.BytesIO()
    encode = np.savez_compressed if compress else np.savez
    encode(packed, phase_code=codes, sample_rate_hz=cap.SAMPLE_RATE_HZ,
           rad_per_code=cap.RAD_PER_CODE, first_sample_s=cap.FIRST_SAMPLE_S,
           shot_id=str(shot_id), settings_json=json.dumps(settings, allow_nan=False))
    t1 = time.monotonic()
    folder = phase_directory()
    tag = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(shot_id))[:100]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = folder / f"{tag}_{stamp}.npz"
    partial = path.with_suffix(".npz.partial")
    with partial.open("xb") as f:
        f.write(packed.getbuffer())
        f.flush()
        os.fsync(f.fileno())
    partial.replace(path)  # Readers only open completed *.npz files.
    return dict(file="transport_phase/" + path.name, bytes=packed.tell(),
                encode_s=t1-t0, publish_s=time.monotonic()-t1)
```

Default to **record next shot** or a configurable one in N. Use one background writer and allow only one outstanding job. If busy, log “skipped, writer busy” before arming DMA5. A [hard NFS mount](https://man7.org/linux/man-pages/man5/nfs.5.html) can retry indefinitely on a broken link. Keep filesystem calls out of the sequencer. Log exceptions against the correct shot, including a missing share or full disk. Only report “saved” after the rename succeeds. Leave incomplete `.partial` files out of analysis.

```python
# Set up once in the RFSoC worker. Check phase_directory() before enabling recording.
from concurrent.futures import ThreadPoolExecutor
writer = ThreadPoolExecutor(max_workers=1)
pending = None

def phase_writer_ready():
    global pending
    if pending is None:
        return True
    shot_id, collect_s, job = pending
    if not job.done():
        return False
    try:
        print(shot_id, "collected in", collect_s, "s", job.result())  # Send to shot log.
    except Exception as exc:
        print(shot_id, "phase save failed", exc)
    pending = None
    return True

def submit_phase(phase_rad, shot_id, settings, collect_s):
    global pending
    if pending is not None:
        raise RuntimeError("Previous phase save still pending")
    job = writer.submit(save_phase, phase_rad, str(shot_id), dict(settings))
    pending = (str(shot_id), collect_s, job)

# Before prepare_transport_shot(), even when the previous shot was unrecorded
# record_this_shot = phase_writer_ready() and requested
# if requested and not record_this_shot:
#     print(shot_id, "phase skipped, writer busy")
# Poll phase_writer_ready() at idle too, including after the last shot.
```

The example assumes one sequencer and flat, immutable per-shot settings. Only the worker touches PYNQ. The writer receives an independent array. Do not accumulate waveforms in a notebook output history or queue of pending saves.

### Will this fit in two seconds?

A 190 ms capture runs **during** transport at 7.68 MS/s, or 30.72 MB/s into board DDR. It generates 1,459,200 signed words, **5.57 MiB** per shot, about **5.44 GiB per 1,000 shots**. The helper returns an 11.13 MiB float64 copy and frees the contiguous buffer. Encoding and file staging use additional temporary RAM. Saving the entire 720 ms packet would cost 21.09 MiB. The firmware limit is 16,777,215 words (2.185 s), subject to available contiguous memory.

Allow `collect + encode + publish` after capture. For the estimates below, reserve **0.20 s** for collection and uncompressed packing on the board. This is a planning allowance. Throughput is effective decimal MB/s including flush and rename. The last column includes waiting through the 530 ms tail before starting collection.

| Effective share speed | Write 5.84 MB | Start at 190 ms, elapsed after illumination | Wait for DONE, elapsed after illumination |
|---:|---:|---:|---:|
| 3 MB/s | 1.95 s | 2.15 s | 2.68 s |
| 5 MB/s | 1.17 s | 1.37 s | 1.90 s |
| 10 MB/s | 0.58 s | 0.78 s | 1.31 s |
| 20 MB/s | 0.29 s | 0.49 s | 1.02 s |

**Use uncompressed NPZ first.** At 10 MB/s the uncompressed record should fit with either collection start time. If the two seconds start at DONE, the tail is already over. To verify, log the actual collection, encoding and publication times under full shot load. Include queue delay and check the 99th percentile and worst case. Aim for less than 1.5 s at the 99th percentile to leave room for other work.

A local Core i9-10900KF test used seven in-memory trials of synthetic 0.1 rad RMS, 50 kHz low-pass noise plus a 1 mrad white floor. Median conversion back to codes took 3.5 ms. NPZ packing took 2.2 ms for 5.84 MB, or **409 ms** with compression for 4.29 MB. Both recovered every code. At 10 MB/s compression saves only 155 ms of transfer. Board CPU time and compression ratio on real shots are unmeasured. Compress on the PC later if needed. To compare on the actual PS, time `save_phase` with both values of `compress` on one retained record outside the shot cycle.

### PC reduction

```python
# PC with transport_phase_capture.py on the Python path. No board required.
from pathlib import Path
import numpy as np
import transport_phase_capture as cap

path = Path("/home/levlabcukomen/Desktop/RFSoC-Data/rfsoc-data") / relative_file
with np.load(path, allow_pickle=False) as data:
    assert int(data["sample_rate_hz"]) == cap.SAMPLE_RATE_HZ
    phase_rad = data["phase_code"] * float(data["rad_per_code"])
    t_s = float(data["first_sample_s"]) + np.arange(phase_rad.size) / cap.SAMPLE_RATE_HZ
f_hz, psd_rad2_per_hz, rms_rad = cap.phase_psd(phase_rad)
print(f"RMS about the shot mean = {rms_rad:.5g} rad")
```

Use the saved `file` field for `relative_file`. The first window is centered about 191 ns after the accepted start at the PI tap. The FPGA sums eight lanes and applies a third-order CIC decimating by 32. Scale is 2π/2²² rad/code. Nyquist is 3.84 MHz with about 0.18 dB droop at 500 kHz. The one-sided PSD removes only the mean, uses a rectangular window and has 5.26 Hz spacing for 190 ms. Compare ramp and plateau separately, and average linear PSDs across repeated shots. Keep the time-aligned mean waveform if separating repeatable tracking errors from fluctuations.

For an offline check, a simulated 190 ms record containing a 2 kHz sine of 0.13 rad peak returned 0.091924 rad RMS. Both NPZ formats preserved all codes, including separate tests at the signed 32-bit limits. This test used a simulated DMA receiver and a temporary directory standing in for the NFS share. Repeat a selected shot with normal concurrent DMA activity before enabling routine logging.

## 3. Photon servo GUI for the transverse pump

Expose a four-way mode selector. Show the active units beside gains and slew. **Keep separate tuning presets for direct DAC control and photodiode setpoint correction.** The photon enable register alone does not select the DAC path.

| GPIO17 bits 1–0 | What L17 starts | How feedback works | DMA6 |
|---|---|---|---|
| 0 · Photodiode ramp | Normal intensity streamer | The photodiode (PD) PI tracks the ADC request. The photon core and shot timer have no effect on the DAC. | Queue one ramp. |
| 1 · Photon only | Fixed duration window | Photon PI directly commands the DAC from measured counts. It can use the first available bin, even if it straddles L17. Output goes to zero at timeout. | No packet. A previously queued packet remains queued. |
| 2 · Ramp + external engagement | Streamer and timer together | PD follows the ramp. A separate G13 rising edge during playback permits photon correction. Without that edge the nominal ramp plays. | Queue one ramp. |
| 3 · Ramp + count engagement | Streamer and timer together | PD follows the ramp. Photon correction starts after the first complete group whose count **exceeds** the threshold. No crossing leaves the nominal ramp in place. | Queue one ramp. |

**The programmed ramp keeps playing after engagement.** In modes 2 and 3 the photon controller adds a bounded signed trim to the nominal PD request. Both the stream and window must be active. If either ends, the request goes to zero. Timeout does not stop DMA6. Wait for both the full packet duration and the timer before the next shot. MM2S idle can precede the last dwell. Set the window from L17 through the intended end of light, including any delay before engagement.

Use separate, idle-low TTLs. L17 starts the pump. G13 (J46 PMOD0_4_LS) only engages mode 2 and must rise after the ramp starts, while it is still active. A coincident edge, a level held high from before start or another L17 edge will not substitute. Give both high and low levels ample time, for example 1 µs each. The debounce requires five fabric samples. M14 receives detector pulses. N14 triggers the independent histogram. M17 belongs to transport.

### Fields, units and defaults

All offsets are bytes. Gains use signed 28-bit two's complement with 18 fractional bits. Write `round(gain * 2**18) & 0x0fffffff` **after** checking that the rounded integer lies in [−2²⁷, 2²⁷−1]. Biases are signed 16-bit. Restore the PD runtime settings after loading an overlay.

| PYNQ IP | Offsets | GUI meaning |
|---|---|---|
| `fast_servo_controller_0` | 0x10, 0x18, 0x20, 0x28, 0x30 | PD enable, ADC bias, DAC bias, Kp, Ki. Verified normal settings were 1, −4, 0, −0.25, −0.0200004578. Keep enabled in 0/2/3. |
| `photon_counter_contr_0` | 0x10, 0x18, 0x20, 0x28, 0x30 | Photon enable, target counts **per bin**, Kp, Ki, maximum change per bin (1–32767). Use enable 1 and a positive target for photon feedback. |
| `photon_counting.axi_gpio_1` | +8 | Servo bin in 1–65535 fabric clocks. Leave +0 and the histogram path alone. |
| `axi_gpio_17` | +0, +8 | Packed mode word below and window in clocks, 1–0xffffffff in timed modes. 4,915,200 clocks give 20 ms. |
| `axi_gpio_11` | +0, +8 | PD request selector (0 DMA6, 1 manual) and manual request. Use 0 for streamed shots. |
| `axi_gpio_9` | +0, +8 | Live manual DAC override enable and value. To hold zero, write **+8 = 0 first**, then +0 = 1. Release with +0 = 0 only when prepared. |

```python
# Encode validated integer GUI fields. This function makes no hardware writes.
def pump_mode_word(mode, cap=0, threshold=0, sum16=False):
    if mode not in (0, 1, 2, 3) or not 0 <= cap <= 8191 or not 0 <= threshold <= 65535:
        raise ValueError("Invalid mode, trim cap or count threshold")
    if (mode < 2 and cap) or (mode != 3 and (threshold or sum16)):
        raise ValueError("Clear fields that do not apply to the selected mode")
    return mode | (int(bool(sum16)) << 2) | (cap << 3) | (threshold << 16)

# Bit 2 selects groups of 16 bins. Bits 15–3 hold the absolute trim cap.
# Bits 31–16 hold the threshold. Qualification is strictly greater than this.
example = pump_mode_word(3, cap=4, threshold=24, sum16=True)
assert example == 0x00180027
```

- Show the quantized rate. For bin duration `dt_s = bin_clocks / 245_760_000`, program `target = round(rate_cps * dt_s)` and display `target / dt_s`. Reject values outside 1–65535 for enabled control. At 1,230 clocks the bin is 5.005 µs and two counts mean 399.61 kcps. One count changes the target by 199.80 kcps. The earlier readback of Kp = −8, Ki = −2, slew = 41 was with photon feedback **disabled**.
- Threshold and target are independent. The example admits ±4 PD request codes after at least 25 photons in one nonoverlapping 16-bin group (80.08 µs here). The group sum only qualifies engagement. Subsequent updates still use single 5.005 µs bins. A shot-noise spike can engage feedback. The threshold is not a continuous on/off gate.
- In modes 2/3 discard the first potentially partial bin. Mode 3 also discards the qualifying group. The next bin seeds the previous error without a jump. The following bin can change the trim. A zero nominal request clears trim. Mode 2 remembers a previous G13 edge while playback continues. Mode 3 must qualify again.
- For error `e = measured − target`, apply `Δtrim = Kp*(e − previous_e) + Ki*e` to the previously allowed trim. The core retains fractional corrections, limits slew, prevents steps deeper into a PD DAC rail and limits the PD request to 0–32767 and the selected trim cap. This avoids building up a correction during the approach. Slew applies only to trim. The programmed ramp can move faster. Mode 1 instead uses the original direct PI with output slew limiting.
- Kp is in output codes/count, Ki in output codes/count/update and slew in output codes/update. Output codes mean **DAC codes** in mode 1 and **PD request codes** in modes 2/3. Negative gains assume detected counts rise with increasing request. Zero cap gives a useful replay test.

### Apply settings between shots

1. Inhibit triggers. Wait for the previous packet and window to end. Use the GPIO9 zero hold, allow it to settle and disable photon feedback during configuration. GPIO9 only overrides the output. Mode 1 can still integrate behind a hold if left enabled.
2. Set GPIO11 to streamed operation, restore the PD settings, then set bin, photon registers, duration and mode. The window and mode latch at shot start. Enables, gains and manual controls are live. Leave about 1 ms for synchronization and the previous free-running bin to finish.
3. In 0/2/3 use the existing [DMA6 loader](../python_scripts/tp_intensity_rfsoc_buffer.py) with `shot_recording=None` and `load_and_arm(words, metadata={"command_units": "adc_counts"})`. Ordinary words are `(pd_request << 16) | (ticks - 1)`, with 1–65,536 ticks per hold. Split longer holds and append a zero TLAST word. Use positive signed requests up to 32767 or zero. Remove old LUT, power-code and `intensity_*` diagnostic initialization, including writes that only disabled them.
4. Enable the photon PI for 1/2/3 as intended. Release GPIO9 with triggers still inhibited, then allow L17. First compare mode 0 and a zero-cap nested shot with the same waveform and a long enough window. Check the PD monitor before permitting nonzero trim.
5. Display **configured**, **trigger issued** and **expected window ended** separately. No register confirms threshold crossing, actual engagement or instantaneous trim. Store applied settings and TTL timing with the shot. Use independent diagnostics to validate behavior. The [pump implementation notes](pump_transport_controls.md) and [tests](pump_transport_tests.md) cover the controller and the separate histogram's backpressure limitation.
