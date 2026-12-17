# Transverse pump and transport phase recorder

See the [control code handoff](control_code_handoff.md) for the power history GUI, phase capture sequence, shared-disk writer, timing budget and photon GUI settings.

Use a matched TransportPhaseLockFF bitstream and HWH containing `transport_phase_control` and photon HLS v2.0. Earlier `axi_dma_5` instances could be transmitters. This one is a receiver. No notebook cell here downloads an overlay.

## Migrating the pump controls

The normal PD loop uses the original photodiode HLS, the existing ADC input filter and one DAC output register. The linearized controller, its LUT writes, test-tone injection, FRA recorder and intensity shot recorder are gone. Remove initialization and teardown accesses to `intensity_control`, `intensity_limits`, `intensity_tone`, `intensity_counts`, `intensity_servo_*`, `intensity_dma` and `intensity_shot_*`. This includes writes of zero to disable those blocks. Keep the GPIO9 override, GPIO11 setpoint selection and ordinary DMA6 code. The separate DMA4 calibration and photon histogram paths remain. Use the updated [calibration helper](../python_scripts/intensity_phase_calibration.py) and [notebook](../python_scripts/intensity_phase_calibration.ipynb) if using DMA4.

| GPIO17 mode | Shot start on L17 | Pump regulation |
|---|---|---|
| 0 | Start DMA6 | PD follows the selected request. GPIO17 duration is ignored. |
| 1 | Start the photon window without reading DMA6 | Standalone photon PI drives the DAC and switches off at timeout. |
| 2 | Start DMA6 and the timeout | PD follows DMA6. A G13 rising edge during the active ramp enables photon correction. |
| 3 | Start DMA6 and the timeout | PD follows DMA6. A count crossing enables photon correction automatically. |

G13 is the additional `PMOD0_4_LS` input on J46. It has a separate synchronizer and rising-edge detector. The debouncer requires five consecutive fabric samples of the new level. Drive a defined low while idle and use pulses comfortably longer than 21 ns. A second L17 pulse does not engage the correction. G13 cannot start DMA6. N14 remains the independent histogram trigger and M17 remains the transport trigger.

| Control | Meaning |
|---|---|
| GPIO17 +0 bits 1–0 | Mode above |
| Bit 2 | Mode 3 only. Compare a nonoverlapping sum of 16 complete bins when set, a single bin otherwise. |
| Bits 15–3 | Maximum absolute trim in PD request codes, 0–8191. Zero replays the nominal ramp. |
| Bits 31–16 | Strict threshold in detected counts per qualification group. 24 means at least 25 counts. |
| GPIO17 +8 | Duration in 245.76 MHz clocks starting at L17, including time before photon engagement |
| GPIO9 +8, +0 | Manual DAC value, enable. Program zero first and then enable for a zero hold. |
| GPIO11 +8, +0 | Manual PD request, enable. Select DMA6 with enable zero for modes 2 and 3. |

GPIO17's mode word latches on shot start. Program it and the duration between shots. Allow GPIO clock crossings to settle before issuing triggers. GPIO9 remains a live override. Its synchronized update takes longer than the old asynchronous select. Use a settled override during setup. Keep the PD loop enabled throughout modes 0, 2 and 3. PD control offsets +0x10/+0x18/+0x20/+0x28/+0x30 are enable, signed ADC bias, signed DAC bias, signed Kp and Ki. The morning values were 1, −4, 0, −0.25, −0.020000457763671875. These are runtime settings.

The photon control offsets are unchanged at +0x10/+0x18/+0x20/+0x28/+0x30 for enable, target counts per bin, Kp, Ki and slew. Gains use signed 28-bit words with 18 fractional bits. In mode 1 the output units are DAC codes. In modes 2 and 3 use PD request codes per count for Kp, PD request codes per count per update for Ki, and PD request codes per update for slew. Recalibrate these gains. The error is measured minus target, so increasing emission with increasing request calls for negative gains. The photon bin duration is programmed on `ol.photon_counting.axi_gpio_1` at +8 in fabric clocks.

```python
# Configure between shots with the pump already held at zero.
# Choose the correction cap from the experimentally allowed power range.
def pump_config(mode, cap=0, threshold=0, sum16=False):
    assert mode in range(4) and 0 <= cap <= 8191 and 0 <= threshold <= 65535
    return mode | (int(bool(sum16)) << 2) | (cap << 3) | (threshold << 16)

ol.axi_gpio_11.write(0, 0)  # use the DMA request
ol.axi_gpio_17.write(8, round(0.020 * 245_760_000))  # example 20 ms window
ol.axi_gpio_17.write(0, pump_config(2, cap=0))      # first check feedforward
```

For a normal shot use `pump_config(0)`. For an initial trim test choose a small, experimentally permitted `cap`, set the photon PI registers, enable the photon core and release the manual hold before L17. For example `pump_config(3, cap=4, threshold=24, sum16=True)` admits up to ±4 PD request codes after at least 25 photons in one complete group of 16 bins. With 1,230-clock bins a group spans 80.08 µs. Each subsequent regulation bin spans 5.005 µs. Grouping applies only to the engagement decision. A first threshold crossing can be caused by shot noise.

