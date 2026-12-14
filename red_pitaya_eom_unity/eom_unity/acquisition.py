"""OUT2 probe and paired ADC acquisition via the v1.1 FRA hardware. Adapted from rp_eom.py."""
from datetime import datetime, timezone
import time
import numpy as np

CLOCK_HZ = 125_000_000
SAMPLE_RATE_HZ = CLOCK_HZ / 8
MAX_PAIRS = ((1 << 26) - 1) // 4


def check_overlay(ol):
    """Read the running filter ID. Bits 15:6 must be 0x358 for this release."""
    if not ol.is_loaded() or "falc_control" not in ol.ip_dict:
        raise RuntimeError("Attach to the loaded EOM unity bitstream and matching HWH.")
    word = int(ol.falc_control.read(8))
    if (word & 0xffc0) != 0xd600:
        raise RuntimeError(f"Expected EOM unity signature 0xd600, read 0x{word:04x}.")
    return word


def set_tone(ol, drive_hz, amplitude_codes):
    """Drive OUT2 in peak DAC codes. Zero mutes OUT2."""
    check_overlay(ol)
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
    check_overlay(ol)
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
    check_overlay(ol)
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

