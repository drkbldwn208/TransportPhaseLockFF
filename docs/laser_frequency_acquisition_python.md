# B0 frequency-acquisition software

Use `python_scripts/laser_frequency_acquisition.py` and
`python_scripts/laser_frequency_acquisition.ipynb` with the **matching B0 bit and
HWH**. The former phase-acquisition helper is incompatible. The standalone
helper does not import or modify `laser_pll.py`.

The physical goal is to bring the beat into the capture range of the external
mixer/FALC phase loop and then reduce the FPGA contribution. Frequency-error
modes have no wrapped-phase DC term, unwrapped phase memory, or learned phase
offset. With the scan centered and mode/source handoff settled, their zero is
the programmed reference frequency. During a handoff, a temporary decaying
offset preserves command continuity. Analog output offsets and offsets at the Matisse input remain
separate calibration issues.

## Channels and reference frequencies

```python
import laser_frequency_acquisition as acquisition
target = acquisition.channel(ol, 0)  # ADC224/3 -> DAC229/1
# target = acquisition.channel(ol, 1)  # ADC225/1 -> DAC229/3
```

Both loops have the same API. The `ol` object remains the original PYNQ Overlay.
Import `xrfdc` before constructing Overlay, and preserve the normal RF reference
clock initialization. Attaching to an already loaded matching image with
`Overlay(bitfile, download=False)` does not program the FPGA.

Pass **physical RF frequencies**. The helper converts these into signed aliases
and sets the selected ADC's odd/even Nyquist setting:

| Physical RF | Signed digital alias | Nyquist parity |
|---|---:|---|
| 800 MHz | +800 MHz | odd |
| 1.16608 GHz | −800 MHz | even |
| 3.5 GHz | −432.16 MHz | even |

The ADC sample rate is 1.96608 GS/s. The helper does not change tile clocks,
sample rates, the separate mixer LO on DAC229/0, or unrelated channels. Exact
DC/Nyquist folding boundaries are rejected. A physical input must still lie
within the analog input bandwidth and usable digital filter passband.
The real ADC cannot distinguish physical alias images: 800 MHz and 1.16608 GHz
have the same sampled spectrum here. The selected physical band must be known
from the experiment; a coarse scan crossing a Nyquist folding boundary is not
an unambiguous frequency measurement.

To match the existing RFDC mixer LO on DAC229/0, use its actual frequency
readback as the physical reference, provided that channel is generating the
intended single LO tone:

```python
reference_hz = abs(ol.usp_rf_data_converter_0.dac_tiles[1].blocks[0]
                   .MixerSettings['Freq']) * 1e6
```

This reads the LO without changing it. The ADC reference then rounds to its
own 48-bit frequency grid; any grid mismatch is microscopic compared with the
frequency estimator/DAC resolution. Absolute frequency still follows the
actual common clock reference. A nonzero held scan offset deliberately moves
the frequency zero away from this central reference.

`configure()` sets the selected error DAC to DC C2R mixing and resets its NCO
phase. It also restores that DAC's QMC gain to **unity**, to undo acquisition
attenuation left by older notebooks. It leaves output muted and the output IIR
bypassed. It refuses configuration while enabled. The returned settings contain
actual quantized values.

## Modes

| Name | Code | Meaning |
|---|---:|---|
| `neutral` | 0 | Zero frequency-error contribution |
| `coarse` | 1 | Wide FFT acquisition; automatically use fine estimate within 60 MHz and return to FFT above 80 MHz |
| `frequency` | 2 | Fine frequency error only |
| — | 3 | Removed; rejected by helper |
| `voltage_scan` | 4 | Bounded direct actuator voltage scan; this is not the old stage-4 phase-gain mode |
| `dc` | 5 | Literal signed DAC command |
| `integrator` | 6 | Bounded slow frequency integrator for a direct actuator input; coarse/fine estimator selection as above |
| `hold` | 7 | Hold complete direct actuator command |

Mode transitions use the hardware command handoff. `transitioning` and `pending`
report its progress; they do not establish optical phase lock. `fine_valid`
means a usable frequency measurement, not an acceptable capture excursion.
There is no phase-winding gate.

The FFT bin width is 1.92 MHz, so using its bin center as the final zero would
allow a large frequency offset. Automatic fine estimation in mode 1 avoids
that problem near the lock point. `coarse_used` reports which estimator is in
use. Mode 2 forces fine estimation and is useful for explicitly keeping the
slow error smooth near capture.

## Sensitivity, smoothing, and numerical resolution

```python
acquisition.enable(target, False)
acquisition.configure(target, reference_frequency_hz=1.16608e9,
                      full_scale_error_hz=5e6, averaging_log2=10,
                      invert=True, mode='frequency')
acquisition.enable(target)
```

