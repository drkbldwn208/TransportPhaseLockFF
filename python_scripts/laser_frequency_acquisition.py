"""B0 frequency acquisition controls; no optical phase-lock claim is implied.

ADC224/3 -> DAC229/1 is channel 0; ADC225/1 -> DAC229/3 is channel 1.
The analog mixer/FALC performs phase locking. This FPGA supplies frequency
error or, when wired to a direct actuator input, a bounded voltage controller.
Use only the matching B0 bitstream and HWH. Frequencies passed here are
physical RF frequencies, including above-Nyquist operation.
"""
import math
import time
from types import SimpleNamespace

FPGA_VERSION = 0xB0
HELPER_VERSION = "2026-12-05.B0"
ADC_SAMPLE_RATE_HZ = 1_966_080_000.0
FABRIC_CLOCK_HZ = ADC_SAMPLE_RATE_HZ / 8
SLOW_UPDATE_RATE_HZ = FABRIC_CLOCK_HZ / 256
FREQUENCY_UNIT_HZ = ADC_SAMPLE_RATE_HZ / 2**32
IIR_SAMPLE_RATE_HZ = FABRIC_CLOCK_HZ / 2
MODES = {"neutral": 0, "coarse": 1, "frequency": 2,
         "voltage_scan": 4, "dc": 5, "integrator": 6, "hold": 7}
_GPIO_NAMES = ("frequency", "control", "status", "acquisition",
               "acquisition_status", "tracking", "scan", "sweep", "direct",
               "iir", "iir_feed", "iir_pole")


def channel(ol, number=0):
    """Return controls for one loop without writing hardware. Keep ol intact."""
    if number not in (0, 1):
        raise ValueError("Channel must be 0 or 1.")
    if number == 0:
        return ol
    handles = {"pll_" + name: getattr(ol, "pll2_" + name)
               for name in _GPIO_NAMES}
    return SimpleNamespace(**handles, ip_dict=ol.ip_dict,
                           usp_rf_data_converter_0=ol.usp_rf_data_converter_0,
                           adc_tile=1, adc_block=1, dac_block=3,
                           reference_default_hz=3.5e9)


def _signed(value, bits):
    value = int(value) & ((1 << bits) - 1)
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def _integer(name, value, lower, upper):
    if not isinstance(value, int) or not lower <= value <= upper:
        raise ValueError(f"{name} must be an integer in [{lower}, {upper}].")
    return value


def check(ol):
    """Check firmware ID and required GPIO names before any configuration write.

    The version word cannot verify the file actually loaded into the FPGA;
    distribute the bit and HWH together with identical basenames.
    """
    missing = ["pll_" + name for name in _GPIO_NAMES
               if not hasattr(ol, "pll_" + name)]
    if missing:
        raise ValueError("Matching B0 HWH required; missing " + ", ".join(missing))
    actual = ol.pll_acquisition_status.read(8) >> 24
    if actual != FPGA_VERSION:
        raise ValueError(f"This helper requires B0 firmware; FPGA reports 0x{actual:02x}. "
                         "Do not use the old laser_pll/R7 helper on this build.")
    return actual


def _muted(ol):
    check(ol)
    if ol.pll_control.read(0) & 1:
        raise ValueError("Mute this output with enable(target, False) before reconfiguring.")


