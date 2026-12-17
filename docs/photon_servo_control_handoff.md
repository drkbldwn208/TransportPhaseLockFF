# Photon-counting intensity servo: experimental-control handoff

**Historical build.** For photon HLS v2.0 use the [control code handoff](control_code_handoff.md). Photon-only mode now leaves DMA6 queued. Modes 2 and 3 add a correction to the photodiode request. This build retired the linearizer and its diagnostic registers.

Updated: 2026-11-25. Reviewed against `FreqLocks` commit
`597cbe5ae7204c0f899ea0135a132a2655e44b42`, its saved block design, and the
exported photon-controller register map. This note documents existing hardware;
it does not add a BLACS/ZMQ command or change the server, RTL, or bitstream.

## What changed

A photon-counting PI can now drive the existing AOM amplitude output, **DAC228/3**,
instead of the original photodiode PI. A GPIO selects the controller, and the
intensity hardware trigger opens a separately programmed photon-feedback window.

```text
M14 photon pulses -> continuous count bins -> photon PI ----+
                                                          | GPIO17 mux
DMA6 -> setpoint streamer -> original photodiode PI --------+
                                                          |
                       intensity_linearized legacy input <-+
                                  -> diagnostic/manual-output stage -> DAC228/3
```

The photon path uses raw DAC amplitude commands. It does not use the calibrated
controller's AOM inverse LUT, ramp feedforward, or photodiode error signal. Existing
RFDC mixer settings and photodiode calibration are not changed by selecting it.
The calibrated intensity controller is a separate downstream selection and must
be bypassed to use either input of this mux.

The PI consumes a new count sample with a nonblocking stream read and updates once
per count bin. Its arithmetic can finish between bins; it no longer waits for
several new bins to advance a blocking-read pipeline. The reviewed HLS arithmetic
latency is approximately nine fabric clocks (36.6 ns), in addition to count-bin,
output, converter, and optical delays.

## Triggers, windows, and waveform playback

Fabric clock: **245.76 MHz**, or 4.06901 ns per clock. PMOD signals use LVCMOS18.

| Physical signal | Purpose |
|---|---|
| `pmod_digital_in_0`, L17 | Intensity trigger: starts the queued streamer and, if selected, the photon-servo window. |
| `pmod_photon_counter_pulses`, M14 | Photon pulses for counting. |
| `pmod_photon_counter_trigger`, N14 | Separate histogram trigger; does not start the servo window. |

Selecting photon mode **does not stop the streamer**. The same L17 event still
starts DMA6's queued schedule, and the streamer consumes the packet through TLAST.
The old photodiode PI still receives its selected setpoint and may keep integrating
while its actuator output is deselected. Its own enable register controls that PI.

The photon PI instead uses a fixed `target_counts` register. Streamer setpoints do
not become photon targets, preload the photon integrator, or supply feedforward.
The streamer's final zero also **does not end photon feedback**: GPIO17's window
duration does. Program that duration to match the intended optical-on interval.

- GPIO17 selection 0: continuously pass the original photodiode PI command.
- GPIO17 selection 1: output zero outside the window; pass photon PI commands
  during the window and hold each command between updates.
- A rising L17 event opens the window only when photon mode is selected, the
  mux is idle, and the requested duration is nonzero. Triggers during a window
  are ignored by the mux. The final held command clears on the next idle clock.
- Window duration is latched at its start. Changing its register does not shorten
  the running window. Deselecting photon mode does not cancel the mux timer:
  reselecting it before expiry can resume the remainder without a new trigger.
- Configure and switch modes between shots with triggers stopped and the previous
  window finished. There is no software mux-window cancel/acknowledge register.
- Servo bins run continuously, independently of the trigger. The first bin after
  a trigger can contain some pretrigger time. New bin length takes effect at a
  bin boundary.

Continue normal packet/DMA bookkeeping even when photon feedback is selected.
Triggering an empty streamer can leave it waiting for data; a later upload can
then run without a new trigger. The two controllers also have independent notions
of completion: waveform DMA completion is not photon-window completion.

The existing 32-bit stream format is unchanged: upper 16 bits are the intensity
setpoint; lower 16 bits encode dwell clocks minus one. The high word's physical
meaning follows the selected photodiode controller/calibration, not photon mode.
Do not put photon counts into this waveform or reinterpret existing power/ADC
conversion tables. In particular, **2000 requested ADC codes at 12 mW is not a
measurement of the actuator DAC code**.

## Register map

