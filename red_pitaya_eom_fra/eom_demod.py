"""Measure beat-phase and beat-frequency response to the voltage sampled on ADC1."""

import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from scipy import signal


def _lowpass(fs_hz, pass_hz, stop_hz, n_samples):
    """Odd-length linear-phase FIR with a nominal 70 dB stopband."""
    if not 0 < pass_hz < stop_hz <= fs_hz / 2:
        raise ValueError("The retained half-bandwidth must be below the stopband edge.")
    num_taps, beta = signal.kaiserord(70, (stop_hz - pass_hz) / (fs_hz / 2))
    num_taps |= 1
    if num_taps > n_samples:
        raise ValueError("Record is too short for the requested FIR transition width.")
    return signal.firwin(num_taps, (pass_hz + stop_hz) / 2, fs=fs_hz,
                         window=("kaiser", beta))


def _mix_valid(samples, first_sample, fs_hz, center_hz, taps):
    """Peak-voltage analytic baseband. First output is centered half a FIR in."""
    sample_index = first_sample + np.arange(len(samples), dtype=np.float64)
    reference = np.exp((-2j * np.pi * center_hz / fs_hz) * sample_index)
    return signal.fftconvolve(2 * samples * reference, taps, mode="valid")


def _check_frequencies(fs_hz, drive_hz, if_hz):
    if not np.isfinite(fs_hz) or not (0 < drive_hz < fs_hz / 2 and 0 < if_hz < fs_hz / 2):
        raise ValueError("Drive and positive IF frequencies must lie strictly below Nyquist.")


@contextmanager
def _new_output(path, mode):
    """Remove an incomplete new file if either channel or output fails."""
    output = path.open(mode)
    try:
        with output:
            yield output
    except BaseException:
        path.unlink()
        raise


