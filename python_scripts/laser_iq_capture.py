"""Shared long I/Q recorder for the B0 acquisition build with monitor extension.

No acquisition, DAC, RFDC or NCO settings are written. One input can be recorded
at a time: ADC224/3 (channel 0) or ADC225/1 (channel 1), after the existing DDC
and FIR, before CORDIC/amplitude gating/frequency averaging. Works while the
acquisition output is muted. The original transport/intensity DMAs are separate.
"""
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

HELPER_VERSION = '2026-12-06.IQ1'
FABRIC_CLOCK_HZ = 245_760_000.0
ADC_SAMPLE_RATE_HZ = 1_966_080_000.0
MAX_SAMPLES = (2**26 - 1) // 8  # DMA byte-count register; 8 bytes per complex sample.


def plan(samples=1048576, decimation_log2=5):
    """Memory and time for one uninterrupted record (no concatenated DMA blocks)."""
    if not isinstance(samples, int) or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError(f'samples must be an integer in [1, {MAX_SAMPLES}].')
    if not isinstance(decimation_log2, int) or not 0 <= decimation_log2 <= 16:
        raise ValueError('decimation_log2 must be an integer in [0, 16].')
    rate = FABRIC_CLOCK_HZ / 2**decimation_log2
    return dict(samples=samples, decimation_log2=decimation_log2,
                sample_rate_hz=rate, duration_s=samples/rate,
                dma_bytes=8*samples, dma_bytes_per_s=8*rate)


def _settings(ol, channel):
    prefix = 'pll_' if channel == 0 else 'pll2_'
    names = ('frequency', 'control', 'acquisition', 'tracking', 'scan', 'sweep',
             'direct', 'iir', 'iir_feed', 'iir_pole')
    return {name: [int(getattr(ol, prefix+name).read(0)),
                   int(getattr(ol, prefix+name).read(8))] for name in names}


def capture_iq(ol, samples=1048576, *, decimation_log2=5, channel=0,
               timeout_s=None, save_path=None):
    """Arm DMA first, capture, validate, optionally save an NPZ, and disarm.

    Returns float32 i_adc_counts/q_adc_counts, retaining the hardware's 8
    fractional bits, sample_rate_hz, decimation_log2, channel, metadata_json.
    NPZ metadata includes NCO words, settings before/after and monitor status.

    D=4: 15.36 MS/s, 123 MB/s; D=5: 7.68 MS/s, 61.4 MB/s.
    7,680,000 samples at D=5 gives one second and uses 61.44 MB DMA memory.
    D=0 requires 1.97 GB/s and is not recommended. DDR bandwidth is shared:
    dropped samples cause rejection, never an apparently valid compressed time
    axis. Boxcar averaging has weak alias rejection; use D=4/5 for MHz dynamics
    and repeat at another rate. Larger D can average rotating I/Q toward zero.
    Separate records have acquisition gaps and must not be concatenated.
    """
    import numpy as np
    from pynq import allocate

    timing = plan(samples, decimation_log2)
    if channel not in (0, 1):
        raise ValueError('channel must be 0 (ADC224/3) or 1 (ADC225/1).')
    if not hasattr(ol, 'laser_iq_control') or not hasattr(ol, 'laser_iq_dma'):
        raise ValueError('This bit/HWH has no shared laser recorder. Load the matching LASER_IQ_CAPTURE pair.')
    monitor, dma = ol.laser_iq_control, ol.laser_iq_dma
    if (monitor.read(8) >> 4) & 15 != 1:
        raise ValueError('I/Q record format mismatch; use the matching helper and HWH.')
    prefix = 'pll_' if channel == 0 else 'pll2_'
    if getattr(ol, prefix+'acquisition_status').read(8) >> 24 != 0xB0:
        raise ValueError('This recorder helper requires B0 acquisition firmware.')
    if monitor.read(0) & 1:
        raise RuntimeError('The shared recorder is already armed; do not capture from two notebooks at once.')
    if timeout_s is None:
        timeout_s = timing['duration_s'] + 5.0
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError('timeout_s must be positive and finite.')
    if save_path is not None:
        save_path = Path(save_path)
        if save_path.suffix != '.npz':
            raise ValueError('save_path must end in .npz.')
        if not save_path.parent.is_dir():
            raise ValueError('Create the save_path parent directory before capture.')
    before = _settings(ol, channel)
    if before['control'][0] & 8:
        raise ValueError('Selected laser DDC is held in clear/reset.')
    buffer = allocate(shape=(samples, 2), dtype=np.int32)
    transfer_started = False
    try:
        # arm=0 keeps only the recorder FIFO empty; it does not reset the laser.
        monitor.write(0, 0)
        dma.recvchannel.transfer(buffer)
        transfer_started = True
        start_utc = datetime.now(timezone.utc).isoformat()
        monitor.write(0, (samples << 8) | (channel << 6) | (decimation_log2 << 1) | 1)
        deadline = time.monotonic() + timeout_s
        while not dma.recvchannel.idle:
            if dma.mmio.read(0x34) & 0x70:
                raise RuntimeError('I/Q DMA transfer fault.')
            if time.monotonic() >= deadline:
                raise TimeoutError('I/Q capture timed out; check RF clocks and DMA.')
            time.sleep(0.001)
        dma.recvchannel.wait()  # Driver completion and cache invalidation.
        transfer_started = False
        status = int(monitor.read(8))
        if status & 12 or not status & 2 or status >> 8 != samples:
            raise RuntimeError(f'Invalid I/Q record, status=0x{status:08x}: '
                               'bit2=lost samples, bit3=invalid source. Increase D for DDR overflow.')
        after = _settings(ol, channel)
        if before['frequency'] != after['frequency']:
            raise RuntimeError('NCO settings changed during I/Q capture; phase record is not stationary.')
        word = ((before['frequency'][1] & 65535) << 32) | before['frequency'][0]
        if word & (1 << 47):
            word -= 1 << 48
        metadata = dict(helper_version=HELPER_VERSION, capture_start_utc=start_utc,
                        channel=channel, adc='224/3' if channel == 0 else '225/1',
                        monitor_status=status, reference_alias_hz=word*ADC_SAMPLE_RATE_HZ/2**48,
                        settings_before=before, settings_after=after,
                        settings_changed=before != after, **timing)
        result = dict(i_adc_counts=np.array(buffer[:, 1], dtype=np.float32)/256,
                      q_adc_counts=np.array(buffer[:, 0], dtype=np.float32)/256,
                      sample_rate_hz=timing['sample_rate_hz'], decimation_log2=decimation_log2,
                      channel=channel, metadata_json=json.dumps(metadata))
    finally:
        monitor.write(0, 0)
        if transfer_started:
            # Stop the dedicated receiver before releasing DMA-owned memory.
            dma.recvchannel.stop()
            dma.recvchannel.start()
        buffer.freebuffer()
    if save_path is not None:
        np.savez_compressed(save_path, **result)
        print('Saved:', save_path.resolve(), flush=True)
    return result


