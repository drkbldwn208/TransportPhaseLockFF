"""B0 host controls: physical units, negative aliases, register packing, interlocks.

No board or RFDC driver is needed. RTL tests separately exercise the actual
frequency estimator, voltage controller, and continuous mode transitions.
"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "laser_frequency_acquisition", ROOT / "python_scripts/laser_frequency_acquisition.py")
freq = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(freq)


class GPIO:
    def __init__(self):
        self.values = {0: 0, 8: 0}
        self.writes = []

    def read(self, address):
        return self.values[address]

    def write(self, address, value):
        self.values[address] = value
        self.writes.append((address, value))


def mock_overlay():
    ol = SimpleNamespace(**{"pll_" + name: GPIO() for name in freq._GPIO_NAMES})
    ol.pll_acquisition_status.values[8] = 0xB0000000
    adc = SimpleNamespace(NyquistZone=1)
    dac = SimpleNamespace(MixerSettings={"Freq": 17.0}, QMCSettings={"EnableGain": 1,
                          "GainCorrectionFactor": 0.1, "EnablePhase": 0},
                          ResetNCOPhase=lambda: None, UpdateEvent=lambda event: None)
    ol.usp_rf_data_converter_0 = SimpleNamespace(
        adc_tiles=[SimpleNamespace(blocks=[None, None, None, adc])],
        dac_tiles=[None, SimpleNamespace(blocks=[None, dac])])
    ol.ip_dict = {"usp_rf_data_converter_0": {"parameters": {
        "ADC_Data_Type03": "0", "ADC_Decimation_Mode03": "1",
        "ADC_Data_Width03": "8", "DAC_Interpolation_Mode11": "4",
        "ADC0_Sampling_Rate": "1.96608"}}}
    return ol


class FrequencyControls(unittest.TestCase):
    def setUp(self):
        self.ol = mock_overlay()

    def test_physical_negative_aliases_preserve_requested_frequency(self):
        for physical, alias, parity in [(800e6, 800e6, 1),
                                        (1.16608e9, -800e6, 2),
                                        (3.5e9, -432.16e6, 2)]:
            p = freq.frequency_plan(physical)
            self.assertAlmostEqual(p["alias_hz"], alias, places=5)
            self.assertAlmostEqual(p["physical_hz"], physical, places=5)
            self.assertEqual(p["nyquist_zone"], parity)

    def test_folding_boundaries_rejected(self):
        for f in [0, -1, float("nan"), float("inf"), freq.ADC_SAMPLE_RATE_HZ,
                  freq.ADC_SAMPLE_RATE_HZ / 2]:
            with self.subTest(f=f), self.assertRaises(ValueError):
                freq.frequency_plan(f)

    def test_atomic_frequency_commit_order_and_sign(self):
        self.ol.pll_status.values[0] = 1 << 22
        actual = freq.set_reference_frequency(self.ol, 1.16608e9)
        self.assertAlmostEqual(actual, 1.16608e9, places=5)
        self.assertEqual(self.ol.usp_rf_data_converter_0.adc_tiles[0].blocks[3].NyquistZone, 2)
        self.assertEqual([a for a, _ in self.ol.pll_frequency.writes], [0, 8])
        self.assertTrue(self.ol.pll_frequency.read(8) & 0x8000)
        self.assertTrue(self.ol.pll_frequency.read(8) & (1 << 16))

    def test_live_reference_parity_change_does_not_write(self):
        self.ol.pll_control.values[0] = 1
        with self.assertRaises(ValueError):
            freq.set_reference_frequency(self.ol, 1.16608e9)
        self.assertEqual(self.ol.pll_frequency.writes, [])

    def test_gain_slope_quantization_and_units(self):
        for half_range in (1e3, 100e3, 5e6, 100e6):
            word, actual = freq.slope_word(half_range)
            mantissa, exponent = word & 0xFFFFFF, freq._signed(word >> 24, 8)
            self.assertGreaterEqual(mantissa, 1 << 23)
            self.assertLess(mantissa, 1 << 24)
            scale = mantissa * 2.0**(exponent - 24)
            self.assertAlmostEqual(actual / half_range, 1, places=7)
            self.assertAlmostEqual(actual / freq.FREQUENCY_UNIT_HZ * scale, 32767)

    def test_reconfigure_running_loop_rejected(self):
        self.ol.pll_control.values[0] = 1
        for call in [lambda: freq.configure(self.ol),
                     lambda: freq.set_frequency_slope(self.ol, 1e6),
                     lambda: freq.set_averaging(self.ol, 12),
                     lambda: freq.configure_scan(self.ol, frequency_hz=1, half_range_hz=1e6)]:
            with self.assertRaises(ValueError):
                call()
        self.assertTrue(all(not getattr(self.ol, "pll_" + name).writes for name in freq._GPIO_NAMES))

    def test_wrong_version_or_hwh_rejected_before_writes(self):
        self.ol.pll_acquisition_status.values[8] = 0xA7000000
        with self.assertRaises(ValueError):
            freq.configure(self.ol)
        self.ol.pll_acquisition_status.values[8] = 0xB0000000
        del self.ol.pll_scan
        with self.assertRaisesRegex(ValueError, "pll_scan"):
            freq.enable(self.ol)
        self.assertEqual(self.ol.pll_control.writes, [])

    def test_scan_units_and_stop_defaults(self):
        result = freq.configure_scan(self.ol, frequency_hz=2, half_range_hz=1e6)
        self.assertAlmostEqual(result["frequency_hz"], 2, delta=0.00012)
        self.assertAlmostEqual(result["half_range"], 1e6, delta=0.23)
        self.assertEqual(self.ol.pll_scan.read(0), round(1e6 / freq.FREQUENCY_UNIT_HZ))
        freq.start_scan(self.ol)
        self.assertEqual(self.ol.pll_sweep.read(0), 1)
        freq.hold_scan(self.ol)
        self.assertEqual(self.ol.pll_sweep.read(0), 3)
        freq.stop_scan(self.ol)
        self.assertEqual(self.ol.pll_sweep.read(0), 4)
        freq.stop_scan(self.ol, return_to_center=False)
        self.assertEqual(self.ol.pll_sweep.read(0), 3)
        self.ol.pll_acquisition.values[0] = 4
        freq.stop_scan(self.ol)
        self.assertEqual(self.ol.pll_sweep.read(0), 2)

    def test_direct_controller_gain_limits_and_slew_units(self):
        result = freq.configure_direct(self.ol, lower_code=-2000, upper_code=3000,
                                       bias_code=50, slew_codes_per_s=10000,
                                       integration_rate_per_s=2)
        self.assertEqual(freq._signed(self.ol.pll_direct.read(8), 16), -2000)
        self.assertEqual(freq._signed(self.ol.pll_direct.read(8) >> 16, 16), 3000)
        self.assertEqual(self.ol.pll_acquisition.read(8), 50)
        self.assertAlmostEqual(result["integration_rate_per_s"], 2, delta=0.00012)
        self.assertAlmostEqual(result["slew_codes_per_s"], 10000, delta=8)
        with self.assertRaises(ValueError):
            freq.configure_direct(self.ol, lower_code=100, upper_code=10,
                                  bias_code=0, slew_codes_per_s=1000)

    def test_mode_selector_and_no_phase_stage_three(self):
        self.ol.pll_acquisition.values[0] = 0x12340042
        freq.select_mode(self.ol, "hold", wait=False)
        self.assertEqual(self.ol.pll_acquisition.read(0), 0x12340047)
        with self.assertRaises(ValueError):
            freq.select_mode(self.ol, 3, wait=False)

    def test_direct_mode_refuses_global_fade(self):
        for mode in (4, 5, 6, 7):
            self.ol.pll_acquisition.values[0] = mode
            with self.assertRaises(ValueError):
                freq.set_output_gain(self.ol, 0)
        self.assertEqual(self.ol.pll_sweep.writes, [])

    def test_filtered_direct_selection_rejected_before_writes(self):
        self.ol.pll_iir.values[0] = 1
        for mode in ('voltage_scan', 'dc', 'integrator', 'hold'):
            with self.assertRaises(ValueError):
                freq.select_mode(self.ol, mode, wait=False)
        with self.assertRaises(ValueError):
            freq.set_dc_output(self.ol, 300)
        self.assertEqual(self.ol.pll_acquisition.writes, [])

    def test_blocking_mode_selection_requires_enabled_output(self):
        with self.assertRaisesRegex(ValueError, 'wait=False'):
            freq.select_mode(self.ol, 'frequency')
        self.assertEqual(self.ol.pll_acquisition.writes, [])

    def test_hold_does_not_mute_or_reconfigure_controller(self):
        self.ol.pll_control.values[0] = (64 << 16) | 5
        self.ol.pll_acquisition.values[0] = (32 << 16) | (4 << 4) | 4
        self.ol.pll_acquisition_status.values[0] = (1234 << 16) | 7
        state = freq.select_mode(self.ol, 'hold')
        self.assertEqual(state['output_code'], 1234)
        self.assertTrue(state['enabled'])
        self.assertEqual(self.ol.pll_control.writes, [])
        self.assertEqual(self.ol.pll_frequency.writes, [])
        self.assertEqual(self.ol.pll_direct.writes, [])

    def test_zero_rate_scan_cannot_start_or_hold(self):
        with self.assertRaises(ValueError):
            freq.start_scan(self.ol)
        with self.assertRaises(ValueError):
            freq.hold_scan(self.ol)
        freq.stop_scan(self.ol)
        self.assertEqual(self.ol.pll_sweep.read(0), 0)

    def test_gain_fade_duration_and_register(self):
        result = freq.set_output_gain(self.ol, 0.2, ramp_time_s=4)
        self.assertEqual(self.ol.pll_sweep.read(8) & 65535, 13107)
        exponent = (self.ol.pll_sweep.read(8) >> 16) & 31
        self.assertAlmostEqual(result["full_span_time_s"], 65535 * 2**exponent / freq.FABRIC_CLOCK_HZ)
        self.assertGreater(result["full_span_time_s"], 2.8)
        self.assertLess(result["full_span_time_s"], 5.7)
        self.assertEqual(result["target_gain"], 13107 / 65536)
        self.assertEqual(freq.set_output_gain(self.ol, 1)["target_gain"], 1)

    def test_secondary_channel_maps_only_its_gpios(self):
        for name in freq._GPIO_NAMES:
            setattr(self.ol, 'pll2_' + name, GPIO())
        second = freq.channel(self.ol, 1)
        self.assertIs(second.pll_control, self.ol.pll2_control)
        self.assertIsNot(second.pll_control, self.ol.pll_control)
        self.assertEqual((second.adc_tile, second.adc_block, second.dac_block), (1, 1, 3))

    def test_status_frequency_signed_and_code(self):
        self.ol.pll_status.values[8] = (-2_000_000) & 0xFFFFFFFF
        self.ol.pll_acquisition_status.values[0] = ((-1234 & 65535) << 16) | 2 | (1 << 6) | (1 << 10)
        result = freq.status(self.ol)
        self.assertEqual(result["output_code"], -1234)
        self.assertEqual(result["frequency_error_hz"], -2e6 * freq.FREQUENCY_UNIT_HZ)
        self.assertTrue(result["fine_valid"] and result["clipped"])

    def test_configure_leaves_muted_and_restores_qmc_scale(self):
        self.ol.pll_status.values[0] = 1 << 22
        xrfdc = SimpleNamespace(EVNT_SRC_IMMEDIATE=0, MIXER_TYPE_FINE=2,
                                MIXER_MODE_C2R=3, MIXER_SCALE_1P0=1, EVENT_MIXER=1)
        with patch.dict("sys.modules", xrfdc=xrfdc):
            result = freq.configure(self.ol, reference_frequency_hz=1.16608e9)
        self.assertFalse(result["enabled"])
        self.assertFalse(self.ol.pll_control.read(0) & 1)
        self.assertEqual(self.ol.pll_acquisition.read(0) & 15, 2)
        dac = self.ol.usp_rf_data_converter_0.dac_tiles[1].blocks[1]
        self.assertEqual(dac.QMCSettings["GainCorrectionFactor"], 1)
        self.assertEqual(dac.MixerSettings["Freq"], 0)

    def test_lowpass_quantized_dc_gain_unity(self):
        self.ol.pll_iir.values[8] = 2
        result = freq.configure_lowpass(self.ol, 10000)
        self.assertAlmostEqual(result["dc_gain"], 1)
        self.assertAlmostEqual(result["cutoff_hz_actual"] / 10000, 1, places=4)
        self.assertEqual(self.ol.pll_iir_pole.writes[0][0], 0)
        self.assertEqual(self.ol.pll_iir_pole.read(8), 0)


if __name__ == "__main__":
    unittest.main()
