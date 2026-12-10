"""Sweep optical frequency response with the phase feedback open.

OUT2 drives IN1. The selected equalizer sends IN1 to OUT1, which drives the
actuator. IN2 records the detuned mixer IF simultaneously with physical IN1.
"""
import csv
from pathlib import Path
import time

import numpy as np

import loop_fra
import rp_eom


def optical_sweep(ol, frequencies_hz, output_csv, *, amplitude_codes,
                  if_hz=2e6, beat_above_lo=True, adc_ranges_v=(1.0, 1.0),
                  repeats=3, duration_s=0.008, settle_s=0.05, response_delay_s=0.0):
    """Measure optical phase and frequency gain per volt at IN1. Mute OUT2 on exit.

    adc_ranges_v gives the ADC jumper peak ranges, in IN1, IN2 order. A
    positive response_delay_s advances the measured phasor by 2π f τ to
    remove a known differential measurement delay on IN2. Leave it zero
    to include all delays experienced in the experiment.
    """
    frequencies_hz = np.asarray(frequencies_hz, dtype=float)
    if frequencies_hz.ndim != 1 or not len(frequencies_hz) or not np.all(
        np.isfinite(frequencies_hz) & (frequencies_hz > 0)
        & (frequencies_hz < rp_eom.SAMPLE_RATE_HZ / 2)
    ):
        raise ValueError("Use a nonempty list of tones below acquisition Nyquist.")
    if not 0 < if_hz < rp_eom.SAMPLE_RATE_HZ/2:
        raise ValueError("The mixer IF must be between DC and acquisition Nyquist.")
    if frequencies_hz.max() >= 0.8 * min(if_hz, rp_eom.SAMPLE_RATE_HZ/2 - if_hz):
        raise ValueError("The chosen IF leaves insufficient room for the modulation sidebands.")
    if not isinstance(beat_above_lo, (bool, np.bool_)):
        raise ValueError("Specify the physical beat ordering with True or False.")
    if not np.isfinite(amplitude_codes) or int(amplitude_codes) != amplitude_codes or not 2 <= amplitude_codes <= 8191:
        raise ValueError("Choose a nonzero drive between 2 and 8191 peak DAC codes.")
    ranges = np.asarray(adc_ranges_v, dtype=float)
    if ranges.shape != (2,) or not np.all(np.isfinite(ranges) & (ranges > 0)):
        raise ValueError("Set adc_ranges_v to the two physical ADC peak ranges in volts.")
    if not (isinstance(repeats, (int, np.integer)) and repeats >= 1 and np.isfinite(settle_s)
            and settle_s >= 0 and np.isfinite(duration_s) and duration_s > 0
            and np.isfinite(response_delay_s)):
        raise ValueError("Check repeats, window length, settle time and measurement delay.")

    # read_mode verifies the fixed routing revision before any register write.
    mode = loop_fra.read_mode(ol)
    if mode not in ('bypass', 'filter'):
        raise ValueError("Select matched bypass or IIR with the fast phase loop open.")
    fields = ('frequency_hz', 'fcw', 'repeat', 'mode', 'amplitude_codes', 'valid', 'flags',
              'phase_real_rad_per_v', 'phase_imag_rad_per_v', 'fm_real_hz_per_v', 'fm_imag_hz_per_v',
              'drive_peak_v', 'if_peak_v', 'measured_if_hz', 'beat_above_lo',
              'if_center_hz', 'adc1_range_v', 'adc2_range_v', 'response_delay_s',
              'duration_s', 'settle_s', 'capture_start_utc')
    output_csv = Path(output_csv)
    with output_csv.open('x', newline='') as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        try:
            for f in frequencies_hz:
                actual_hz = rp_eom.set_tone(ol, float(f), amplitude_codes)
                word = round(actual_hz / rp_eom.CLOCK_HZ * 2**32)
                delay_correction = np.exp(2j * np.pi * actual_hz * response_delay_s)
                time.sleep(settle_s)
                valid_phasors = []
                for repeat in range(1, repeats + 1):
                    block = rp_eom.measure(ol, actual_hz, duration_s=duration_s,
                                           if_hz=if_hz, beat_above_lo=beat_above_lo,
                                           adc_ranges_v=ranges)
                    mode_changed = loop_fra.read_mode(ol) != mode
                    flags = list(block['flags'])
                    if mode_changed:
                        flags.append('eq_mode_changed')
                    if loop_fra.check_overlay(ol) & 1:
                        flags.append('eq_output_clip')
                    ok = block['valid'] and not flags
                    phase = block['h_phase_rad_per_v'] * delay_correction if ok else complex(np.nan, np.nan)
                    fm = 1j * actual_hz * phase
                    if ok:
                        valid_phasors.append(fm)
                    writer.writerow(dict(
                        frequency_hz=actual_hz, fcw=word, repeat=repeat, mode=mode,
                        amplitude_codes=amplitude_codes, valid=ok, flags='|'.join(flags),
                        phase_real_rad_per_v=phase.real, phase_imag_rad_per_v=phase.imag,
                        fm_real_hz_per_v=fm.real, fm_imag_hz_per_v=fm.imag,
                        drive_peak_v=block['drive_peak_v'],
                        if_peak_v=block['if_peak_v'], measured_if_hz=block['measured_if_hz'],
                        beat_above_lo=beat_above_lo, if_center_hz=if_hz, adc1_range_v=ranges[0],
                        adc2_range_v=ranges[1], response_delay_s=response_delay_s,
                        duration_s=duration_s, settle_s=settle_s,
                        capture_start_utc=block['capture_start_utc']))
                    handle.flush()
                    if mode_changed:
                        raise RuntimeError("OUT1 equalizer mode changed during the optical sweep.")
                mean_fm = np.mean(valid_phasors) if valid_phasors else complex(np.nan, np.nan)
                print(f"{actual_hz/1e3:.3f} kHz, {abs(mean_fm)/1e6:.3g} MHz/V, "
                      f"{np.angle(mean_fm, deg=True):+.1f}°, {len(valid_phasors)}/{repeats} valid",
                      flush=True)
        finally:
            loop_fra.check_overlay(ol)
            rp_eom.mute(ol)
    return output_csv
