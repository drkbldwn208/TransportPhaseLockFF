"""Check the PYNQ register and buffer sequence on a host with no board attached."""
import csv
from itertools import count
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rp_eom as rp


class DMABuffer(np.ndarray):
    physical_address = 0x01234000

    def __new__(cls, shape, dtype):
        buf = np.zeros(shape, dtype=dtype).view(cls)
        buf.invalidated = False
        buf.freed = False
        return buf

    def invalidate(self):
        self.invalidated = True

    def freebuffer(self):
        assert not self.freed
        self.freed = True
        self.fill(-333)  # a returned copy must survive recycling of the DMA memory


@pytest.fixture
def board(monkeypatch):
    # Four little-endian AXI words, each with IN1[15:0] and IN2[31:16].
    words = np.array([0xfffe0001, 0x0004fffd, 0x1fffe000, 0xe0001fff], dtype="<u4")
    allocs, events = [], []
    dma = Mock()
    overlay = SimpleNamespace(fra_tone=Mock(), fra_capture=Mock(), fra_length=Mock(),
                              ip_dict={"fra_dma": {"phys_addr": 0x40400000}})
    registers = {0x30: 0, 0x34: 0x1002, 0x58: words.nbytes}

    def allocate(shape, dtype):
        buf = DMABuffer(shape, dtype)
        allocs.append(buf)
        return buf

    def dma_write(offset, value):
        events.append(("dma", offset, value))
        if offset == 0x58:
            assert value == allocs[-1].nbytes
            allocs[-1].view("<u4").ravel()[:] = words

    def gpio_write(offset, value):
        events.append(("arm", offset, value))

    dma.write.side_effect = dma_write
    dma.read.side_effect = registers.__getitem__
    overlay.fra_capture.write.side_effect = gpio_write
    overlay.fra_capture.read.return_value = 1
    mmio = Mock(return_value=dma)
    monkeypatch.setitem(sys.modules, "pynq", SimpleNamespace(MMIO=mmio, allocate=allocate))
    return SimpleNamespace(ol=overlay, dma=dma, regs=registers, allocs=allocs, events=events,
                           mmio=mmio, duration_s=len(words) / rp.SAMPLE_RATE_HZ)


def test_packing_and_completion(board):
    # Wait until the data mover is idle with IOC *and* the source has sent TLAST.
    states = iter([0x0001, 0, 0x0002, 0x1000, 0x1002, 0x1002])
    board.dma.read.side_effect = lambda offset: next(states) if offset == 0x34 else board.regs[offset]
    board.ol.fra_capture.read.side_effect = [1, 1, 2, 0x19]
    pairs, meta = rp.capture(board.ol, board.duration_s)
    assert pairs.dtype == np.int16 and pairs.flags.c_contiguous
    np.testing.assert_array_equal(pairs, [[1, -2], [-3, 4], [-8192, 8191], [8191, -8192]])
    assert meta["sample_rate_hz"] == 15_625_000 and meta["adc1_rail"] and meta["adc2_rail"]
    assert board.allocs[0].freed and board.allocs[0].invalidated
    board.mmio.assert_called_once_with(0x40400000, 0x1000)
    board.ol.fra_length.write.assert_called_once_with(0, 4)
    assert board.events == [
        ("arm", 0, 0), ("dma", 0x30, 4), ("dma", 0x30, 1),
        ("dma", 0x48, DMABuffer.physical_address), ("dma", 0x58, 16),
        ("arm", 0, 1), ("arm", 0, 0),
    ]
    assert board.ol.fra_capture.read.call_args_list == [call(8)] * 4


@pytest.mark.parametrize("fault", ["short", "overflow", "dma_error", "timeout"])
def test_bad_record_aborts_resets_and_can_rearm(board, fault, monkeypatch):
    if fault == "short":
        board.regs[0x58] -= 4
    elif fault == "overflow":
        board.ol.fra_capture.read.return_value = 0x06
    elif fault == "dma_error":
        board.regs[0x34] = 0x40
    else:
        board.regs[0x34] = 2  # idle without IOC
        monkeypatch.setattr(rp, "time", SimpleNamespace(
            monotonic=count().__next__, sleep=lambda _: None))
    with pytest.raises((RuntimeError, TimeoutError)):
        rp.capture(board.ol, board.duration_s)
    assert board.allocs[0].freed and not board.allocs[0].invalidated
    assert board.events.count(("dma", 0x30, 4)) == 2  # pre-arm and post-error
    assert board.events[-1] == ("arm", 0, 0)
    board.regs.update({0x58: 16, 0x34: 0x1002})
    board.ol.fra_capture.read.return_value = 1
    pairs, _ = rp.capture(board.ol, board.duration_s)
    assert pairs[1].tolist() == [-3, 4] and all(buf.freed for buf in board.allocs)