def analyze_block(drive_v, mixer_v, fs_hz, drive_hz, if_hz=2e6, beat_above_lo=True):
    """Fit complex Hz/V and rad/V at one drive frequency from synchronous ADCs.

    ADC1 measures voltage at the physical drive reference plane. ADC2 measures a
    real mixer difference tone. The LO is assumed free of modulation coherent
    with the drive. For RF beat above LO, positive-IF phase is RF beat minus LO
    phase. For RF beat below LO, set beat_above_lo=False to reverse that sign.
    A single real IF cannot determine this branch. The result represents the
    phase of the measured RF beat. Assigning it to an individual laser also
    requires the optical beat ordering and a stable optical reference.

    Phasors use x(t) = Re[X exp(+i 2π f t)]. Thus H_frequency = i f H_phase
    (cycles/s per V from rad/V). A fixed IF phase and the common ADC time origin
    cancel. Cable, mixer, actuator and differential channel delays remain.

    Fit the IF frequency over each sample interval and the synchronous drive
    tone with a Hann-weighted lock-in. The estimator tolerates free-running IF
    phase wander and includes constant frequency offset and linear drift terms.
    Both finite-difference and midpoint-average gains are corrected exactly.
    A centered FIR discards both record edges and preserves channel timing.
    Use several drive cycles with a single, nonfading, spectrally isolated IF
    whose carrier and modulation sidebands stay in the reported FIR passband.
    Invalid points carry NaN transfer values and diagnostic flag strings.
    """
    _check_frequencies(fs_hz, drive_hz, if_hz)
    if not isinstance(beat_above_lo, (bool, np.bool_)):
        raise ValueError("beat_above_lo must explicitly select one of the two RF branches.")
    drive_v = np.asarray(drive_v, dtype=np.float64)
    mixer_v = np.asarray(mixer_v, dtype=np.float64)
    if drive_v.ndim != 1 or drive_v.shape != mixer_v.shape or not len(drive_v):
        raise ValueError("Expected two equally sized, nonempty 1-D synchronous ADC records.")
    if not (np.isfinite(drive_v).all() and np.isfinite(mixer_v).all()):
        raise ValueError("ADC records must contain only finite samples.")

    stop_hz = min(if_hz, fs_hz / 2 - if_hz)
    pass_hz = 0.8 * stop_hz
    result = dict(valid=False, flags=[], h_phase_rad_per_v=complex(np.nan, np.nan),
                  h_freq_hz_per_v=complex(np.nan, np.nan), drive_peak_v=np.nan,
                  drive_residual_rms_v=np.nan, if_peak_v=np.nan, if_min_fraction=np.nan,
                  measured_if_hz=np.nan, if_drift_hz=np.nan, phase_residual_rms_rad=np.nan,
                  if_step_outlier_fraction=np.nan, background_detuning_p99_hz=np.nan,
                  mixer_bandwidth_hz=pass_hz)
    flags = result["flags"]
    try:
        taps = _lowpass(fs_hz, pass_hz, stop_hz, len(drive_v))
    except ValueError:
        flags.append("short_record")
        return result
    half_fir = len(taps) // 2
    usable = len(drive_v) - 2 * half_fir
    if usable < 16 or (usable - 1) * drive_hz / fs_hz < 4:
        flags.append("short_record")
        return result
    if drive_hz >= pass_hz:
        flags.append("if_sidebands_out_of_band")
        return result

    iq_v = _mix_valid(mixer_v - np.mean(mixer_v), 0, fs_hz, if_hz, taps)
    amplitude_v = np.abs(iq_v)
    carrier_v = float(np.median(amplitude_v))
    result["if_peak_v"] = carrier_v
    if carrier_v <= np.finfo(float).eps * np.max(np.abs(mixer_v)):
        flags.append("missing_if")
        return result
    result["if_min_fraction"] = float(np.min(amplitude_v) / carrier_v)
    # A sustained drop below 15% of the typical envelope can hide a phase slip.
    low = amplitude_v < 0.15 * carrier_v
    if np.any(low):
        edges = np.flatnonzero(np.diff(np.r_[False, low, False]))
        if np.max(edges[1::2] - edges[::2]) >= int(np.ceil(fs_hz / if_hz)):
            flags.append("if_fade")

    # Angle differences remove absolute phase and measure average FM over each interval.
    # Keeping the digital carrier at baseband gives ample phase-increment headroom.
    step_rad = np.angle(iq_v[1:] * iq_v[:-1].conj())
    freq_offset_hz = step_rad * (fs_hz / (2*np.pi))
    voltage_v = drive_v[half_fir:half_fir + usable]
    mid_voltage_v = (voltage_v[1:] + voltage_v[:-1]) / 2
    n_intervals = len(step_rad)
    half_time_s = (n_intervals - 1) / (2 * fs_hz)
    u = np.linspace(-1, 1, n_intervals)
    angle = (2 * np.pi * drive_hz * half_time_s) * u
    basis = np.column_stack((np.ones(n_intervals), u, np.cos(angle), np.sin(angle)))
    columns = np.column_stack((mid_voltage_v, freq_offset_hz))
    # Fit the exact drive frequency, tapering both channels to suppress leakage from wander.
    sqrt_weight = np.sqrt(np.hanning(n_intervals))[:, None]
    coefficients = np.linalg.lstsq(basis * sqrt_weight, columns * sqrt_weight, rcond=None)[0]
    residual = columns - basis @ coefficients
    drive_rms_v = np.sqrt(np.mean(residual[:, 0]**2))
    phase_error_rad = np.cumsum(residual[:, 1]) * (2*np.pi / fs_hz)
    phase_rms_rad = np.std(phase_error_rad)
    drive_fit_v, fm_fit_hz = coefficients[2] - 1j * coefficients[3]
    drive_phasor_v = drive_fit_v / np.cos(np.pi * drive_hz / fs_hz)
    # An interval's mean frequency is sinc(f*dt) times its sinusoid at the midpoint.
    fm_phasor_hz = fm_fit_hz / np.sinc(drive_hz / fs_hz)
    measured_if_hz = if_hz + coefficients[0, 1]
    if_drift_hz = 2 * coefficients[1, 1]
    result.update(drive_peak_v=float(abs(drive_phasor_v)), drive_residual_rms_v=float(drive_rms_v),
                  measured_if_hz=float(measured_if_hz), if_drift_hz=float(if_drift_hz),
                  phase_residual_rms_rad=float(phase_rms_rad))

    # Conservative tone threshold, allowing for tapering and midpoint noise correlation.
    drive_floor_v = max(8 * np.sqrt(6 / n_intervals) * drive_rms_v,
                        np.finfo(float).eps * np.max(np.abs(drive_v)))
    if abs(drive_phasor_v) <= drive_floor_v:
        flags.append("missing_drive")
    # Large phase wander is permitted. Frequent spuriously fast IF steps indicate
    # low envelope SNR, or an unresolved signal exceeding the tracking bandwidth.
    bad_steps = float(np.mean(np.abs(freq_offset_hz) > stop_hz))
    result["if_step_outlier_fraction"] = bad_steps
    if bad_steps > 0.01:
        flags.append("unresolved_if")
    # Allow the 99th-percentile background detuning plus Carson's driven bandwidth.
    background_hz = residual[:, 1] + coefficients[0, 1] + coefficients[1, 1]*u
    edge_hz = float(np.percentile(np.abs(background_hz), 99))
    result["background_detuning_p99_hz"] = edge_hz
    if edge_hz + abs(fm_phasor_hz) + drive_hz >= pass_hz:
        flags.append("if_sidebands_out_of_band")
    if not flags:
        sign = 1 if beat_above_lo else -1
        h_freq = sign * fm_phasor_hz / drive_phasor_v
        result.update(valid=True, h_phase_rad_per_v=complex(h_freq / (1j * drive_hz)),
                      h_freq_hz_per_v=complex(h_freq))
    return result


