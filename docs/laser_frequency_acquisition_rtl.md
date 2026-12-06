# Frequency acquisition for the external mixer/FALC lock — ABI B0

The FPGA now supplies **frequency acquisition**, while the external mixer and
FALC supply fast phase feedback. Both laser channels use this implementation:
ADC224/3 → DAC229/1 and ADC225/1 → DAC229/3. The oldest transport 2:1 phase lock,
intensity servo, photon controller, PDH tones, converter settings and their
existing addresses are outside this change.

Use `python_scripts/laser_frequency_acquisition.py` and the accompanying
notebook. Old `laser_pll`, R7 and tracking-stage notebooks are incompatible:
register names retained in the block design now carry different quantities.
The firmware identifier in `pll_acquisition_status` channel 2 is **0xB0**.

## Physical signal and its zero

For complex baseband phase φ, each valid fabric sample gives

```
d[n] = wrap_to_signed_18_bits(phi[n-1] - phi[n])
f_error = (245.76 MHz / 262144) * sum(d[n], N samples) / N
        = f_reference - f_beat
```

Take the differences at 245.76 MS/s **before** decimating. A single increment
has an ambiguity boundary at ±122.88 MHz; the existing DDC/FIR has the narrower
approximately ±100 MHz tested useful band. A longer integration window does
not shrink that increment ambiguity range. Low signal amplitude, multiple
competing tones or increments beyond the ambiguity boundary still invalidate
the interpretation as the physical beat frequency.

An arbitrary constant phase gives exactly zero arithmetic error. There is no
wrapped phase term, phase memory, learned DC offset, or phase-dependent lock
point. With the scan centered and a completed handoff, the frequency-error
zero is the programmed NCO frequency. The NCO resolution is approximately
6.985 µHz, relative to the actual converter clock. Finite input noise, CORDIC
quantization and residual mixer images produce fluctuations, not an intended
frequency offset. Analog DAC/D2S/controller voltage offsets must still be
measured; zero digital code is not a guarantee of exactly zero analog volts.

FFT bin centers are 1.92 MHz apart and cannot define this precise zero. Mode 1
therefore selects the fine detector within 60 MHz and reverts to FFT beyond
80 MHz. Mode 6 uses the same hysteresis. At a transition the temporary output
offset is removed gradually and eventually becomes exactly zero. Mode 2 forces
the fine detector, with no dwell, winding-count or small-excursion gate.

The helper uses the signed alias corresponding to the physical RF frequency.
For 1.16608 GHz it programs −800 MHz; for 3.5 GHz, −432.16 MHz. Coarse FFT signs
are mirrored consistently. This differs from the older manual recipe that
used a positive alias and inverted the feedback polarity. Verify the physical
actuator polarity when first using B0.

Real ADC sampling does not identify the physical Nyquist zone. For example,
800 MHz and 1.16608 GHz produce the same sampled real tone at this sample rate.
Coarse acquisition assumes the selected physical image; it cannot distinguish
those two inputs. Keep the expected beat/scan within that image, or exclude
the other RF band externally. This ambiguity is separate from the accurate
frequency zero inside the selected band.

## Modules and pipeline

| Module | Work done on each clock/update |
|---|---|
| `laser_pll_mixer.sv` | Existing eight-lane coherent NCO/mixer; unchanged. Reference commits remain atomic and phase continuous. |
| `laser_pll_fir.sv` | Existing I/Q filtering/decimation; unchanged. |
| `laser_pll_cordic.sv` | Existing phase extraction; unchanged. A post-mixer amplitude threshold qualifies samples. |
| `laser_pll_frequency.sv` | Register phase; form one wrapped increment; accumulate N increments; register the completed sum; magnitude, symmetric rounding, shift and signed-result stages. Validity gaps discard the partial block and re-prime the previous phase. No subtraction across gaps. |
| `laser_pll_frequency_scale.sv` | Multiply signed frequency code by unsigned 24-bit mantissa; magnitude/sign; rounding; shift and saturate to signed DAC code. Four-clock pipeline, no division hardware. |
| `laser_pll_output_gain.sv` | Move a 16-bit gain toward its target, one count per programmed interval; multiply error; symmetric rounding. Exact unity is special-cased. Direct-voltage modes bypass this gain. |
| `laser_pll_scan.sv` | Every 256 clocks, advance a normalized triangle; reflect at the endpoints or move toward center; multiply by range and register the output. Hold retains position. An invalid scan configuration holds the last offset and discards pending updates. |
| `laser_pll_direct_frequency.sv` | Every 256 clocks, multiply valid frequency error by integral gain; limit the increment; add to fractional state; clamp to voltage limits. Retain 32 fractional bits per DAC code. Missing frequency data holds voltage. |
| `laser_pll_acquisition.sv` | Form signed FFT and fine frequency errors, add scan offset, select the requested mode, and coordinate direct-controller initialization and voltage hold. Separate frequency/voltage scan domains prevent reinterpreting saved scan units. |
| `laser_pll_handoff.sv` | Preserve command at mode/source changes; remove temporary offset one DAC code per programmed interval. External-error data loss ramps toward zero and data recovery also ramps. DAC backpressure stops handoff progress. |
| `laser_pll_iir.sv` | Existing optional output lead/lag; unchanged. The helper can configure a unity-DC-gain low-pass. Direct modes bypass it. |
| `laser_pll_dac.v` | Existing single independent command per fabric clock, replicated into the RFDC stream; unchanged. |
| `laser_pll.sv`, `laser_pll_wrapper.v` | Connect these blocks and preserve the existing block-design interface/address layout, with seven new GPIO words. Status includes the current stream DAC code. |