def frequency_plan(reference_frequency_hz):
    """48-bit signed NCO word for a physical RF tone, without hardware access.

    Example: 1.16608 GHz -> -800 MHz digital alias; 3.5 GHz -> -432.16 MHz.
    Exact DC and Nyquist folding boundaries cannot be phase-demodulated.
    """
    rf_hz = float(reference_frequency_hz)
    if not math.isfinite(rf_hz) or rf_hz <= 0:
        raise ValueError("Physical reference frequency must be positive and finite.")
    alias_hz = (rf_hz + ADC_SAMPLE_RATE_HZ / 2) % ADC_SAMPLE_RATE_HZ - ADC_SAMPLE_RATE_HZ / 2
    if abs(alias_hz) < 1 or abs(abs(alias_hz) - ADC_SAMPLE_RATE_HZ / 2) < 1:
        raise ValueError("Choose a reference away from DC/Nyquist folding boundaries.")
    signed_fcw = round(alias_hz / ADC_SAMPLE_RATE_HZ * 2**48)
    actual_alias = signed_fcw * ADC_SAMPLE_RATE_HZ / 2**48
    return dict(word=signed_fcw & (2**48 - 1), alias_hz=actual_alias,
                physical_hz=rf_hz - alias_hz + actual_alias,
                band_origin_hz=rf_hz - alias_hz,
                nyquist_zone=2 if alias_hz < 0 else 1)


def set_reference_frequency(ol, reference_frequency_hz, *, restart_phase=False):
    """Atomic phase-continuous NCO commit. Ordinary updates do not restart phase.

    Use configure_scan for acquisition sweeps: that sweeps the discriminator
    zero without moving the DDC, so no reference-phase transient is introduced.
    """
    check(ol)
    plan = frequency_plan(reference_frequency_hz)
    running = bool(ol.pll_control.read(0) & 1)
    old_negative = bool(ol.pll_frequency.read(8) & 0x8000)
    if running and (restart_phase or old_negative != (plan["alias_hz"] < 0)):
        raise ValueError("Mute before restarting NCO phase or changing Nyquist-zone parity.")
    if not running:
        adc = ol.usp_rf_data_converter_0.adc_tiles[getattr(ol, "adc_tile", 0)].blocks[getattr(ol, "adc_block", 3)]
        adc.NyquistZone = plan["nyquist_zone"]
    word = plan["word"]
    toggle = ((ol.pll_frequency.read(8) >> 16) ^ 1) & 1
    ol.pll_frequency.write(0, word & 0xFFFFFFFF)
    ol.pll_frequency.write(8, (word >> 32) | (toggle << 16) | (int(restart_phase) << 17))
    deadline = time.monotonic() + 0.1
    while ((ol.pll_status.read(0) >> 22) & 1) != toggle:
        if time.monotonic() > deadline:
            raise TimeoutError("Frequency commit unacknowledged: inspect RF clock/reset.")
        time.sleep(0.001)
    ol._frequency_band_origin_hz = plan["band_origin_hz"]
    return plan["physical_hz"]


def slope_word(full_scale_error_hz):
    """Encode the positive slope; +/- full_scale_error_hz gives +/-32767 codes.

    With a measured Vpp output span, sensitivity is Vpp/(2*full_scale_error_hz)
    V/Hz before the overall output-gain multiplier. This is scaling, not
    temporal averaging. Inversion is controlled separately.
    """
    half_range = float(full_scale_error_hz)
    if not math.isfinite(half_range) or half_range <= 0:
        raise ValueError("full_scale_error_hz must be positive and finite.")
    coefficient = 32767 * FREQUENCY_UNIT_HZ / half_range
    fraction, exponent = math.frexp(coefficient)
    mantissa = round(fraction * 2**24)
    if mantissa == 2**24:
        mantissa //= 2
        exponent += 1
    if not -16 <= exponent <= 16:
        raise ValueError("Requested frequency slope exceeds the supported exponent range.")
    actual = mantissa * 2.0**(exponent - 24)
    return ((exponent & 255) << 24) | mantissa, 32767 * FREQUENCY_UNIT_HZ / actual


def set_frequency_slope(ol, full_scale_error_hz):
    """Set detector sensitivity while muted. Use set_output_gain for live fades."""
    word, actual_hz = slope_word(full_scale_error_hz)
    _muted(ol)
    ol.pll_control.write(8, word)
    return actual_hz


def set_averaging(ol, averaging_log2=10):
    """Average 2**averaging_log2 consecutive phase increments; 0..16.

    The default 1024-sample window spans 4.1667 us at 245.76 MS/s. Phase
    differences are formed before averaging, preserving the fine capture band.
    """
    _integer("averaging_log2", averaging_log2, 0, 16)
    _muted(ol)
    ol.pll_tracking.write(0, averaging_log2)