Queue a complete DMA6 packet in modes 0, 2 and 3 before L17. Each 32-bit word retains the existing upper 16-bit ADC request and lower 16-bit dwell. Leave optional shot recording off in `tp_intensity_rfsoc_buffer.py` and send `adc_counts` units. In nested operation the packet must be active and the window open. If either ends the PD request is forced to zero. The timer does not cancel DMA6. Let the packet and timer both finish before starting another. A nominal request of zero or an invalid signed request forces zero even with positive trim. The trim may oppose a gradual release until the nominal request reaches zero. With photon feedback disabled or the qualification threshold never reached the ramp still plays. Use GPIO9 for a separate hard zero command.

The first potentially partial bin is discarded. Mode 3 also discards the qualifying group, then latches engagement for the active positive ramp. The first complete control bin seeds the prior error without a step. Further updates use incremental PI and retain fractional trim. Each update limits the change, blocks steps deeper into PD DAC saturation and limits the stored correction against the cap and available setpoint range. The slew constrains the correction, not the programmed ramp. The numerical PD ceiling of 32767 is not an optical power calibration.

With error $e_k$ in counts, the requested increment in PD codes is

$$
\Delta u_k = K_p(e_k-e_{k-1}) + K_i e_k.
$$

The stored state is the bounded correction with 18 fractional bits. Integration starts at engagement. No state builds up while the ramp is approaching the threshold. Reaching the cap limits how much an inaccurate feedforward schedule can be corrected.

## Measuring the transport residual

Copy [transport_phase_capture.py](../python_scripts/transport_phase_capture.py) to the notebook import path. Queue DMA7 as usual. Keep the transport line quiet and the transport arm low during setup. The recording trigger is the accepted DMA7 start, so a disarmed M17 edge cannot start a record. The phase recorder cannot start or stall the ramp. Turn off error injection to measure the intrinsic residual.

For the first comparison, leave GPIO0 channel 2 at zero. It now has two independent bits. Bit 1 feeds the active internal DMA7 offset forward to the actuator with the configured sign convention, and bit 0 adds the direct phase P path to the frequency PI. GPIO14 channel 1 packs a signed 16-bit phase gain and a left shift in bits 20–16. GPIO14 channel 2 remains transport ARM. GPIO16 channel 2 remains ramp DONE. These settings are separate from the phase recorder.

```python
import transport_phase_capture as cap

shot = cap.arm(ol, duration_s=0.190)
# Arm DMA7 in its usual cell and run the physical sequence.
# Use this after the trigger or allow enough timeout for the wait.
phase_rad = cap.collect(ol, shot, timeout_s=10)
frequency_hz, psd_rad2_per_hz, rms_rad = cap.phase_psd(phase_rad)
print(f"Residual phase RMS about the mean = {rms_rad:.5g} rad")
```

For an omitted trigger call `cap.cancel(ol, shot)` before rearming. During a running capture cancellation marks the packet invalid and lets it drain. Use a single owner of this receiver. If the independent transport ARM was already high before setup, disarm and rearm it according to the normal DMA7 procedure.

The PI input is signed, approximately twice reference phase minus beat phase in the selected I/Q orientation. Its hardware unwrap setting and any error injection are included. The tap does not remove the scheduled trajectory in software. It records the residual after the FPGA phase comparison. Ensure the phase reference and actuator feedforward are configured as intended for the measurement. Disable the new direct phase gain when testing frequency-only control.

The streaming recorder sums eight signed lanes, applies a third-order CIC with decimation 32 and sends signed int32 words at 7.68 MS/s. Multiply by 2π/2²² to get radians. The centre of the first averaging window is about 191 ns after accepted start at this tap. The final averaging window extends slightly beyond the nominal duration. A 190 ms record uses 1,459,200 words or 5.57 MiB. Nyquist is 3.84 MHz, with about 0.18 dB filter droop at 500 kHz. Use the low-frequency passband for quantitative comparisons. This is an in-loop phase measurement, including detector noise. A phase wrap before averaging cannot be recovered by unwrapping decimated samples.

The helper removes only the record mean and reports the one-sided periodogram in rad²/Hz and integrated RMS in radians. Frequency spacing is about 5.26 Hz over 190 ms. Compare repeatable ramp errors in the time series and average the PSDs of multiple records for a less variable spectrum. To compare different times during transport, pass slices to `phase_psd`.

The recorder control word at `transport_phase_control` +0 holds arm in bit 0 and sample count in bits 31–8. Write zero then arm. At +8, bits 0, 1 and 2 indicate waiting, running and final word accepted by the FIFO. Bits 3, 4 and 5 flag overflow, interruption and invalid length. Bits 31–8 count queued samples. Wait for DMA completion, check byte count and reject flagged records. DMA5 is S2MM only. The 24-bit length and 26-bit DMA byte counter allow up to 16,777,215 words, subject to contiguous memory availability.