Use named IPs from a matching `.bit`/`.hwh` pair. Recent address reassignment means
old absolute MMIO addresses and cached Overlay objects must not be reused.
For AXI GPIO, channel 1 data is offset `0x00`; channel 2 data is `0x08`.

| Python IP / offset | Meaning |
|---|---|
| `ol.axi_gpio_17`, `0x00` | Bit 0: 0 original photodiode PI, 1 photon PI/window. |
| `ol.axi_gpio_17`, `0x08` | Photon window duration, unsigned 32-bit fabric clocks. |
| `ol.photon_counting.axi_gpio_1`, `0x08` | Servo count-bin duration, low 16 bits, fabric clocks. |
| `ol.axi_gpio_11`, `0x00` | Photodiode setpoint source: 0 streamer, 1 manual. Does not select the actuator controller. |
| `ol.axi_gpio_11`, `0x08` | Manual photodiode setpoint, existing 16-bit convention. |
| `ol.axi_gpio_9`, `0x00` | Bit 0: 1 overrides the delivered DAC command with the manual value. Use 0 for feedback. |
| `ol.axi_gpio_9`, `0x08` | Manual DAC amplitude code; zero provides an output mute. |
| `ol.intensity_servo_control`, `0x00` | Bit 0 must be **0** to pass the legacy input containing the photon/photodiode mux. Preserve other bits. |
| `ol.fast_servo_controller_0`, `0x10` | Original photodiode PI enable; independent of the new photon PI. |

`pi = ol.photon_counter_contr_0`:

| Offset | Format | Meaning |
|---|---|---|
| `0x10` | Signed 16-bit | `loop_en`: 0 disabled, nonzero enabled. |
| `0x18` | Unsigned 16-bit | Target **detected photons per bin**. Zero disables/resets the PI. |
| `0x20` | Signed 28-bit, 18 fractional bits | Kp, DAC codes/count. |
| `0x28` | Signed 28-bit, 18 fractional bits | Ki, DAC codes/count per bin update. |
| `0x30` | Signed 16-bit | Maximum DAC-code change per update; use 1–32767. |

There is no `AP_START` operation. `loop_en` can remain high between shots: the mux
supplies `shot_active` internally. While disabled or outside the selected window,
the PI drains counts, clears its integrator/previous output, and outputs zero.

The error is `measured_counts - target_counts`. With increasing light for increasing
DAC code, use **negative Kp and Ki**. Encode a gain as
`round(gain * 2**18) & 0x0FFFFFFF`, checking the signed 28-bit range first.
Output is limited to 0–32767 DAC codes. Slew zero freezes active output updates;
it is not an off command. The limiter is symmetric for upward/downward updates.

Rail anti-windup is implemented; **slew-limit anti-windup is not**. During acquisition
the integrator can run ahead of the delivered command. There is no integral preload
or automatic bumpless handover from the photodiode loop. The raw DAC rail is not a
calibrated optical-power limit.

Use bin lengths 1–65535. Zero is not disabled counting; it gives a 65536-clock bin.
The window reset value is only 100 clocks (0.407 us), so always program it.

| Interval | Fabric clocks |
|---|---:|
| Nearest 10 us count bin | 2458 (10.001628 us) |
| User's `246 * 10` count bin | 2460 (10.009766 us) |
| 13.05 ms photon window | 3,207,168 |
| 100 ms photon window | 24,576,000 |
| 200 ms photon window | 49,152,000 |
| 1 s photon window | 245,760,000 |

The 32-bit window register allows up to approximately 17.48 s.

## Bin-time scaling

For a fixed detected count-rate target, let `r = new_bin_cycles / old_bin_cycles`:

| Quantity | Scaling |
|---|---|
| Target counts/bin | Multiply by `r`, then round to an integer. |
| Kp | Divide by `r`. |
| Ki | **Leave unchanged.** |
| DAC slew/update | Multiply by `r`, then round/check limits. |

Counts already integrate rate over the bin: `error_counts ~= error_rate * bin_time`.
The integral increment `Ki * error_counts` therefore already includes elapsed time.
Multiplying Ki by bin time again would change the continuous-time integral gain.
These scalings preserve nominal gains and DAC slew per second, not measurement
delay, shot noise, or stability. Print the actual target rate after rounding.

Example: at 2460 clocks, 20 counts/bin means **1.99805 Mcps**, approximately
2 counts/us, not 5 Mcps. Doubling the bin changes a candidate `(Kp, Ki, slew)` of
`(-1, -0.01, 30)` to `(-0.5, -0.01, 60)` and the target to 40 counts/bin.
These candidate gains are not a measured stability guarantee.