def export_iq(path, drive_v, mixer_v, fs_hz, drive_hz, if_hz=2e6, *,
              drive_bandwidth_hz=None, mixer_bandwidth_hz=None, decimation=4,
              chunk_samples=65536, input_scale_v=(1., 1.)):
    """Reduce a long two-channel record to calibrated, complex I+jQ samples on disk.

    Writes a loadable, memory-mappable (samples, 2) complex64 .npy array plus
    a .json timebase and filter description. Pass voltage arrays directly, or
    pass integer ADC counts and two signed V/count scales. Only one chunk plus
    its FIR overlap is converted at a time. Choose a new output filename.

    Each column is 2 × lowpass[x exp(-i 2π f_center t)] in peak V, with t=0
    at the first recorded input sample. Centers are positive drive and real IF
    frequencies. Bandwidths are one-sided baseband passband edges, ±B. Retain
    the required IF detuning and phase-modulation sidebands when choosing B.
    Both columns use a common global decimation grid and centered FIR timestamps.
    Samples without full two-sided support in either FIR are discarded.
    """
    _check_frequencies(fs_hz, drive_hz, if_hz)
    if len(drive_v) != len(mixer_v) or not len(drive_v):
        raise ValueError("ADC channel lengths must be equal and nonzero.")
    if not isinstance(decimation, (int, np.integer)) or decimation < 1:
        raise ValueError("decimation must be a positive integer.")
    if not isinstance(chunk_samples, (int, np.integer)) or chunk_samples < 1:
        raise ValueError("chunk_samples must be a positive integer.")
    scale = np.asarray(input_scale_v, dtype=np.float64)
    if scale.shape != (2,) or not np.isfinite(scale).all() or (scale == 0).any():
        raise ValueError("input_scale_v must give two finite, nonzero scales in V/input unit.")
    n = len(drive_v)
    output_fs_hz = fs_hz / decimation
    centers = (drive_hz, if_hz)
    stops = [min(f, fs_hz / 2 - f, output_fs_hz / 2) for f in centers]
    widths = (stops[0] * 0.5 if drive_bandwidth_hz is None else drive_bandwidth_hz,
              stops[1] * 0.8 if mixer_bandwidth_hz is None else mixer_bandwidth_hz)
    filters = [_lowpass(fs_hz, b, s, n) for b, s in zip(widths, stops)]
    trim = max(len(taps) // 2 for taps in filters)
    first = ((trim + decimation - 1) // decimation) * decimation
    count = len(range(first, n - trim, decimation))
    if not count:
        raise ValueError("Record is too short for a retained I/Q sample on the decimation grid.")
    per_chunk = max(1, chunk_samples // decimation)

    path = Path(path)
    if path.suffix != ".npy":
        path = Path(str(path) + ".npy")
    metadata_path = path.with_suffix(".json")
    metadata = dict(data_file=path.name, columns=["drive_iq_v", "mixer_iq_v"],
                    convention="I+jQ = 2*LPF[x*exp(-i*2*pi*f_center*t)], peak volts",
                    input_fs_hz=float(fs_hz), output_fs_hz=float(output_fs_hz),
                    first_sample=int(first), t0_s=float(first / fs_hz), sample_count=int(count),
                    input_sample_count=int(n), decimation=int(decimation),
                    drive_center_hz=float(drive_hz), mixer_center_hz=float(if_hz),
                    drive_bandwidth_hz=float(widths[0]), mixer_bandwidth_hz=float(widths[1]),
                    stopband_edges_hz=[float(s) for s in stops], fir_taps=[len(taps) for taps in filters],
                    input_scale_v=scale.tolist())
    with _new_output(path, "xb") as output, _new_output(metadata_path, "x") as details:
        header = dict(descr="<c8", fortran_order=False, shape=(count, 2))
        np.lib.format.write_array_header_1_0(output, header)
        for k in range(0, count, per_chunk):
            rows = min(per_chunk, count - k)
            start = first + k * decimation
            last = start + (rows - 1) * decimation
            block = np.empty((rows, 2), dtype="<c8")
            for ch, samples in enumerate((drive_v, mixer_v)):
                taps = filters[ch]
                half = len(taps) // 2
                left = start - half
                part = np.asarray(samples[left:last + half + 1], dtype=np.float64)
                if part.ndim != 1 or not np.isfinite(part).all():
                    raise ValueError("ADC inputs must be finite, one-dimensional records.")
                iq_v = _mix_valid(part * scale[ch], left, fs_hz, centers[ch], taps)
                block[:, ch] = iq_v[::decimation]
            output.write(block.tobytes())
        output.flush()
        json.dump(metadata, details, indent=2)
        details.write("\n")
    return metadata
