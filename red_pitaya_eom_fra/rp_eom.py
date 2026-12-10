"""Drive OUT1 and record simultaneous IN1 drive and IN2 mixer IF on a STEMlab."""
import csv
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from eom_demod import analyze_block


CLOCK_HZ = 125_000_000
SAMPLE_RATE_HZ = CLOCK_HZ / 8
MAX_PAIRS = ((1 << 26) - 1) // 4


def set_tone(ol, drive_hz, amplitude_codes):
    """Continuous OUT1 sine, amplitude in peak DAC codes. Zero mutes OUT1."""
    if not np.isfinite(drive_hz) or not 0 < drive_hz < CLOCK_HZ / 2:
        raise ValueError("Drive must lie between DC and DAC Nyquist.")
    if int(amplitude_codes) != amplitude_codes or not 0 <= amplitude_codes <= 8191:
        raise ValueError("amplitude_codes must be an integer in 0..8191.")
    word = round(drive_hz / CLOCK_HZ * 2**32)
    if not 0 < word < 2**31:
        raise ValueError("Requested frequency rounds to DC or Nyquist.")
    ol.fra_tone.write(0x00, word)
    ol.fra_tone.write(0x08, int(amplitude_codes))
    return word * CLOCK_HZ / 2**32


def mute(ol):
    ol.fra_tone.write(0x08, 0)


def _reset_dma(dma):
    # Reset this overlay's receive DMA and its stream FIFO. Polling is bounded.
    dma.write(0x30, 4)
    deadline = time.monotonic() + 0.5
    while dma.read(0x30) & 4:
        if time.monotonic() > deadline:
            raise TimeoutError("EOM capture DMA reset did not complete.")
        time.sleep(0.0001)


def capture(ol, duration_s=0.008):
    """Return a contiguous (N,2) int16 array in ADC counts plus capture diagnostics."""
    from pynq import MMIO, allocate

    if not np.isfinite(duration_s) or duration_s <= 0:
        raise ValueError("duration_s must be positive and finite.")
    n = round(duration_s * SAMPLE_RATE_HZ)
    if not 1 <= n <= MAX_PAIRS:
        raise ValueError(f"Select 1..{MAX_PAIRS:,} pairs (at most {MAX_PAIRS/SAMPLE_RATE_HZ:.8f} s).")
    dma = MMIO(ol.ip_dict["fra_dma"]["phys_addr"], 0x1000)
    ol.fra_capture.write(0, 0)
    _reset_dma(dma)
    # In the rare event that a previous DMA could not be reset, its buffer was
    # preserved. This successful reset makes it safe to release that allocation.
    held = vars(ol).pop("_eom_pending_dma_buffer", None)
    if held is not None:
        held.freebuffer()
    buf = allocate(shape=(n, 2), dtype=np.int16)
    vars(ol)["_eom_pending_dma_buffer"] = buf
    dma_stopped = False
    try:
        ol.fra_length.write(0, n)
        dma.write(0x30, 1)
        start_deadline = time.monotonic() + 0.5
        while dma.read(0x34) & 1:  # HALTED must fall before LENGTH is written.
            if time.monotonic() > start_deadline:
                raise TimeoutError("EOM receive DMA did not start.")
            time.sleep(0.0001)
        address = int(buf.physical_address)
        dma.write(0x48, address)
        dma.write(0x58, n * 4)
        start_utc = datetime.now(timezone.utc).isoformat()
        ol.fra_capture.write(0, 1)
        deadline = time.monotonic() + n / SAMPLE_RATE_HZ + 1.0
        while True:
            sr = dma.read(0x34)
            status = ol.fra_capture.read(0x08)
            if sr & 0x70:
                raise RuntimeError(f"EOM receive DMA error, S2MM_DMASR=0x{sr:08x}.")
            if status & 4:
                raise RuntimeError("Dropped ADC pairs during capture; the record has a time gap.")
            if status & 1 and sr & 2 and sr & (1 << 12):
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"EOM capture timed out, DMA=0x{sr:08x}, capture=0x{status:x}.")
            time.sleep(0.0004)
        if dma.read(0x58) != n * 4:
            raise RuntimeError("DMA byte count differs from the programmed capture length.")
        dma_stopped = True
        buf.invalidate()
        pairs = np.array(buf, copy=True)
    except BaseException:
        try:
            ol.fra_capture.write(0, 0)
        finally:
            _reset_dma(dma)
            dma_stopped = True
        raise
    finally:
        try:
            ol.fra_capture.write(0, 0)
        finally:
            if dma_stopped:
                buf.freebuffer()
                vars(ol).pop("_eom_pending_dma_buffer", None)
    return pairs, dict(sample_rate_hz=SAMPLE_RATE_HZ, capture_start_utc=start_utc,
                       adc1_rail=bool(status & 8), adc2_rail=bool(status & 16))