Old `laser_pll_error`, `laser_pll_unwrap`, `laser_pll_phase_scale` and
`laser_pll_tracking` are no longer instantiated or active synthesis sources.
Their source files remain for history. The wrapper's `STAGE3_RANGE_SHIFT`
parameter remains solely so the saved BD parameter does not break; it has no
behavior in B0.

### Frequency averaging is a deliberate slow-path delay

`N = 2**averaging_log2`, from 1 through 65536. At N=1024:

- Window: 4.1667 µs; estimate update rate: 240 kHz.
- Numerical frequency step: 0.915527 Hz. Stored frequency unit: 0.457764 Hz.
- Moving-average aperture delay: about 2.083 µs.
- Holding each estimate for a complete window adds approximately another
  2.083 µs of small-signal delay at frequencies well below 240 kHz.
- Budget approximately **4.17 µs plus the front-end/arithmetic/DAC delays** for
  the low-frequency response of this acquisition path. It is not a 90 ns fast
  phase detector. At 10 kHz the averaging/hold alone contributes about 15° lag.

N=256 gives a 1.0417 µs window and 960 kHz updates, at the cost of higher
frequency noise and 3.6621 Hz arithmetic steps. N=65536 gives 266.667 µs windows
and 3.75 kHz updates. Configure averaging while muted.

Slope is independent of averaging. A ±5 MHz full-scale frequency range maps
approximately to ±32767 DAC codes: 152.6 Hz per DAC code, or 0.2 V/MHz for a
measured 2 Vpp output. Narrower ranges improve voltage sensitivity while
reducing headroom. The ADC frequency-estimator granularity is not the final
DAC resolution or a measured instrument noise floor.
The quoted code step refers to the 16-bit fabric command; it does not imply
16 effective bits of analog voltage resolution at the physical converter.
Rounding means that zero DAC code occupies a small interval, rather than a
unique frequency: at this slope and unity output gain its half-width is about
76 Hz. That interval is centered on the reference; it is not an FFT-bin or
phase-dependent offset. Reducing the overall output gain widens this voltage
deadband. Narrowing the configured frequency half-span improves it.

## Modes and handoff

| Mode | Output |
|---|---|
| 0 neutral | Zero error contribution, reached through the mode handoff |
| 1 coarse | FFT acquisition far from reference; fine frequency near reference |
| 2 frequency | Fine frequency only; no static phase contribution |
| 3 | Removed |
| 4 voltage scan | Bounded triangle around the configured DAC bias |
| 5 DC | Literal signed DAC test code; not subject to direct-controller limits |
| 6 integrator | Slow frequency integral controller for a direct actuator input |
| 7 hold | Hold the most recent DAC stream command sampled when hold is requested |

Mode changes, source changes, invalid-data transitions and recovery use a
temporary offset, decayed at one code every `2**transition_interval_log2` fabric
clocks. Once the offset is gone, it cannot shift the frequency zero. The default
interval 4 removes a worst-case full-span offset in about 4.267 ms. This is a
handoff ramp, not a slew limiter on every normal frequency-error fluctuation.

Hold has a few clocks of command/control latency, plus the fixed RFDC/analog
latency. It is not an asynchronous sample-and-hold. The controller is seeded
from the current DAC stream command on entry from another direct mode; entry
from a frequency/neutral mode uses the explicitly configured bias. Global
**disable commands zero and resets acquisition state**; it is not voltage hold.

Enabling the optional IIR then switching live to a bypassed direct mode would
change the voltage. Both helper and RTL reject that transition. Configure the
filter in bypass while muted before using any direct mode. Direct scan →
integrator → hold transitions all use the same bypass path. Scan/integrator
limits also clamp the final handoff sum, so a slowly decaying offset cannot
exceed the bounds. If entry starts outside a newly selected range, clamping to
the boundary necessarily takes priority over voltage continuity.

## Two physically different scans

