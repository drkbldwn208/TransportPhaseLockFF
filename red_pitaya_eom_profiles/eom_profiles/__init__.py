"""Select the IN1 → OUT1 EOM equalizer and measure sensitivity with OUT2 and IN2."""
import csv
from pathlib import Path
import time

import numpy as np
from . import acquisition


SCHEMA = "eom_profiles.v1"
ROUTING_REVISION = 2
PROFILES = ("balanced", "low", "upper")
MODES = ("mute", "bypass", "filter")


def check_overlay(ol):
    """Read the running hardware signature before writing to the board."""
    if not ol.is_loaded() or "falc_control" not in ol.ip_dict:
        raise RuntimeError("Attach to the loaded EOM profiles bitstream and matching HWH.")
    word = int(ol.falc_control.read(8))
    if (word & 0xffc0) != 0xd5c0:
        raise RuntimeError(f"Expected EOM profiles signature 0xd5c0, read 0x{word:04x}.")
    return word


def status(ol):
    """Decode one simultaneous read of profile, applied mode, busy and OUT1 clip."""
    word = check_overlay(ol)
    profile = (word >> 3) & 3
    mode = (word >> 1) & 3
    return dict(profile=PROFILES[profile] if profile < 3 else "invalid",
                mode=MODES[mode] if mode < 3 else "invalid",
                busy=bool(word & 32), output_clipped=bool(word & 1))


def read_mode(ol):
    return status(ol)["mode"]


def _apply(ol, mode, profile):
    ol.falc_control.write(0, (PROFILES.index(profile) << 2) | MODES.index(mode))
    deadline = time.monotonic() + 0.1
    while True:
        state = status(ol)
        if not state["busy"] and state["profile"] == profile and state["mode"] == mode:
            return state
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Controller did not acknowledge {profile}/{mode}. Last read {state}")
        time.sleep(0.0001)


def set_mode(ol, mode, profile=None):
    """Use with fast feedback open. Mute clears the sticky OUT1 clipping flag."""
    state = status(ol)
    if profile is None:
        profile = state["profile"]
    if mode not in MODES or profile not in PROFILES:
        raise ValueError(f"Choose mode from {MODES} and profile from {PROFILES}.")
    if state["profile"] != profile or state["busy"]:
        # Wait for the new coefficients and filter history to settle with OUT1 muted.
        muted = _apply(ol, "mute", profile)
        if mode == "mute":
            return muted
    return _apply(ol, mode, profile)


def _active_path(ol):
    state = status(ol)
    if state["busy"] or state["profile"] not in PROFILES or state["mode"] not in ("bypass", "filter"):
        raise RuntimeError("Select a stable bypass or filter path before measuring.")
    return state["profile"], state["mode"]


def _ranges(adc_ranges_v):
    ranges = np.asarray(adc_ranges_v, dtype=float)
    if ranges.shape != (2,) or not np.all(np.isfinite(ranges) & (ranges > 0)):
        raise ValueError("Set both ADC peak ranges in volts, e.g. (1., 1.).")
    return ranges


def _scatter_of_mean(values):
    return float(np.std(values, ddof=1)/np.sqrt(len(values)))


def fit_record(pairs, frequency_hz, sample_rate_hz, adc_ranges_v):
    """Return M=V_IN1/V_IN2, its complex standard error, IN2 peak V, and its standard error."""
    ranges = _ranges(adc_ranges_v)
    if not 0 < frequency_hz < sample_rate_hz / 2:
        raise ValueError("Tone must be within the recorded band.")
    if pairs.ndim != 2 or pairs.shape[1] != 2:
        raise ValueError("Expected simultaneous physical [IN1, IN2] samples.")
    n_windows = max(4, int(np.ceil(len(pairs)/65536)))
    edge_hz = min(frequency_hz, sample_rate_hz/2-frequency_hz)
    if len(pairs)//n_windows < 16 or (len(pairs)//n_windows - 1)*edge_hz/sample_rate_hz < 5:
        raise ValueError("Use a longer capture or move the tone farther from DC or Nyquist.")

    phasors = []
    start = 0
    for block in np.array_split(pairs, n_windows):
        # A common phase origin across windows allows averaging the two phasors
        # before division. This avoids dividing by noisy individual reference samples.
        angle = (2*np.pi*frequency_hz/sample_rate_hz)*(start+np.arange(len(block)))
        basis = np.column_stack((np.cos(angle), np.sin(angle), np.ones_like(angle)))
        weighted = basis.T*np.hanning(len(block))
        coefficients = np.linalg.solve(weighted @ basis, weighted @ block)
        phasors.append((coefficients[0] - 1j*coefficients[1])*ranges/8192)
        start += len(block)

    response, reference = np.array(phasors).T
    ref_mean = np.mean(reference)
    ref_peak = float(abs(ref_mean))
    # Prevent exact repeated quantization patterns from claiming infinite SNR.
    quant_v = ranges/(8192*np.sqrt(len(pairs)))
    ref_sem = max(_scatter_of_mean(reference), quant_v[1])
    if ref_peak <= 5*ref_sem:
        return complex(np.nan, np.nan), np.nan, ref_peak, ref_sem
    m = np.mean(response)/ref_mean
    residual = response - m*reference
    m_sem = max(_scatter_of_mean(residual), np.hypot(quant_v[0], abs(m)*quant_v[1]))/ref_peak
    return complex(m), float(m_sem), ref_peak, ref_sem