def configure(ol, *, reference_frequency_hz=None, full_scale_error_hz=5e6,
              averaging_log2=10, minimum_amplitude=64, invert=False,
              mode="frequency", transition_interval_log2=4, minimum_fft_peak=32):
    """Configure a muted frequency-error output. Does not enable it afterward.

    This resets the selected error DAC's QMC gain to unity and bypasses its
    optional output IIR. It does not touch the mixer-LO DAC229/0, other RFDC
    channels, tile sample rates, or clock distribution. ADC Nyquist parity
    follows the physical reference frequency. Configure only between attempts.
    """
    _muted(ol)
    _integer("minimum_amplitude", minimum_amplitude, 0, 32767)
    _integer("minimum_fft_peak", minimum_fft_peak, 1, 32767)
    _integer("transition_interval_log2", transition_interval_log2, 0, 20)
    _integer("averaging_log2", averaging_log2, 0, 16)
    mode_code = _mode_code(mode)
    if mode_code not in (0, 1, 2):
        raise ValueError("Initial configure mode must be neutral, coarse, or frequency.")
    word, actual_range = slope_word(full_scale_error_hz)
    if reference_frequency_hz is None:
        reference_frequency_hz = getattr(ol, "reference_default_hz", 800e6)
    frequency_plan(reference_frequency_hz)
    adc_tile = getattr(ol, "adc_tile", 0)
    adc_block = getattr(ol, "adc_block", 3)
    dac_block = getattr(ol, "dac_block", 1)
    p = ol.ip_dict["usp_rf_data_converter_0"]["parameters"]
    for key, expected in {
            f"ADC_Data_Type{adc_tile}{adc_block}": 0,
            f"ADC_Decimation_Mode{adc_tile}{adc_block}": 1,
            f"ADC_Data_Width{adc_tile}{adc_block}": 8,
            f"DAC_Interpolation_Mode1{dac_block}": 4}.items():
        if int(p[key]) != expected:
            raise ValueError(f"Incompatible RFDC HWH: {key} must be {expected}.")
    if not math.isclose(float(p[f"ADC{adc_tile}_Sampling_Rate"]) * 1e9, ADC_SAMPLE_RATE_HZ):
        raise ValueError("Selected ADC must run at 1.96608 GS/s.")
    import xrfdc
    dac = ol.usp_rf_data_converter_0.dac_tiles[1].blocks[dac_block]
    if not hasattr(dac, "MixerSettings"):
        raise ValueError("Import xrfdc before constructing the Overlay object.")
    ol.pll_control.write(0, (minimum_amplitude << 16) | (int(bool(invert)) << 2))
    ol.pll_sweep.write(0, 0)
    ol.pll_sweep.write(8, 65535 | (14 << 16))
    ol.pll_scan.write(0, 0)
    ol.pll_scan.write(8, 0)
    ol.pll_tracking.write(0, averaging_log2)
    ol.pll_control.write(8, word)
    ol.pll_acquisition.write(8, 0)
    ol.pll_acquisition.write(0, mode_code | (transition_interval_log2 << 4) | (minimum_fft_peak << 16))
    ol.pll_iir.write(0, ol.pll_iir.read(0) & ~1)
    cfg = dict(dac.MixerSettings)
    cfg.update(Freq=0.0, PhaseOffset=0.0, EventSource=xrfdc.EVNT_SRC_IMMEDIATE,
               MixerType=xrfdc.MIXER_TYPE_FINE, MixerMode=xrfdc.MIXER_MODE_C2R,
               FineMixerScale=xrfdc.MIXER_SCALE_1P0)
    dac.MixerSettings = cfg
    dac.ResetNCOPhase()
    dac.UpdateEvent(xrfdc.EVENT_MIXER)
    qmc = dict(dac.QMCSettings)
    qmc.update(EnableGain=1, GainCorrectionFactor=1.0, EventSource=xrfdc.EVNT_SRC_IMMEDIATE)
    dac.QMCSettings = qmc
    actual_reference = set_reference_frequency(ol, reference_frequency_hz, restart_phase=True)
    return dict(reference_frequency_hz=actual_reference,
                full_scale_error_hz=actual_range, enabled=False)