def phase_response(record, modulation_hz, *, drive_peak_V=None):
    """Fit phase = offset + drift*t + a*cos(w*t) + b*sin(w*t).

    For a measured sinusoidal drive with peak amplitude V, |Knu|=f*phase_peak/V
    in Hz/V. This is the response with whatever loops remained closed during
    acquisition, not automatically the bare EOM response. Drive phase/timing
    is not recorded, so the fit does not measure actuator phase lag.
    Unwrapping requires intersample phase motion <pi and adequate RF amplitude.
    """
    import numpy as np
    if not math.isfinite(modulation_hz) or modulation_hz <= 0:
        raise ValueError('modulation_hz must be positive.')
    fs = float(record['sample_rate_hz'])
    if modulation_hz >= fs/2:
        raise ValueError('Modulation must be below the capture Nyquist frequency.')
    if drive_peak_V is not None and (not math.isfinite(drive_peak_V) or drive_peak_V <= 0):
        raise ValueError('drive_peak_V must be positive when supplied.')
    z = np.asarray(record['i_adc_counts'], dtype=float) + 1j*np.asarray(record['q_adc_counts'], dtype=float)
    if z.size < 16 or z.size/fs*modulation_hz < 10:
        raise ValueError('Record at least ten modulation cycles and sixteen samples.')
    amplitude = np.abs(z)
    phase = np.unwrap(np.angle(z))
    t = (np.arange(z.size)-(z.size-1)/2)/fs
    # Scale drift column to avoid poor conditioning for very short records.
    duration = z.size/fs
    basis = np.column_stack((np.ones(z.size), t/duration,
                             np.cos(2*np.pi*modulation_hz*t), np.sin(2*np.pi*modulation_hz*t)))
    coeff, _, _, _ = np.linalg.lstsq(basis, phase, rcond=None)
    peak = float(np.hypot(coeff[2], coeff[3]))
    residual = phase - basis@coeff
    result = dict(modulation_hz=float(modulation_hz), phase_peak_rad=peak,
                  frequency_peak_hz=modulation_hz*peak,
                  residual_phase_rms_rad=float(np.std(residual)),
                  mean_frequency_offset_hz=float(coeff[1]/duration/(2*np.pi)),
                  amplitude_p01_adc_counts=float(np.percentile(amplitude, 1)),
                  amplitude_median_adc_counts=float(np.median(amplitude)),
                  max_phase_step_rad=float(np.max(np.abs(np.angle(z[1:]*np.conj(z[:-1]))))))
    if drive_peak_V is not None:
        result['frequency_gain_hz_per_V'] = modulation_hz*peak/drive_peak_V
    return result
