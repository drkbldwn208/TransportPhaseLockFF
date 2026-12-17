"""Record the transport PI input on the same accepted start as the DMA7 ramp.

    import transport_phase_capture as cap
    shot = cap.arm(ol, duration_s=0.190)
    # Queue/arm the transport reference separately, then send its TTL.
    phase_rad = cap.collect(ol, shot, timeout_s=5)
    frequency_hz, psd_rad2_per_hz, rms_rad = cap.phase_psd(phase_rad)

The recorder only writes transport_phase_control and the DMA5 receiver.
Keep one owner of these blocks. Call cancel(ol, shot) for a skipped shot.
Turn off diagnostic error injection before measuring intrinsic residuals.
Phase is 2*reference - beat, in the same orientation and unwrap mode used
by the FPGA. Avoid a wrapped discontinuity within the averaging window.
"""

import math
import time

import numpy as np


FABRIC_HZ = 245_760_000
SAMPLE_RATE_HZ = FABRIC_HZ // 32
# Centre of clocks 0..93 and lanes 0..7 at the PI tap, before other loop delays.
FIRST_SAMPLE_S = (46.5 + 3.5 / 8) / FABRIC_HZ
MAX_SAMPLES = (1 << 24) - 1  # 24-bit length, 4 bytes per word, 26-bit DMA length
RAD_PER_CODE = 2 * np.pi / (1 << 22)


def arm(ol, duration_s=0.190):
    """Queue the S2MM buffer before enabling capture. This does not arm DMA7."""
    from pynq import allocate

    if not math.isfinite(duration_s) or not 0 < duration_s <= MAX_SAMPLES / SAMPLE_RATE_HZ:
        raise ValueError(f"Duration must be positive and at most {MAX_SAMPLES/SAMPLE_RATE_HZ:.9f} s.")
    samples = round(duration_s * SAMPLE_RATE_HZ)
    if samples < 1:
        raise ValueError("Requested duration is shorter than one sample.")
    gpio, dma = ol.transport_phase_control, ol.axi_dma_5
    if gpio.read(0) & 1 or gpio.read(8) & 3:
        raise RuntimeError("Phase recorder is armed or busy. Collect or cancel that shot first.")
    if dma.mmio.read(0x34) & 0x70:
        raise RuntimeError("DMA5 has a receive fault. Recover it before arming a new shot.")
    rx = dma.recvchannel
    if not rx.running:
        rx.start()
    try:
        buffer = allocate(shape=(samples,), dtype=np.int32)
    except (MemoryError, RuntimeError) as exc:
        raise MemoryError(f"Could not allocate {4*samples/2**20:.2f} MiB of DMA memory.") from exc

    shot = dict(buffer=buffer, samples=samples, received=False)
    try:
        rx.transfer(buffer)
    except (KeyboardInterrupt, SystemExit):
        cancel(ol, shot)
        raise
    except Exception:
        buffer.freebuffer()
        raise
    try:
        gpio.write(0, (samples << 8) | 1)
    except BaseException:
        cancel(ol, shot)
        raise
    return shot


def cancel(ol, shot):
    """Cancel a pending trigger or allow a started packet to drain before freeing it."""
    if shot["buffer"] is None:
        return
    gpio, dma = ol.transport_phase_control, ol.axi_dma_5
    gpio.write(0, 0)
    if not shot["received"]:
        rx = dma.recvchannel
        if gpio.read(8) & 6:  # Triggered, possibly with a tail still in the FIFO.
            deadline = time.monotonic() + shot["samples"] / SAMPLE_RATE_HZ + 0.5
            while not rx.idle and time.monotonic() < deadline:
                if dma.mmio.read(0x34) & 0x70:
                    break
                time.sleep(0.001)
        # Stop exactly this receiver before releasing DMA-owned memory.
        rx.stop()
    shot["buffer"].freebuffer()
    shot["buffer"] = None


def collect(ol, shot, timeout_s=5.0):
    """Return signed phase in radians. Reject any data loss or partial DMA transfer.

    Timeout starts at this call. A trigger racing a timeout can take one extra
    record length to drain. The returned NumPy array is independent of DMA memory.
    """
    if shot["buffer"] is None:
        raise RuntimeError("This capture has already been collected or cancelled.")
    dma = ol.axi_dma_5
    rx = dma.recvchannel
    try:
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be finite and positive.")
        deadline = time.monotonic() + timeout_s
        while not rx.idle:
            if dma.mmio.read(0x34) & 0x70:
                raise RuntimeError("DMA5 reported a receive fault.")
            if time.monotonic() >= deadline:
                raise TimeoutError("Phase capture timed out. Check DMA7 ARM and the ramp trigger.")
            time.sleep(0.001)
        rx.wait()  # Complete the driver transfer and invalidate cache.
        shot["received"] = True
        status = int(ol.transport_phase_control.read(8))
        samples = shot["samples"]
        if status != ((samples << 8) | 4) or rx.transferred != 4*samples:
            raise RuntimeError(f"Invalid phase record, status=0x{status:08x}, "
                               f"{rx.transferred}/{4*samples} bytes. Bit 3 indicates "
                               "loss, bit 4 interruption, bit 5 invalid length.")
        phase_rad = np.array(shot["buffer"], dtype=np.float64)
        phase_rad *= RAD_PER_CODE
        return phase_rad
    finally:
        cancel(ol, shot)


def phase_psd(phase_rad):
    """One-sided spectrum in rad²/Hz and RMS in rad, with only the mean removed.

    A rectangular window preserves exact total variance. Resolution is 1/duration.
    Deterministic ramp residuals, drift and slips all contribute to this result.
    To analyse a specific segment pass a contiguous slice. No compensation is
    applied for the recorder's sinc³ rolloff (about -0.18 dB at 500 kHz).
    """
    phase = np.asarray(phase_rad, dtype=np.float64)
    if phase.ndim != 1 or phase.size < 2 or not np.all(np.isfinite(phase)):
        raise ValueError("Pass a finite one-dimensional phase record of at least two samples.")
    n = phase.size
    spectrum = np.fft.rfft(phase - phase.mean())
    psd = np.abs(spectrum)**2 / (SAMPLE_RATE_HZ * n)
    psd[1:] *= 2
    if n % 2 == 0:
        psd[-1] *= 0.5  # Nyquist has no distinct negative-frequency partner.
    rms_rad = np.sqrt(psd.sum() * SAMPLE_RATE_HZ / n)
    return np.fft.rfftfreq(n, 1 / SAMPLE_RATE_HZ), psd, float(rms_rad)