def enable(ol, enabled=True):
    """Global enable. Disabling commands zero; it does not hold actuator voltage."""
    check(ol)
    value = ol.pll_control.read(0)
    ol.pll_control.write(0, (value & ~1) | int(bool(enabled)))


def clear_faults(ol):
    """Clear sticky diagnostics while muted; this also resets acquisition state."""
    _muted(ol)
    value = ol.pll_control.read(0) & ~(1 << 3)
    ol.pll_control.write(0, value | (1 << 3))
    time.sleep(0.001)
    ol.pll_control.write(0, value)


def _mode_code(mode):
    if isinstance(mode, str):
        if mode not in MODES:
            raise ValueError("Mode must be one of " + ", ".join(MODES))
        return MODES[mode]
    if mode not in MODES.values():
        raise ValueError("Removed phase modes are not supported; use a named B0 mode.")
    return int(mode)


def select_mode(ol, mode, *, wait=True, timeout_s=5.0):
    """Select a mode using the hardware's continuous handoff.

    Hold means hold a DAC voltage, not hold the internal state of the external
    Matisse integrator. For its error input, use frequency error or neutral.
    A valid frequency measurement does not establish an optical phase lock.
    """
    check(ol)
    code = _mode_code(mode)
    if code >= 4 and ol.pll_iir.read(0) & 1:
        raise ValueError("Mute and select IIR bypass before entering any direct/DC mode.")
    if wait and code != 0 and not ol.pll_control.read(0) & 1:
        raise ValueError("Output is muted: use wait=False to stage the mode, then enable.")
    old = ol.pll_acquisition.read(0)
    ol.pll_acquisition.write(0, (old & ~15) | code)
    if not wait:
        return status(ol)
    deadline = time.monotonic() + timeout_s
    while True:
        state = status(ol)
        if state["mode_code"] == code and not state["transitioning"] and not state["pending"]:
            return state
        if time.monotonic() > deadline:
            ol.pll_acquisition.write(0, old)
            raise TimeoutError("Mode handoff did not complete; restored previous request. Inspect validity.")
        time.sleep(0.002)


def set_output_gain(ol, gain, *, ramp_time_s=1.0):
    """Smooth live overall-gain change, 0..1. Returns full-span ramp duration.

    FPGA gain moves by one of 65535 gain units per 2**interval fabric clocks.
    ramp_time_s specifies the time for a 0-to-1 change. A partial change takes
    proportionally less time. This does not reconfigure the detector or RFDC.
    """
    check(ol)
    if (ol.pll_acquisition.read(0) & 15) >= 4:
        raise ValueError("Direct actuator modes bypass gain fading to preserve the actuator bias.")
    if not math.isfinite(gain) or not 0 <= gain <= 1:
        raise ValueError("gain must lie in [0, 1].")
    if not math.isfinite(ramp_time_s) or ramp_time_s <= 0:
        raise ValueError("ramp_time_s must be positive and finite.")
    interval = max(0, min(20, round(math.log2(ramp_time_s * FABRIC_CLOCK_HZ / 65535))))
    target = min(65535, round(gain * 65536))
    ol.pll_sweep.write(8, target | (interval << 16))
    return dict(target_gain=1.0 if target == 65535 else target / 65536,
                full_span_time_s=65535 * 2**interval / FABRIC_CLOCK_HZ)