def measure(ol, drive_hz, *, duration_s=0.008, if_hz=2e6, beat_above_lo=True,
            adc_ranges_v=(1.0, 1.0)):
    """Measure the currently running tone. drive_hz is the actual set_tone() readout."""
    ranges = np.asarray(adc_ranges_v, dtype=float)
    if ranges.shape != (2,) or not np.all(np.isfinite(ranges) & (ranges > 0)):
        raise ValueError("Set adc_ranges_v to the two positive peak input ranges in volts.")
    pairs, meta = capture(ol, duration_s)
    # The board has 512 MiB of DDR. A long capture fits as packed int16;
    # fit it in windows so the floating-point FIR/least-squares temporaries fit too.
    # In the sweep band all windows span many cycles. Ratios share the physical
    # drive-phase reference, even though each fit uses a local time origin.
    windows = max(1, int(np.ceil(len(pairs)/(0.016*SAMPLE_RATE_HZ))))
    results = []
    for block in np.array_split(pairs, windows):
        r = analyze_block(block[:, 0] * (ranges[0] / 8192), block[:, 1] * (ranges[1] / 8192),
                          SAMPLE_RATE_HZ, drive_hz, if_hz=if_hz, beat_above_lo=beat_above_lo)
        results.append(r)
    result = results[0].copy()
    if windows > 1:
        result["flags"] = sorted(set(flag for r in results for flag in r["flags"]))
        for key in ("h_freq_hz_per_v", "h_phase_rad_per_v", "drive_peak_v", "if_peak_v",
                    "measured_if_hz", "drive_residual_rms_v"):
            result[key] = np.mean([r[key] for r in results])
        result["if_min_fraction"] = min(r["if_min_fraction"] for r in results)
        result["phase_residual_rms_rad"] = np.sqrt(np.mean([r["phase_residual_rms_rad"]**2 for r in results]))
        first, last = results[0], results[-1]
        result["if_drift_hz"] = (last["measured_if_hz"] - first["measured_if_hz"] +
                                 0.5 * (last["if_drift_hz"] + first["if_drift_hz"]))
    for key in ("adc1_rail", "adc2_rail"):
        if meta[key]:
            result["flags"].append(key)
    if result["flags"]:
        result.update(valid=False, h_phase_rad_per_v=complex(np.nan, np.nan),
                      h_freq_hz_per_v=complex(np.nan, np.nan))
    return dict(result, **meta)


def sweep(ol, frequencies_hz, csv_path, *, amplitude_codes, repeats=3, settle_s=0.05,
          duration_s=0.008, if_hz=2e6, beat_above_lo=True, adc_ranges_v=(1.0, 1.0)):
    """Save one row per repeat, including rejected records. Always mute OUT1 on exit."""
    if int(repeats) != repeats or repeats < 1 or not np.isfinite(settle_s) or settle_s < 0:
        raise ValueError("Use a positive integer repeat count and a nonnegative settling time.")
    fields = ("frequency_hz", "repeat", "valid", "flags", "fm_real_hz_per_v",
              "fm_imag_hz_per_v", "phase_real_rad_per_v", "phase_imag_rad_per_v",
              "drive_peak_v", "if_peak_v", "measured_if_hz", "if_drift_hz",
              "phase_residual_rms_rad", "amplitude_codes", "adc1_range_v", "adc2_range_v",
              "beat_above_lo", "if_center_hz", "duration_s", "settle_s", "capture_start_utc")
    path = Path(csv_path)
    with path.open("x", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        try:
            for frequency_hz in frequencies_hz:
                actual = set_tone(ol, frequency_hz, amplitude_codes)
                time.sleep(settle_s)
                gains = []
                reasons = set()
                for i in range(int(repeats)):
                    r = measure(ol, actual, duration_s=duration_s, if_hz=if_hz,
                                beat_above_lo=beat_above_lo, adc_ranges_v=adc_ranges_v)
                    h, p = r["h_freq_hz_per_v"], r["h_phase_rad_per_v"]
                    if r["valid"]:
                        gains.append(h)
                    reasons.update(r["flags"])
                    row = dict(frequency_hz=actual, repeat=i+1, flags=" | ".join(r["flags"]),
                               fm_real_hz_per_v=h.real, fm_imag_hz_per_v=h.imag,
                               phase_real_rad_per_v=p.real, phase_imag_rad_per_v=p.imag,
                               amplitude_codes=amplitude_codes, adc1_range_v=adc_ranges_v[0],
                               adc2_range_v=adc_ranges_v[1], beat_above_lo=beat_above_lo,
                               if_center_hz=if_hz, duration_s=duration_s, settle_s=settle_s)
                    for key in ("valid", "drive_peak_v", "if_peak_v", "measured_if_hz",
                                "if_drift_hz", "phase_residual_rms_rad", "capture_start_utc"):
                        row[key] = r[key]
                    writer.writerow(row)
                    handle.flush()
                hmean = np.mean(gains) if gains else complex(np.nan, np.nan)
                print(f"{actual/1e3:9.3f} kHz   {abs(hmean)/1e6:6.3f} MHz/V   "
                      f"{np.angle(hmean, deg=True):7.1f} deg   {len(gains)}/{repeats} valid  "
                      + ", ".join(sorted(reasons)), flush=True)
        finally:
            mute(ol)
    return path