`full_scale_error_hz` is the **half-span**: ±5 MHz gives approximately ±32767
DAC codes. For an actual 2 Vpp output span, this is 0.2 V/MHz. Gain and inversion
are independent of the digital alias sign. Choose inversion by the measured
physical feedback direction.

The earlier 1.16608 GHz setup used a positive 800 MHz image with
`invert=False`. Selecting the physical RF frequency now uses the **negative**
800 MHz image; preserving that earlier correction direction generally requires
`invert=True`. The notebook's channel-0 example does this explicitly. The
generic helper default remains `False` (reference minus beat); confirm the
actuator direction at reduced gain after changing alias conventions.

Frequency error is formed from consecutive wrapped phase increments, then
averaged. Averaging before taking the phase difference would severely reduce
the unambiguous frequency range; this design avoids that operation. The
averaging window has `2**averaging_log2` samples at 245.76 MS/s, with exponent
0–16. At the default 10 it is 4.1667 µs and estimates update at 240 kHz. The
analog signal chain and the phase increment's alias condition still constrain
the actual usable capture band.

Numerical resolutions are distinct from measured noise floors:

- NCO programming resolution: 1.96608 GHz / 2⁴⁸ ≈ 6.985 µHz.
- Frequency-state unit: 1.96608 GHz / 2³² = 0.457763671875 Hz.
- The default 1024-sample average has roughly 0.9155 Hz quantization increments;
  longer windows round to the frequency-state unit.
- At ±5 MHz half-span, the 16-bit DAC **command** gives approximately 152.6 Hz per code.
  Narrower sensitivity ranges reduce this number but also reduce headroom.
- The sensitivity coefficient uses a 24-bit mantissa and signed exponent. It
  does not insert a phase offset or round the frequency zero to an FFT bin.

At the default slope and unity output gain, rounding to DAC codes gives a
zero-code interval of approximately ±76 Hz around the reference. Thus the
zero is centered correctly, but the analog error output cannot uniquely
resolve every sub-hertz offset. Narrowing the configured frequency half-span
improves this; fading output gain widens the interval. The external mixer
phase lock still establishes the final phase/frequency relation.
These are fabric-command quantization figures, not a claim of 16 effective
analog converter bits. RFDC processing, the physical converter and the analog
output stage determine the actual voltage resolution and noise.

The helper changes sensitivity and averaging only while muted. For a live
handoff, `set_output_gain()` ramps the frequency-error contribution in hardware:

```python
acquisition.set_output_gain(target, 0.2, ramp_time_s=5.0)
```

The requested time refers to a full 0→1 gain change; partial changes take
proportionally less time. The helper returns the quantized full-span duration.
One gain unit changes every `2**interval` fabric clocks. Direct actuator modes
bypass this fade to preserve their bias.

Gain is applied after discriminator clipping. Reducing it lowers both slope
and maximum voltage; it does not extend the frequency at which clipping starts.
Choose the frequency half-span while muted to set that input range.

## Scan for the present Matisse error input

```python
# Configure while muted, then enable as in the notebook.
acquisition.configure_scan(target, half_range_hz=1e6, frequency_hz=1.0)
acquisition.start_scan(target)
# At capture:
acquisition.stop_scan(target)  # Return frequency offset smoothly to zero.
```

This moves the discriminator's frequency target while keeping the DDC fixed.
It does not reset NCO phase. A ±1 MHz triangle at 1 Hz has a 4 MHz/s slope. The
actual beat trajectory depends on the external piezo controller; this is not a
guaranteed physical piezo scan rate. Hardware scan updates occur at 960 kHz,
and the frequency control word has 0.000223517 Hz resolution.

`hold_scan()` freezes the current scan offset. It might not be zero, so it is
not the final target if the analog mixer LO remains at the central frequency.
Default frequency-scan stop returns to center at the programmed scan velocity.
Changing scan range/rate requires mute; starting, holding and stopping do not.
Muting resets the scanner and frequency estimator. A new enable therefore
starts a fresh scan from zero; use hold while still enabled to preserve a
running scan position. `clear_faults()` is also restricted to muted operation
because it clears acquisition state as well as sticky diagnostics.

An internal Matisse integrator changes the handoff logic: holding a nonzero
external error does not freeze the piezo. Use the MON compensation path with
verified polarity while reducing the FPGA contribution. No automatic
capture/phase-lock detector is supplied; the operator observes the mixer,
FALC MON and coherent beat spectrum before selecting a handoff.

## Direct input option

Only use these modes after confirming an actual direct piezo voltage/bias
input and measuring its allowed voltage range. They are not for the presently
integrating Matisse error input.