def configure_scan(ol, *, frequency_hz, half_range_hz=None, half_range_codes=None):
    """Configure a triangle scan while muted; then call start_scan().

    Supply exactly one range. Frequency scans move the frequency-error zero
    with fixed DDC reference; voltage scans move a direct piezo command around
    the programmed bias. These are different physical connections. Frequency
    scan range should remain inside the calibrated fine-detector capture band.
    """
    if (half_range_hz is None) == (half_range_codes is None):
        raise ValueError("Supply either half_range_hz or half_range_codes.")
    if not math.isfinite(frequency_hz) or not 0 < frequency_hz <= SLOW_UPDATE_RATE_HZ / 4:
        raise ValueError("Scan frequency must be positive and no greater than 240 kHz.")
    amplitude = float(half_range_hz if half_range_hz is not None else half_range_codes)
    if not math.isfinite(amplitude) or amplitude < 0:
        raise ValueError("Scan half range must be nonnegative and finite.")
    unit = FREQUENCY_UNIT_HZ if half_range_hz is not None else 2**-16
    range_word = round(amplitude / unit)
    if not 0 <= range_word <= 0x7FFFFFFF:
        raise ValueError("Scan range does not fit the signed trajectory range.")
    rate_word = round(frequency_hz / SLOW_UPDATE_RATE_HZ * 2**32)
    if rate_word == 0:
        raise ValueError("Scan rate is below the hardware frequency resolution.")
    _muted(ol)
    ol.pll_scan.write(0, range_word)
    ol.pll_scan.write(8, rate_word)
    actual_rate = rate_word * SLOW_UPDATE_RATE_HZ / 2**32
    actual_range = range_word * unit
    return dict(frequency_hz=actual_rate, half_range=actual_range,
                range_units="Hz" if half_range_hz is not None else "DAC codes",
                sweep_slope_per_s=4 * actual_range * actual_rate)


def start_scan(ol):
    """Start/resume the configured scan; enable the output separately.

    Direct voltage scans advance only in mode='voltage_scan'. Direct hold,
    DC, and integrator modes retain scan position even if this bit is set.
    """
    check(ol)
    if not 0 < ol.pll_scan.read(8) <= 0x40000000 or ol.pll_scan.read(0) & 0x80000000:
        raise ValueError("Configure a valid scan range and rate while muted first.")
    ol.pll_sweep.write(0, 1)


def hold_scan(ol):
    """Freeze scan position, preserving its present frequency/voltage offset."""
    check(ol)
    if not 0 < ol.pll_scan.read(8) <= 0x40000000 or ol.pll_scan.read(0) & 0x80000000:
        raise ValueError("There is no valid configured scan to hold.")
    ol.pll_sweep.write(0, 3)


def stop_scan(ol, *, return_to_center=None):
    """Stop: frequency scans return to center; direct-voltage scans hold.

    An explicit return_to_center overrides that choice. Holding a scan offset
    and mode='hold' differ: the latter holds the complete direct DAC command.
    """
    check(ol)
    direct_mode = (ol.pll_acquisition.read(0) & 15) >= 4
    if return_to_center is None:
        return_to_center = not direct_mode
    # The zero-rate reset state has no trajectory to return. Do not request an
    # invalid zero-speed return merely because the user stopped a disabled scan.
    # In a frequency mode, clearing enable automatically requests center;
    # holding therefore needs enable=1 plus hold=1, just like hold_scan().
    hold_control = 2 if direct_mode else 3
    control = (4 if return_to_center else hold_control) if ol.pll_scan.read(8) else 0
    ol.pll_sweep.write(0, control)