For the present Matisse **error input**, the FPGA adds a triangle offset to
`f_reference − f_beat`. The physical frequency target moves, but the DDC/NCO
stays centered. Stopping the scan returns its offset to zero at the programmed
scan velocity. Holding the scan retains its current offset, which may be
nonzero; this is not the final lock frequency unless the analog LO also moves.
Do not interpret holding a nonzero external error as holding the piezo: the
Matisse's internal integrator can continue moving it.

For a confirmed **direct actuator voltage input**, mode 4 outputs the bounded
voltage scan. Its slew is `4 * half_range_codes * frequency_hz` codes/s. Mode 6
instead integrates scaled, polarity-corrected frequency error:

```
u[k+1] = clamp(u[k] + clamp(Ki * error_codes, -max_step, +max_step), low, high)
```

Updates occur at 960 kHz; Ki is unsigned Q0.32 per update and max_step is
unsigned Q16 DAC codes per update. Error polarity is set before this integral.
The slew register applies to this integral controller; the scan velocity is
set by its own range/rate. A saturated integral state does not accumulate
additional hidden windup. Signal loss freezes voltage; the external-error
modes instead ramp to zero contribution.

The FPGA does not receive an independent analog phase-lock indication. A zero
frequency estimate does not prove phase lock. Use the mixer/FALC observations
to decide when to stop scanning, transfer slow control, and fade the FPGA
frequency-error gain. Direct actuator mode is a separate wiring option, not a
replacement for the current Matisse-error connection without checking its
transfer function and allowable control voltage.

## New GPIOs; existing peripheral addresses unchanged

| Peripheral | Address | Channel 1 | Channel 2 |
|---|---:|---|---|
| pll_scan | 0xA0500000 | Scan range | Scan rate |
| pll_sweep | 0xA0510000 | Enable/hold/return-center flags | Output gain and ramp interval |
| pll_direct | 0xA0520000 | Direct integral gain | Signed low/high DAC limits |
| pll2_scan | 0xA0530000 | Same for second laser channel | Same |
| pll2_sweep | 0xA0540000 | Same | Same |
| pll2_direct | 0xA0550000 | Same | Same |

Direct slew uses the previously unused channel 2 of the existing
`pll_iir_pole`/`pll2_iir_pole` GPIO. All new controls use the existing 245.76 MHz
clock/reset. The helper handles word packing; its docstrings specify units.

## Why this discriminator

Successive complex-sample phase change is the standard quadrature frequency
measurement; see [GNU Radio's implementation](https://github.com/gnuradio/gnuradio/blob/main/gr-analog/lib/quadrature_demod_cf_impl.cc).
Here the existing CORDIC already supplies phase, so subtracting its consecutive
outputs avoids another complex multiplier/CORDIC. The sign is chosen for
reference minus beat. No signal-amplitude division is needed.

Separate frequency acquisition and fast phase locking have experimental
precedent. [Wang et al., Applied Sciences 7, 1032 (2017)](https://www.mdpi.com/2076-3417/7/10/1032)
use a frequency-acquisition loop alongside a phase loop and discuss smoothing
acquisition corrections to avoid disturbing phase lock. Their direct PZT
voltage-hold topology is distinct from the user's currently integrating error
input. That distinction motivates separate error/fade and voltage/hold modes
here; their numerical gains and capture times are not predictions for this
apparatus.

## Verification and build

Run the dedicated `tests/test_laser_pll_frequency*.py`,
`tests/test_laser_pll_acquisition_blocks.py`, and
`tests/test_laser_frequency_acquisition.py` tests. These exercise signed
frequency, phase-wrap arithmetic, static-phase zero, mode transitions, invalid
samples, saturation, scans, direct integral state, and host register packing.
They are RTL/host simulations, not hardware measurements.

An additional real-tone RTL test drives the actual mixer, FIR, CORDIC and
frequency estimator with a noiseless, 14-bit-quantized ADC cosine. Across 24
cases at +800 MHz and the −800 MHz image of 1.16608 GHz, all exact-reference
cases give zero mean error over 200 µs, including different initial phases and
input amplitudes. ±100 Hz offsets recover within 0.155 Hz of their expected
mean. Finite FIR/LUT/ADC/CORDIC effects still produce deterministic ripple:
the largest zero-offset case has 9.06 Hz RMS between estimates. This is an
ideal-input check of the digital zero, not a measured analog noise floor.
Reproducible stimulus, results and assumptions are in the build directory's
`reports/real_tone_frequency_*` files.

`scripts/build_frequency_acquisition.tcl` validates and saves the current BD,
regenerates only the required products, synthesizes and routes the complete
project, and requires setup/hold/pulse-width timing and DRC checks before
exporting `.bit`/`.hwh` to `build/FREQUENCY_ACQUISITION/`. It compares protected
source hashes, existing addresses, converter settings and unrelated BD nets
against a pre-edit snapshot. The user's overlay shell monitor remains
responsible for the `pynq_overlays` directories. Build results will be recorded
in that build directory after completion.