`configure_direct()` programs a signed lower/upper DAC-code bound, initial bias,
integrator command slew in DAC codes/s, and slow integral rate in /s. Digital limits are
not a calibration of volts at the physical input. The scan center is the
programmed bias. Entering integration from a direct mode starts from the
present command; entering from neutral starts from the configured bias.
The voltage scan's velocity is instead `4 * half_range_codes * frequency_hz`
DAC codes/s; `configure_scan()` returns this as `sweep_slope_per_s`. The integral
slew cap does not limit voltage scans. Literal `dc` mode bypasses the bounds,
and is intended for diagnostics rather than protected actuator control.

The update law is approximately

\[
u_{n+1}=\operatorname{bound}\{u_n+
\operatorname{slew}[k_I e_{\mathrm{codes}}\Delta t]\},
\qquad \Delta t=1/(960\,000\mathrm{\ s^{-1}}).
\]

Here the signed frequency slope has already converted frequency error to DAC
codes. At ±5 MHz half-span, 100 kHz error is about 655 codes. An integral rate
of 0.2/s therefore requests about 131 codes/s, before slew limiting. This is a
cautious example, not a plant-specific stable-gain guarantee.

Direct-voltage scan disable defaults to hold, while explicit return-to-center
is available. `select_mode(target, 'hold')` holds the complete command. Signal
loss holds the direct integrator's state; an independent voltage scan continues
until explicitly stopped. A frequency-error mode instead
returns toward zero so an external integrator does not accumulate stale error.
The optional output IIR is bypassed in all direct modes. **Global disable
commands zero, not hold**, even in a direct mode.
The helper and hardware block entry into a direct/DC mode while the IIR is
selected: deselect it while muted first, because bypassing an active filter can
step its output. Ordinary direct scan → hold → integrator transitions all stay
on the bypass path.

## Optional output filter

`configure_lowpass(target, cutoff_hz=...)` programs the retained first-order
output IIR while muted and bypassed. `enable_iir()` selects it while muted.
The helper returns actual quantized coefficients, cutoff and DC gain. The
filter is evaluated at 122.88 MS/s. The existing frequency average may be
sufficient; an extra pole consumes slow-loop phase margin. It is automatically
bypassed in direct modes to keep holding behavior unambiguous.

`frequency_error_hz` reports raw central-reference minus beat frequency.
`effective_frequency_error_hz` includes a frequency-scan offset when applicable.
`output_code` reports the last DAC payload before the RFDC, including the
optional IIR, but cannot report analog QMC/D2S offsets or actual measured volts.

## Register summary for maintainers

AXI GPIO channel 1 is offset 0; channel 2 is offset 8. The second loop uses
the same names prefixed `pll2_`.

| GPIO | Channel 1 | Channel 2 |
|---|---|---|
| `pll_frequency` | FCW low 32 bits | FCW high 16; commit toggle bit16; restart bit17 |
| `pll_control` | enable bit0, invert bit2, clear bit3, amplitude threshold bits31:16 | sensitivity mantissa bits23:0, signed exponent bits31:24 |
| `pll_tracking` | averaging exponent bits4:0 | signed live scan offset: frequency units or direct DAC Q16 |
| `pll_acquisition` | mode bits3:0, handoff interval bits8:4, FFT minimum bits31:16 | signed DC/initial direct-bias code bits15:0 |
| `pll_scan` | nonnegative scan half-range in frequency units or DAC Q16 | triangle frequency FCW at 960 kHz |
| `pll_sweep` | enable bit0, hold bit1, return-center bit2 | gain target bits15:0 (65535=unity), gain interval bits20:16 |
| `pll_direct` | unsigned Q0.32 integral coefficient per slow update | lower signed16 in low half; upper signed16 in high half |
| `pll_iir_pole` | existing IIR feedback coefficient | direct slew in unsigned DAC Q16 per slow update |
| `pll_status` | existing valid/saturation/stall/FCW-ack diagnostics | signed32 frequency error in 0.457763671875 Hz units |
| `pll_acquisition_status` | mode bits3:0; transition4, pending5, finevalid6, FFTvalid7, outputvalid8, invalid9, clipped10, scanmoving11, gainramping12, coarseused13; signed DAC code bits31:16 | FFT diagnostics; ABI B0 in bits31:24 |

Mode/source handoff removes its temporary offset by one code per
`2**transition_interval_log2` fabric clocks. The live target may still vary;
this does not slew-limit every frequency-error fluctuation. Gain ramping is a
separate gain-unit counter. `select_mode(..., wait=True)` waits for status; a timeout restores the
previous requested mode. All status reads are live, not an atomic snapshot.

## Verification scope

`tests/test_laser_frequency_acquisition.py` verifies physical/signed alias
conversion, FCW commit order, frequency/DAC units, quantized gains, direct
limits/slew, mode packing, matching firmware checks, and muted reconfiguration.
The tests use mock GPIOs; they do not substitute for RTL simulation, routed
timing, or measured hardware validation. Notebook code cells are syntax-checked
without contacting hardware.