Optical ramp matching needs a separate actuator calibration. The supplied shots'
initial 0-to-18 mW ramp in 3 ms corresponds to 0.060 mW per 10 us bin. Locally,
`slew_codes = floor(0.060 / (dP_mW/du_codes))`; for a whole operating range use its
largest `dP/du`. The candidate value 30 below is not a calibrated match to that
ramp. Under the local assumption `photon_rate proportional to sqrt(P)`, the count
gain is `dN/du = N/(2*P) * dP/du`. Atomic dynamics can change that gain during a
shot; the supplied constant-power records show a substantial decline in counts.

## PYNQ preparation and enabling

Use the already initialized matching `ol`; do not reprogram the FPGA per shot.
Run preparation with triggers stopped, the previous window finished, and no
intensity diagnostic DMA transfer active. One process should own these settings.

```python
import time

fabric_clock_hz = 245.76e6
pi = ol.photon_counter_contr_0
pc = ol.photon_counting

reference_bin_cycles = 2460
servo_bin_cycles = 2460
target_rate_cps = 2.0e6
shot_duration_s = 0.200  # Set to the experiment's intended photon-feedback window.
ratio = servo_bin_cycles / reference_bin_cycles
target_counts = round(target_rate_cps * servo_bin_cycles / fabric_clock_hz)
Kp, Ki = -1.0 / ratio, -0.01  # User's candidate settings; tune experimentally.
max_slew_codes = round(30 * ratio)
duration_cycles = round(shot_duration_s * fabric_clock_hz)

def gain_word(gain):
    raw = round(gain * 2**18)
    assert -(1 << 27) <= raw < (1 << 27)
    return raw & 0x0FFFFFFF

assert 1 <= servo_bin_cycles <= 65535
assert 1 <= target_counts <= 65535
assert 1 <= max_slew_codes <= 32767
assert 1 <= duration_cycles <= 0xFFFFFFFF
kp_word, ki_word = gain_word(Kp), gain_word(Ki)

# Hold the delivered command at zero while preparing.
ol.axi_gpio_9.write(0x08, 0)
ol.axi_gpio_9.write(0x00, 1)
pi.write(0x10, 0)
ol.intensity_control.write(0x00, 0)  # Stop diagnostic dither/capture only.

pc.axi_gpio_1.write(0x08, servo_bin_cycles)
pi.write(0x18, target_counts)
pi.write(0x20, kp_word)
pi.write(0x28, ki_word)
pi.write(0x30, max_slew_codes)
ol.axi_gpio_17.write(0x08, duration_cycles)
ol.axi_gpio_17.write(0x00, 1)
control = ol.intensity_servo_control.read(0x00)
ol.intensity_servo_control.write(0x00, control & ~1)
time.sleep(0.002)  # GPIO CDC/bin boundary and up to 1.07 ms dither ramp-down.

print('Bin [us]:', servo_bin_cycles / fabric_clock_hz * 1e6)
print('Target [counts/s]:', target_counts * fabric_clock_hz / servo_bin_cycles)
print('Window [s]:', duration_cycles / fabric_clock_hz)
print('Configured; DAC remains held at zero.')
```

After normal waveform/DMA preparation, with external triggers still stopped:

```python
pi.write(0x10, 1)              # Enable photon PI; does not generate a trigger.
ol.axi_gpio_9.write(0x00, 0)   # Release manual DAC override.
# Now permit the experimental L17 trigger. Photon output is zero before it.
```

The count target is fixed for the whole window. No existing waveform or histogram
arm command automatically programs this register or the photon-window duration.

## Stopping and switching back

**PI disable is not a controller-selection command:**

```python
pi.write(0x10, 0)  # Photon output becomes zero; mux selection is unchanged.
```

For an independent output mute, use manual DAC zero:

```python
ol.axi_gpio_9.write(0x08, 0)
ol.axi_gpio_9.write(0x00, 1)
pi.write(0x10, 0)
```

To restore the original streamer-driven photodiode loop, perform the following
between shots, after the old photon window has expired. Prepare the old PI's
known settings and the next complete waveform packet before releasing output:

```python
ol.axi_gpio_9.write(0x08, 0)
ol.axi_gpio_9.write(0x00, 1)
pi.write(0x10, 0)
ol.axi_gpio_11.write(0x00, 0)  # Streamer rather than manual photodiode setpoint.
control = ol.intensity_servo_control.read(0x00)
ol.intensity_servo_control.write(0x00, control & ~1)
ol.axi_gpio_17.write(0x00, 0)  # Select original photodiode PI.
# Ensure fast_servo_controller_0 is enabled with its known working settings.
# Release the manual override when the original path and next shot are ready:
# ol.axi_gpio_9.write(0x00, 0)
```

Switching does not restart a running streamer or transfer integrator state. A live
switch can jump the actuator command. `intensity_servo.enable()` selects the
calibrated controller downstream and bypasses both mux inputs; it is not the
enable function for the photon or original legacy photodiode PI.

## Histogram and diagnostic controls are independent

| IP / offset | Histogram setting |
|---|---|
| `ol.photon_counting.axi_gpio_0`, `0x00` | Number of histogram bins. |
| `ol.photon_counting.axi_gpio_0`, `0x08` | Histogram clocks per bin; separate from servo bin length. |
| `ol.photon_counting.axi_gpio_1`, `0x00` | Histogram arm bit; separate from servo-bin control at `0x08`. |
| `ol.photon_counting.axi_dma_3` | Histogram receive DMA; unsigned 32-bit counts. |

Prepare the histogram receive DMA before pulsing arm high then low, then deliver
N14. Allow the GPIO handshake time when pulsing arm. A high level can rearm after
completion; lowering it does not cancel an already latched pending arm. Arming a
histogram is neither necessary nor sufficient to enable photon feedback. Its
trigger and time origin are separate from the continuous servo count bins.

`ol.intensity_control` is the existing intensity diagnostic, not a PI enable:

- Offset `0x00` bit 0 enables the diagnostic dither; bit 1 arms finite capture.
- It defaults to zero. Enabled dither persists until cleared; capture stops after
  its programmed sample count. Clearing dither ramps it down in at most 1.07 ms.
- The FRA helper normally stops dither on exit. `intensity.capture()` does not
  enable dither, but preserves its previous enable state.
- Writing zero clears capture and dither requests without resetting the PI.
  Do not do this during a receive-DMA operation that is still awaiting samples.

The intensity capture's actuator channel records actual selected DAC command.
Photodiode error/reference fields remain photodiode/LUT quantities, not photon
error. Existing automatic intensity shot logging is triggered by streamer activity,
not `photon_active`; a photon window does not independently start that recorder.
Existing intensity FRA helpers are not a photon-loop FRA implementation.

## What the experimental server should record

Save the physical settings and actual programmed values with each shot:

- Controller selection; detected target rate and rounded target counts/bin.
- Servo bin cycles, fabric clock, window cycles, Kp/Ki and encoded register words,
  maximum DAC slew/update, and photon PI enable.
- Photodiode PI enable, manual/streamer setpoint selection, downstream calibrated
  controller selection, manual DAC override, and diagnostic dither state.
- Waveform identity and successful upload/completion; distinguish this from photon
  window completion. Record which hardware trigger drives each subsystem.
- Histogram bin duration, bin count, count data and separate trigger timing when used.
- Physical attenuation mode and calibration identifiers, preserving distinctions
  between optical mW, sensor/request codes, photon counts, and actuator DAC codes.

Existing intensity configuration helpers do not save all these new photon/GPIO17
settings; extend the experimental server's metadata explicitly. Do not infer them
from an old photodiode configuration snapshot or assume a new network endpoint is
implemented by this note. Avoid simultaneous notebook/server control of shared
registers or DMAs.

## Source references

- [Mux and trigger window](../TransportPhaseLockFF.srcs/sources_1/new/servo_mux.v)
- [Saved block design](../TransportPhaseLockFF.srcs/sources_1/bd/design_1/design_1.bd)
- [32-bit dwell streamer](../hls_sources/dwell_fcw_streamer/dwell_fcw_streamer_32_bit/dwell_fcw_streamer_32.cpp)
- [Intensity diagnostic helper](../python_scripts/intensity_calibration.py)
- [Histogram RTL](../TransportPhaseLockFF.srcs/sources_1/new/hist_counter.v)
- Photon PI HLS source on the development workstation:
  `/home/levlabcukomen/Desktop/VitisProjects/PhotonCountsIntensityServo/src/main.cpp`.
- [Earlier calibrated-intensity waveform handoff](blacs_intensity_servo_handoff.md):
  describes that separate calibrated mode; its linear-power-code semantics must
  not be silently substituted for the current legacy ADC-setpoint path.