def configure_direct(ol, *, lower_code, upper_code, bias_code,
                     slew_codes_per_s, integration_rate_per_s=0.0):
    """Configure a direct-actuator scan/integrator while muted.

    The integrator adds integration_rate_per_s * error_codes * dt to its DAC
    command; error_codes already includes frequency slope and inversion.
    Bounds and slew refer to digital DAC codes, not calibrated piezo volts.
    Slew limits only the integrator. Voltage-scan velocity is instead
    4 * half_range_codes * scan_frequency_hz DAC codes/s.
    This adds an integrator and is inappropriate for an already integrating
    Matisse error input unless that combined controller has been designed.
    """
    for name, value in (("lower_code", lower_code), ("upper_code", upper_code), ("bias_code", bias_code)):
        _integer(name, value, -32768, 32767)
    if not lower_code <= bias_code <= upper_code or lower_code == upper_code:
        raise ValueError("Require lower_code <= bias_code <= upper_code with nonzero span.")
    if not math.isfinite(integration_rate_per_s) or not 0 <= integration_rate_per_s < SLOW_UPDATE_RATE_HZ:
        raise ValueError("Integrator rate must be nonnegative and below 960000 /s.")
    if not math.isfinite(slew_codes_per_s) or slew_codes_per_s <= 0:
        raise ValueError("Direct slew must be positive and finite.")
    gain_word = round(integration_rate_per_s / SLOW_UPDATE_RATE_HZ * 2**32)
    slew_word = round(slew_codes_per_s / SLOW_UPDATE_RATE_HZ * 2**16)
    if not 1 <= slew_word <= 0xFFFFFFFF or gain_word > 0xFFFFFFFF:
        raise ValueError("Requested direct-controller rate is outside register resolution.")
    if integration_rate_per_s > 0 and gain_word == 0:
        raise ValueError("Integrator rate rounds to zero; use at least 0.000223518 /s.")
    _muted(ol)
    ol.pll_direct.write(0, gain_word)
    ol.pll_direct.write(8, (lower_code & 65535) | ((upper_code & 65535) << 16))
    ol.pll_iir_pole.write(8, slew_word)
    ol.pll_acquisition.write(8, bias_code & 65535)
    return dict(integration_rate_per_s=gain_word * SLOW_UPDATE_RATE_HZ / 2**32,
                slew_codes_per_s=slew_word * SLOW_UPDATE_RATE_HZ / 2**16,
                lower_code=lower_code, upper_code=upper_code, bias_code=bias_code)


def set_dc_output(ol, code):
    """Set a literal signed DAC code; global enable is separate.

    Literal DC bypasses direct scan/integrator bounds, global error-gain fade,
    and the output IIR. It is a diagnostic mode, not a bounded piezo command.
    """
    _integer("code", code, -32768, 32767)
    check(ol)
    if ol.pll_iir.read(0) & 1:
        raise ValueError("Mute and select IIR bypass before setting a direct DC output.")
    ol.pll_acquisition.write(8, code & 65535)
    return select_mode(ol, "dc", wait=False)


def status(ol):
    """Live readbacks, not an atomic snapshot and not an optical-lock detector."""
    check(ol)
    a = ol.pll_acquisition_status.read(0)
    fft = ol.pll_acquisition_status.read(8)
    p = ol.pll_status.read(0)
    mode = a & 15
    sweep_word = _signed(ol.pll_tracking.read(8), 32)
    word = ((ol.pll_frequency.read(8) & 65535) << 32) | ol.pll_frequency.read(0)
    alias_hz = _signed(word, 48) * ADC_SAMPLE_RATE_HZ / 2**48
    result = dict(mode=next((name for name, code in MODES.items() if code == mode), "unknown"),
                  mode_code=mode, enabled=bool(ol.pll_control.read(0) & 1),
                  transitioning=bool(a & (1 << 4)), pending=bool(a & (1 << 5)),
                  fine_valid=bool(a & (1 << 6)), fft_valid=bool(a & (1 << 7)),
                  output_valid=bool(a & (1 << 8)), invalid=bool(a & (1 << 9)),
                  clipped=bool(a & (1 << 10)), scan_moving=bool(a & (1 << 11)),
                  gain_ramping=bool(a & (1 << 12)), coarse_used=bool(a & (1 << 13)),
                  output_code=_signed(a >> 16, 16),
                  frequency_error_hz=_signed(ol.pll_status.read(8), 32) * FREQUENCY_UNIT_HZ,
                  reference_alias_hz=alias_hz,
                  fft_alias_hz=(fft & 1023) * ADC_SAMPLE_RATE_HZ / 1024,
                  fft_weak=bool(fft & (1 << 11)), fft_overflow_seen=bool(fft & (1 << 12)),
                  fft_protocol_fault=bool(fft & (1 << 13)), fft_frame=(fft >> 16) & 255,
                  dac_saturated=bool(p & (1 << 20)),
                  dac_stall_seen=bool(p & (1 << 21)),
                  scan_offset_codes=sweep_word / 2**16 if mode >= 4 else None,
                  scan_offset_hz=sweep_word * FREQUENCY_UNIT_HZ if mode in (0, 1, 2) else None)
    result["effective_frequency_error_hz"] = result["frequency_error_hz"] + (
        result["scan_offset_hz"] if result["scan_offset_hz"] is not None else 0.0)
    if hasattr(ol, "_frequency_band_origin_hz"):
        result["reference_frequency_hz"] = ol._frequency_band_origin_hz + alias_hz
    return result