def test_failed_recovery_holds_memory_until_confirmed_reset(board):
    board.ol.fra_capture.read.return_value = 4
    # The first reset succeeds. Simulate losing register access while resetting
    # the errored DMA. Its destination must remain allocated across the failure.
    control_reads = iter([0, OSError("lost MMIO")])

    def read(offset):
        if offset == 0x30:
            result = next(control_reads)
            if isinstance(result, Exception):
                raise result
            return result
        return board.regs[offset]

    board.dma.read.side_effect = read
    with pytest.raises(OSError, match="lost MMIO"):
        rp.capture(board.ol, board.duration_s)
    assert not board.allocs[0].freed
    board.ol.fra_capture.read.return_value = 1
    board.dma.read.side_effect = board.regs.__getitem__
    rp.capture(board.ol, board.duration_s)
    assert len(board.allocs) == 2 and all(buf.freed for buf in board.allocs)


def test_measure_adc_scales_and_rejects_raw_rail(board, monkeypatch):
    board.ol.fra_capture.read.return_value = 1 | 8
    analyze = Mock(return_value=dict(valid=True, h_phase_rad_per_v=2j,
                                     h_freq_hz_per_v=-5., flags=[]))
    monkeypatch.setattr(rp, "analyze_block", analyze)
    result = rp.measure(board.ol, 1e5, duration_s=board.duration_s,
                        adc_ranges_v=(1, 20), beat_above_lo=False)
    drive_v, mixer_v, fs_hz, drive_hz = analyze.call_args.args
    np.testing.assert_array_equal(drive_v, np.array([1, -3, -8192, 8191]) / 8192)
    np.testing.assert_array_equal(mixer_v, 20 * np.array([-2, 4, 8191, -8192]) / 8192)
    assert fs_hz == rp.SAMPLE_RATE_HZ and drive_hz == 1e5
    assert analyze.call_args.kwargs["beat_above_lo"] is False
    assert result["flags"] == ["adc1_rail"] and not result["valid"]
    assert np.isnan(result["h_phase_rad_per_v"]) and np.isnan(result["h_freq_hz_per_v"])


@pytest.mark.parametrize("interruption", [KeyboardInterrupt, RuntimeError])
def test_interrupted_sweep_keeps_completed_rows_and_mutes(board, tmp_path, monkeypatch, interruption):
    def measured(*args, **kwargs):
        return dict(valid=True, flags=[], h_freq_hz_per_v=-3+4j, h_phase_rad_per_v=1+2j,
                    drive_peak_v=0.1, if_peak_v=0.2, measured_if_hz=2e6, if_drift_hz=12.0,
                    phase_residual_rms_rad=0.002, capture_start_utc="2026-12-08T00:00:00+00:00")

    first = measured()
    monkeypatch.setattr(rp, "measure", Mock(side_effect=[first, interruption()]))
    output = tmp_path / "sweep.csv"
    with pytest.raises(interruption):
        rp.sweep(board.ol, [100_001.0, 120e3], output, amplitude_codes=215, repeats=2, settle_s=0)
    with output.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1 and rows[0]["repeat"] == "1" and rows[0]["valid"] == "True"
    assert complex(float(rows[0]["fm_real_hz_per_v"]), float(rows[0]["fm_imag_hz_per_v"])) == -3+4j
    tuning_word = round(100_001.0 / rp.CLOCK_HZ * 2**32)
    assert float(rows[0]["frequency_hz"]) == tuning_word * rp.CLOCK_HZ / 2**32
    assert board.ol.fra_tone.write.call_args_list == [call(0, tuning_word), call(8, 215), call(8, 0)]