def sweep(ol, frequencies_hz, csv_path, *, role, amplitude_codes=32, adc_ranges_v=(1., 1.),
          duration_s=.004, settle_s=.025, repeats=3):
    """Save one complex physical IN1/IN2 ratio per tone. Mute only OUT2 on exit."""
    profile, mode = _active_path(ol)  # Check the running hardware before driving OUT2.
    if role not in ("split", "through", "closed"):
        raise ValueError("Choose split (same node), through (EQ calibration), or closed.")
    ranges = _ranges(adc_ranges_v)
    if repeats < 1 or int(repeats) != repeats or not np.isfinite(settle_s) or settle_s < 0:
        raise ValueError("Use a positive integer repeat count and nonnegative settling time.")
    repeats = int(repeats)
    if not 2 <= amplitude_codes <= 8191 or int(amplitude_codes) != amplitude_codes:
        raise ValueError("Select a positive drive of at least two peak DAC codes.")
    fields = ("schema", "routing_revision", "role", "profile", "eq_mode", "fcw", "frequency_hz", "amplitude_codes",
              "adc1_range_v", "adc2_range_v", "duration_s", "settle_s", "repeats", "accepted",
              "reference_peak_v", "reference_snr_min", "m_real", "m_imag", "m_sem", "reliable", "flags")
    rows = []
    try:
        with Path(csv_path).open("x", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for requested in frequencies_hz:
                if not np.isfinite(requested) or not 0 < requested < acquisition.SAMPLE_RATE_HZ/2:
                    raise ValueError("Tone must be below the 7.8125 MHz capture Nyquist limit.")
                if not np.isfinite(duration_s) or duration_s*min(requested, acquisition.SAMPLE_RATE_HZ/2-requested) < 21:
                    raise ValueError("Use at least 21 cycles per capture and avoid Nyquist.")
                if _active_path(ol) != (profile, mode):
                    raise RuntimeError("Profile or mode changed before the next tone.")
                actual = acquisition.set_tone(ol, requested, amplitude_codes)
                time.sleep(settle_s)
                accepted, errors, references, reference_snrs, flags = [], [], [], [], []
                for _ in range(repeats):
                    path_before = _active_path(ol)
                    pairs, status = acquisition.capture(ol, duration_s)
                    block_flags = []
                    if path_before != (profile, mode) or _active_path(ol) != (profile, mode):
                        block_flags.append("equalizer_path_changed")
                    if status["adc1_rail"]:
                        block_flags.append("IN1_rail")
                    if status["adc2_rail"]:
                        block_flags.append("IN2_rail")
                    if role != "split" and check_overlay(ol) & 1:
                        block_flags.append("equalizer_clip_latched")
                    m, sem, ref_v, ref_sem = fit_record(pairs, actual, status["sample_rate_hz"], ranges)
                    references.append(ref_v)
                    reference_snrs.append(ref_v/ref_sem)
                    if not np.isfinite(m):
                        block_flags.append("IN2_reference_below_5sem")
                    flags.extend(block_flags)
                    if not block_flags:
                        accepted.append(m)
                        errors.append(sem)
                m = complex(np.mean(accepted)) if accepted else complex(np.nan, np.nan)
                sem = np.linalg.norm(errors)/len(errors) if errors else np.nan
                if len(accepted) > 1:
                    sem = max(sem, _scatter_of_mean(accepted))
                if accepted and abs(m) <= 5*sem:
                    flags.append("tone_below_5sem")
                reliable = len(accepted) == repeats and not flags
                row = dict(schema=SCHEMA, routing_revision=ROUTING_REVISION, role=role, profile=profile, eq_mode=mode,
                           fcw=round(actual*2**32/acquisition.CLOCK_HZ), frequency_hz=actual,
                           amplitude_codes=amplitude_codes, adc1_range_v=ranges[0], adc2_range_v=ranges[1],
                           duration_s=duration_s, settle_s=settle_s, repeats=repeats, accepted=len(accepted),
                           reference_peak_v=np.mean(references), reference_snr_min=min(reference_snrs),
                           m_real=m.real, m_imag=m.imag, m_sem=sem, reliable=reliable,
                           flags="|".join(sorted(set(flags))))
                writer.writerow(row)
                handle.flush()
                rows.append(row)
                print(f"{actual/1e3:8.3f} kHz  {len(accepted)}/{repeats}  {row['flags'] or 'OK'}", flush=True)
                if "equalizer_path_changed" in flags:
                    raise RuntimeError("Profile or mode changed during sweep. The flagged point was saved.")
    finally:
        check_overlay(ol)
        acquisition.mute(ol)
    return rows


def _check_schema(row):
    if row.get("schema") != SCHEMA or str(row.get("routing_revision")) != str(ROUTING_REVISION):
        raise ValueError("Incompatible CSV routing/schema. Use this build's physical IN1/IN2 data.")
    if row.get("profile") not in PROFILES:
        raise ValueError("Missing or invalid filter profile.")
    word = int(row["fcw"])
    hz = float(row["frequency_hz"])
    if not 0 < word < 2**31 or not np.isfinite(hz) or abs(hz-word*acquisition.CLOCK_HZ/2**32) > 1.e-6:
        raise ValueError("Frequency does not match the DDS word.")


def read_calibration(path):
    """Read through rows keyed by exact DDS word; reject files from older routing."""
    points = {}
    with Path(path).open(newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"schema", "routing_revision", "m_real", "m_imag", "m_sem"} <= set(reader.fieldnames or ()):
            raise ValueError("Incompatible calibration CSV header.")
        for row in reader:
            _check_schema(row)
            fcw = int(row["fcw"])
            if row["role"] != "through" or fcw in points:
                raise ValueError("Expected one EQ-through reference per frequency.")
            for key in ("adc1_range_v", "adc2_range_v", "frequency_hz", "m_real", "m_imag", "m_sem"):
                row[key] = float(row[key])
            row["fcw"] = fcw
            row["reliable"] = row["reliable"].lower() == "true"
            points[fcw] = row
    return points


def normalize_point(row, calibration):
    """Closed H = T = Mclosed/Mthrough, S = 1-T, L = T/S. Split H = E = Msplit/Mthrough."""
    _check_schema(row)
    if row["role"] not in ("split", "closed"):
        raise ValueError("Normalize a split or closed row using a through calibration.")
    missing = complex(np.nan, np.nan)
    output = dict(H=missing, H_sem=np.nan, S=missing, L=missing, H_reliable=False,
                  S_reliable=False, L_reliable=False, flags=str(row["flags"]))
    ref = calibration.get(int(row["fcw"]))
    if ref is None:
        raise ValueError("Through sweep is missing this frequency; measure it at the same DDS word.")
    _check_schema(ref)
    if ref["role"] != "through" or int(row["fcw"]) != int(ref["fcw"]):
        raise ValueError("Through role and frequency must match the requested calibration.")
    if row["profile"] != ref["profile"]:
        raise ValueError("Repeat the through calibration with the same filter profile.")
    if row["eq_mode"] != ref["eq_mode"] or row["eq_mode"] not in ("bypass", "filter"):
        raise ValueError("Use a through acquired in the same active EQ mode.")
    for key in ("adc1_range_v", "adc2_range_v"):
        if float(row[key]) != float(ref[key]):
            raise ValueError("ADC gain range changed since the through; repeat the calibration.")
    den = complex(float(ref["m_real"]), float(ref["m_imag"]))
    den_sem = float(ref["m_sem"])
    num = complex(float(row["m_real"]), float(row["m_imag"]))
    if (str(ref["reliable"]).lower() != "true" or not np.isfinite(den) or
            not np.isfinite(den_sem) or den_sem < 0 or abs(den) <= 5*den_sem):
        output["flags"] = "|".join(filter(None, (output["flags"], "unresolved_through")))
        return output
    num_sem = float(row["m_sem"])
    if not np.isfinite(num) or not np.isfinite(num_sem) or num_sem < 0:
        return output
    h = num/den
    sem = np.hypot(num_sem, abs(h)*den_sem)/abs(den)
    ok = str(row["reliable"]).lower() == "true"
    output.update(H=h, H_sem=sem, H_reliable=ok and abs(h) > 5*sem)
    if row["role"] == "closed":
        s = 1-h
        # A small unresolved numerator can still establish S close to one.
        resolved_s = (ok or output["flags"] == "tone_below_5sem") and abs(s) > 5*sem
        output.update(S=s, S_reliable=resolved_s)
        if resolved_s and output["H_reliable"]:
            output.update(L=h/s, L_reliable=True)
        if not resolved_s:
            output["flags"] = "|".join(filter(None, (output["flags"], "S_unresolved")))
    return output
