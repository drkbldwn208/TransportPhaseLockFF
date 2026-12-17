"""Exercise the PYNQ helper with a dedicated mocked S2MM channel and synthetic shots."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python_scripts"))
import transport_phase_capture as cap


class CaptureTests(TestCase):
    def setUp(self):
        self.registers = {0: 0, 8: 0}
        self.rx = Mock(running=True, idle=False)
        self.buffer = None
        self.dma = SimpleNamespace(recvchannel=self.rx, mmio=Mock())
        self.dma.mmio.read.return_value = 0

        def allocate(shape, dtype):
            self.buffer = np.zeros(shape, dtype=dtype).view(np.recarray)
            self.buffer.freebuffer = Mock()
            return self.buffer

        def write(offset, word):
            self.assertEqual(offset, 0)
            self.registers[0] = word
            if word:
                self.rx.transfer.assert_called_once()
                self.registers[8] = 1
            elif self.registers[8] == 1:
                self.registers[8] = 0

        gpio = SimpleNamespace(read=self.registers.__getitem__, write=write)
        self.ol = SimpleNamespace(transport_phase_control=gpio, axi_dma_5=self.dma)
        self.pynq = SimpleNamespace(allocate=allocate)
        patcher = patch.dict(sys.modules, pynq=self.pynq)
        patcher.start()
        self.addCleanup(patcher.stop)

    def finish(self, flags=4):
        self.registers[8] = (self.buffer.size << 8) | flags
        self.rx.idle = True
        self.rx.transferred = self.buffer.nbytes

    def test_arm_before_trigger_and_scale(self):
        self.rx.running = False
        shot = cap.arm(self.ol)
        self.rx.start.assert_called_once()
        self.assertEqual(self.registers[0], (1459200 << 8) | 1)
        self.assertEqual(self.buffer.nbytes, 5836800)
        self.buffer[:3] = [1 << 22, -(1 << 21), 1]
        self.finish()
        phase = cap.collect(self.ol, shot)
        self.buffer[:] = 0
        np.testing.assert_allclose(phase[:3], [2*np.pi, -np.pi, 2*np.pi/2**22])
        self.buffer.freebuffer.assert_called_once()
        self.assertFalse(self.rx.stop.called)
        self.assertEqual(self.registers[0], 0)
        with self.assertRaises(RuntimeError):
            cap.collect(self.ol, shot)

    def test_bad_duration_or_busy(self):
        for d in [0, -1, 2.185, np.nan, np.inf]:
            with self.assertRaises(ValueError):
                cap.arm(self.ol, d)
        self.registers[8] = 2
        with self.assertRaises(RuntimeError):
            cap.arm(self.ol)
        self.assertIsNone(self.buffer)

    def test_reject_lost_or_short_transfer(self):
        for flags in [4 | 8, 4 | 16, 4 | 32, 4]:
            self.rx.transfer.reset_mock()
            shot = cap.arm(self.ol, 1e-3)
            self.finish(flags)
            if flags == 4:
                self.rx.transferred -= 4
            with self.assertRaisesRegex(RuntimeError, "Invalid phase"):
                cap.collect(self.ol, shot)
            self.buffer.freebuffer.assert_called_once()

    def test_pending_timeout_stops_before_free(self):
        shot = cap.arm(self.ol)
        self.rx.stop.side_effect = lambda: self.buffer.freebuffer.assert_not_called()
        with self.assertRaises(TimeoutError):
            cap.collect(self.ol, shot, timeout_s=0.001)
        self.assertEqual(self.registers[0], 0)
        self.rx.stop.assert_called_once()
        self.buffer.freebuffer.assert_called_once()

    def test_dma_fault(self):
        shot = cap.arm(self.ol)
        self.dma.mmio.read.return_value = 0x10
        with self.assertRaisesRegex(RuntimeError, "fault"):
            cap.collect(self.ol, shot)
        self.rx.stop.assert_called_once()
        self.buffer.freebuffer.assert_called_once()

    def test_cancel_mid_record_drains_before_stop(self):
        shot = cap.arm(self.ol)
        self.registers[8] = 2
        self.rx.stop.side_effect = lambda: self.assertTrue(self.rx.idle)
        with patch.object(cap.time, "sleep", side_effect=lambda _: self.finish(4 | 16)):
            cap.cancel(self.ol, shot)
        self.buffer.freebuffer.assert_called_once()
        self.rx.stop.assert_called_once()

    def test_allocation_error_does_not_arm(self):
        self.pynq.allocate = Mock(side_effect=RuntimeError("std::bad_alloc"))
        with self.assertRaisesRegex(MemoryError, "5.57 MiB"):
            cap.arm(self.ol)
        self.rx.transfer.assert_not_called()
        self.assertEqual(self.registers[0], 0)

    def test_one_sided_psd_odd_even_and_nyquist(self):
        for n in (255, 256):
            t = np.arange(n)
            y = 0.4 + 0.1*np.sin(2*np.pi*4*t/n) + 0.02*np.cos(2*np.pi*(n//2)*t/n)
            hz, psd, rms = cap.phase_psd(y)
            self.assertAlmostEqual(hz[1], cap.SAMPLE_RATE_HZ/n)
            self.assertAlmostEqual(psd[4]*hz[1], 0.1**2/2)
            self.assertAlmostEqual(rms, np.std(y))
            self.assertAlmostEqual(y.mean(), 0.4)


if __name__ == "__main__":
    main()
