"""Set the continuous IN1 → OUT1 equalizer and capture both ADCs during an OUT2 burst."""
from datetime import datetime, timezone
import time

import numpy as np

CLOCK_HZ = 125_000_000
SAMPLE_RATE_HZ = CLOCK_HZ / 8
MAX_PAIRS = (2**26 - 1) // 4
STATUS_ID = 0x52440200
MODES = ("mute", "bypass", "filter")


def check_overlay(ol):
    """Verify the register map and hardware revision before writing any controls."""
    if not ol.is_loaded():
        raise RuntimeError("The ringdown bit/HWH must be loaded.")
    for name in ("rd_tone", "rd_window", "rd_length", "rd_control", "rd_dma", "eq_control"):
        if name not in ol.ip_dict:
            raise RuntimeError(f"Missing {name}; load the matching ringdown overlay.")
    status = int(ol.rd_control.read(8))
    if status & 0xffffff00 != STATUS_ID:
        raise RuntimeError(f"Unexpected ringdown hardware ID: 0x{status:08x}")
    if not int(ol.eq_control.read(8)) & 8:
        raise RuntimeError("Missing IN1 → OUT1 routing marker.")
    return status


def read_mode(ol):
    """Read the applied IN1 → OUT1 mode from the FPGA."""
    check_overlay(ol)
    return (*MODES, "reserved")[(int(ol.eq_control.read(8)) >> 1) & 3]


def set_mode(ol, mode):
    """Select OUT1 mute, delay-matched bypass, or IIR with fast feedback open."""
    if mode not in MODES:
        raise ValueError(f"Choose an OUT1 mode from {MODES}.")
    check_overlay(ol)
    ol.eq_control.write(0, MODES.index(mode))


def plan(frequency_hz, amplitude_codes, pre_s=.0002, burst_s=.002, post_s=.002):
    if not np.isfinite(frequency_hz) or not 0 < frequency_hz < SAMPLE_RATE_HZ / 2:
        raise ValueError("Drive frequency must be positive and below ADC-pair Nyquist.")
    fcw = round(frequency_hz * 2**32 / CLOCK_HZ)
    if fcw == 0 or int(amplitude_codes) != amplitude_codes or not 0 <= amplitude_codes <= 8191:
        raise ValueError("Use a nonzero frequency word and 0..8191 peak DAC codes.")
    durations = np.array([pre_s, burst_s, post_s], dtype=float)
    if not np.all(np.isfinite(durations)) or np.any(durations <= 0):
        raise ValueError("Give positive pre-burst, burst and post-burst durations.")
    npre, non, npost = [round(seconds * SAMPLE_RATE_HZ) for seconds in durations]
    n = npre + non + npost
    if min(npre, non, npost) < 1 or n > MAX_PAIRS:
        raise ValueError(f"Window must use 1..{MAX_PAIRS:,} total pairs and at least one per segment.")
    return dict(sample_rate_hz=SAMPLE_RATE_HZ, frequency_hz=fcw * CLOCK_HZ / 2**32,
                frequency_word=fcw, amplitude_codes=int(amplitude_codes), pre_samples=npre,
                burst_samples=non, post_samples=npost, samples=n)


def _dma_reset(dma):
    dma.write(0x30, 4)
    deadline = time.monotonic() + 1
    while dma.read(0x30) & 4:
        if time.monotonic() > deadline:
            raise TimeoutError("Ringdown S2MM reset timed out.")
        time.sleep(.0001)


def capture(ol, frequency_hz, amplitude_codes, *, pre_s=.0002, burst_s=.002, post_s=.002):
    """Return (samples x 2) signed ADC counts and timing/status. OUT2 ends at zero.

    The FPGA clocks the ADC window and the OUT2 gate from a single arm edge.
    Python boots the receive DMA before that edge, then polls only for completion.
    """
    from pynq import MMIO, allocate
    p = plan(frequency_hz, amplitude_codes, pre_s, burst_s, post_s)
    p["eq_mode"] = read_mode(ol)
    dma = MMIO(ol.ip_dict["rd_dma"]["phys_addr"], 4096)
    ctl = ol.rd_control
    ctl.write(0, 0)
    _dma_reset(dma)
    held = vars(ol).pop("_ringdown_dma_buffer", None)
    if held is not None:
        held.freebuffer()
    if int(ctl.read(8)) & 3:
        raise RuntimeError("Recorder did not return to disarmed idle.")
    ol.rd_tone.write(0, p["frequency_word"])
    ol.rd_tone.write(8, p["amplitude_codes"])
    ol.rd_window.write(0, p["pre_samples"])
    ol.rd_window.write(8, p["burst_samples"])
    ol.rd_length.write(0, p["samples"])
    buf = allocate(shape=(p["samples"], 2), dtype=np.int16)
    vars(ol)["_ringdown_dma_buffer"] = buf  # keep pinned if a hardware reset fails
    safe_to_free = False
    try:
        dma.write(0x30, 1)
        deadline = time.monotonic() + 1
        while dma.read(0x34) & 1:
            if time.monotonic() > deadline:
                raise TimeoutError("S2MM receive channel did not start.")
            time.sleep(.0001)
        dma.write(0x48, int(buf.physical_address))
        dma.write(0x58, int(buf.nbytes))
        p["capture_utc"] = datetime.now(timezone.utc).isoformat()
        ctl.write(0, 1)
        deadline = time.monotonic() + p["samples"] / SAMPLE_RATE_HZ + 1
        while True:
            sr = int(dma.read(0x34))
            status = int(ctl.read(8))
            if sr & 0x70 or status & 4:
                raise RuntimeError(f"Noncontiguous ringdown record. DMA 0x{sr:08x}, status 0x{status:08x}")
            if (status & 1) and (sr & 2) and (sr & 0x1000):
                break
            if time.monotonic() > deadline:
                raise TimeoutError(f"Acquisition timed out. DMA 0x{sr:08x}, status 0x{status:08x}")
            time.sleep(.0004)
        if dma.read(0x58) != buf.nbytes:
            raise RuntimeError("DMA received an unexpected number of bytes.")
        safe_to_free = True
        buf.invalidate()
        pairs = np.array(buf, copy=True)
        p.update(adc1_rail=bool(status & 8), adc2_rail=bool(status & 16),
                 eq_clipped=bool(ol.eq_control.read(8) & 1),
                 hardware_status=status, gate_off_sample=p["pre_samples"] + p["burst_samples"])
    except BaseException:
        try:
            ctl.write(0, 0)
        finally:
            _dma_reset(dma)
            safe_to_free = True
        raise
    finally:
        try:
            ctl.write(0, 0)
        finally:
            if safe_to_free:
                buf.freebuffer()
                vars(ol).pop("_ringdown_dma_buffer", None)
    return pairs, p