def set_iir_coefficients(ol, *, b0, b1, a1):
    """Set H(z)=(b0+b1/z)/(1+a1/z), at 122.88 MS/s, while muted/bypassed."""
    _muted(ol)
    if (ol.pll_acquisition.read(0) & 15) >= 4:
        raise ValueError("Direct modes automatically bypass the output IIR.")
    if ol.pll_iir.read(0) & 1:
        raise ValueError("Select output-filter bypass before changing coefficients.")
    if not all(math.isfinite(v) for v in (b0, b1, a1)) or not abs(a1) < 1:
        raise ValueError("Finite coefficients and abs(a1)<1 are required.")
    feed0, feed1, pole = round(b0 * 2**27), round(b1 * 2**27), round(-a1 * 2**31)
    if not all(-2**31 < v < 2**31 for v in (feed0, feed1, pole)):
        raise ValueError("Rounded coefficients exceed Q5.27/Q1.31 range.")
    ol.pll_iir_feed.write(0, feed0 & 0xFFFFFFFF)
    ol.pll_iir_feed.write(8, feed1 & 0xFFFFFFFF)
    ol.pll_iir_pole.write(0, pole & 0xFFFFFFFF)
    commit = (ol.pll_iir.read(0) ^ 2) & 2
    ol.pll_iir.write(0, commit)
    deadline = time.monotonic() + 0.1
    while ol.pll_iir.read(8) & 2 != commit:
        if time.monotonic() > deadline:
            raise TimeoutError("IIR coefficient commit was not acknowledged.")
        time.sleep(0.001)
    return dict(b0=feed0 / 2**27, b1=feed1 / 2**27, a1=-pole / 2**31)


def configure_lowpass(ol, cutoff_hz):
    """Optional one-pole output filter, unity DC gain after quantization.

    Does not engage it. Low corners need coefficient quantization checks;
    returned cutoff is the actual bilinear pole, not the requested ideal one.
    """
    if not math.isfinite(cutoff_hz) or not 100 <= cutoff_hz <= 10e6:
        raise ValueError("Output low-pass corner must be between 100 Hz and 10 MHz.")
    k = IIR_SAMPLE_RATE_HZ / math.pi
    b = round((cutoff_hz / (cutoff_hz + k)) * 2**27) / 2**27
    actual = set_iir_coefficients(ol, b0=b, b1=b, a1=2*b - 1)
    actual["cutoff_hz_actual"] = k * (1 + actual["a1"]) / (1 - actual["a1"])
    actual["dc_gain"] = (actual["b0"] + actual["b1"]) / (1 + actual["a1"])
    return actual


def enable_iir(ol, enabled=True):
    """Select optional output filter while muted; configure its coefficients first."""
    _muted(ol)
    if enabled and (ol.pll_acquisition.read(0) & 15) >= 4:
        raise ValueError("Direct modes automatically bypass the output IIR.")
    ol.pll_iir.write(0, (ol.pll_iir.read(0) & ~1) | int(bool(enabled)))
