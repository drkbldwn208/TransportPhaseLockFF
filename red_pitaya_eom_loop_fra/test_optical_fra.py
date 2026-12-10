"""Run the optical sweep demodulator on two simultaneous physical ADC signals."""
import csv
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'red_pitaya_eom_fra'))
from optical_fra import optical_sweep
import rp_eom


class OpticalSweepTest(unittest.TestCase):
    def test_recovers_physical_drive_and_optical_sign(self):
        requested_hz = 213e3
        word = round(requested_hz * 2**32 / rp_eom.CLOCK_HZ)
        drive_hz = word * rp_eom.CLOCK_HZ / 2**32
        t = np.arange(62500) / rp_eom.SAMPLE_RATE_HZ
        ranges_v = (1., 20.)
        drive_v = .08 * np.exp(1j*(2*np.pi*drive_hz*t + .78))
        fm_hz_per_v = 1.3e6 * np.exp(-1.02j)
        delay_s = 123e-9
        delayed = np.exp(-2j*np.pi*drive_hz*delay_s)
        phase = (drive_v*fm_hz_per_v*delayed / (1j*drive_hz)).real
        for above in (True, False):
            with self.subTest(above=above), tempfile.TemporaryDirectory() as tmp:
                mixer_v = .23 * np.cos(2*np.pi*2e6*t + (1 if above else -1)*phase)
                pairs = np.rint(8192*np.column_stack((drive_v.real, mixer_v))/ranges_v).astype(np.int16)
                hw = Mock()
                hw.eq_control.read.return_value = 0b1010  # physical-lane marker, bypass
                status = dict(sample_rate_hz=rp_eom.SAMPLE_RATE_HZ, capture_start_utc='simulated',
                              adc1_rail=False, adc2_rail=False)
                with patch.object(rp_eom, 'capture', return_value=(pairs, status)):
                    out = optical_sweep(hw, [requested_hz], Path(tmp)/'result.csv', amplitude_codes=128,
                                        adc_ranges_v=ranges_v, if_hz=2e6, beat_above_lo=above, repeats=1,
                                        duration_s=.004, settle_s=0, response_delay_s=delay_s)
                with out.open() as handle:
                    row, = csv.DictReader(handle)
                measured = complex(float(row['fm_real_hz_per_v']), float(row['fm_imag_hz_per_v']))
                np.testing.assert_allclose(measured, fm_hz_per_v, rtol=.005)
                self.assertAlmostEqual(float(row['drive_peak_v']), .08, places=4)
                self.assertEqual(row['valid'], 'True')
                self.assertEqual(hw.fra_tone.write.call_args.args, (8, 0))
                hw.eq_control.write.assert_not_called()

    def test_rejects_old_bitstream_before_touching_outputs(self):
        old = Mock()
        old.eq_control.read.return_value = 2  # did have matched bypass; bit 3 absent
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'wrong.csv'
            with self.assertRaises(RuntimeError):
                optical_sweep(old, [200e3], out, amplitude_codes=64)
            self.assertFalse(out.exists())
        old.fra_tone.write.assert_not_called()
        old.eq_control.write.assert_not_called()

    def test_flags_rails_and_equalizer_clip(self):
        hw = Mock()
        hw.eq_control.read.return_value = 0b1011
        status = dict(valid=False, flags=['adc1_rail', 'adc2_rail'], drive_peak_v=.1,
                      if_peak_v=.25, measured_if_hz=2e6, capture_start_utc='test')
        with tempfile.TemporaryDirectory() as tmp, patch.object(rp_eom, 'measure', return_value=status):
            path = optical_sweep(hw, [200e3], Path(tmp)/'result.csv', amplitude_codes=32,
                                 repeats=1, settle_s=0)
            with path.open() as handle:
                row, = csv.DictReader(handle)
        self.assertEqual(row['valid'], 'False')
        self.assertEqual(set(row['flags'].split('|')), {'adc1_rail','adc2_rail','eq_output_clip'})
        self.assertTrue(np.isnan(float(row['fm_real_hz_per_v'])))
        self.assertEqual(hw.fra_tone.write.call_args.args, (8, 0))
        hw.eq_control.write.assert_not_called()

    def test_writes_flagged_repeat_and_stops_if_routing_changes(self):
        hw = Mock()
        hw.eq_control.read.return_value = 0b1010
        def change_mode(*args, **kwargs):
            hw.eq_control.read.return_value = 0b1100
            return dict(valid=True, flags=[], drive_peak_v=.1, if_peak_v=.25,
                        measured_if_hz=2e6, capture_start_utc='test')
        with tempfile.TemporaryDirectory() as tmp, patch.object(rp_eom, 'measure', side_effect=change_mode):
            out = Path(tmp)/'result.csv'
            with self.assertRaisesRegex(RuntimeError, "equalizer mode changed"):
                optical_sweep(hw, [200e3, 300e3], out, amplitude_codes=32, repeats=1, settle_s=0)
            with out.open() as handle:
                row, = csv.DictReader(handle)
            self.assertEqual(row['flags'], 'eq_mode_changed')
            self.assertEqual(row['valid'], 'False')
        self.assertEqual(hw.fra_tone.write.call_args.args, (8, 0))
        hw.eq_control.write.assert_not_called()


if __name__ == '__main__':
    unittest.main()
