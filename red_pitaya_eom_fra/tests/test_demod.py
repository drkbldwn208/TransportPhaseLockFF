"""Synthetic optical-FM, signed real-IF, fade and chunked I/Q regressions."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eom_demod import analyze_block, export_iq


FS_HZ = 15_625_000
IF_HZ = 2_000_000


def synthetic_beat(f_hz, above_lo, trigger_phase, seed=37):
    # A delayed single-pole voltage-to-frequency actuator and a separate LO.
    n = 64_173
    t = np.arange(n) / FS_HZ
    rng = np.random.default_rng(seed)
    drive_phasor_v = 0.034 * np.exp(1j * trigger_phase)
    h_fm = 1.7e6 * np.exp(-2j * np.pi * f_hz * 380e-9) / (1 + 1j * f_hz / 265e3)
    drive_tone = drive_phasor_v * np.exp(2j * np.pi * f_hz * t)
    optical_phase = np.real(h_fm * drive_tone / (1j * f_hz))
    # A freely drifting carrier accrues hundreds of phase turns in baseband.
    chirp_hz_per_s = 32e6
    ramp_rad = 2*np.pi * ((IF_HZ - 83e3)*t + 0.5*chirp_hz_per_s*t*t)
    signed_phase = (ramp_rad if above_lo else -ramp_rad) + optical_phase + 1.73
    drive_v = 0.093 + drive_tone.real + rng.normal(0, 8e-4, n)
    envelope_v = 0.23 + 0.031 * np.cos(2*np.pi*1700*t)
    mixer_v = -0.016 + envelope_v * np.cos(signed_phase) + rng.normal(0, 0.004, n)
    return drive_v, mixer_v, h_fm


class TestDemod(unittest.TestCase):
    def test_chirping_noisy_real_if_recovers_complex_response(self):
        for f_hz, above_lo, trigger_phase in [(10_139, True, 2.1), (203_711, True, -0.8),
                                              (203_711, False, 1.4), (498_293, False, 0.23)]:
            with self.subTest(f_hz=f_hz, above_lo=above_lo):
                drive_v, mixer_v, expected = synthetic_beat(f_hz, above_lo, trigger_phase)
                r = analyze_block(drive_v, mixer_v, FS_HZ, f_hz, IF_HZ, above_lo)
                self.assertTrue(r["valid"], r["flags"])
                np.testing.assert_allclose(r["h_freq_hz_per_v"], expected, rtol=0.006)
                np.testing.assert_allclose(r["h_phase_rad_per_v"], expected / (1j*f_hz), rtol=0.006)
                self.assertAlmostEqual(r["drive_peak_v"], 0.034, delta=3e-5)
                mid_if_hz = IF_HZ - 83e3 + 32e6 * (len(drive_v)-1) / (2*FS_HZ)
                self.assertAlmostEqual(r["measured_if_hz"], mid_if_hz, delta=20)
                self.assertAlmostEqual(r["if_drift_hz"], 32e6 * len(drive_v) / FS_HZ, delta=1e3)

    def test_missing_drive_if_fades_and_noise_reject(self):
        drive_v, mixer_v, _ = synthetic_beat(200e3, True, 0.1)
        rng = np.random.default_rng(12)
        faded = mixer_v.copy()
        faded[12_000:15_000] = -0.016
        for d, m, flag in [(drive_v, np.zeros_like(mixer_v), "missing_if"),
                           (rng.normal(0, 0.02, len(drive_v)), mixer_v, "missing_drive"),
                           (drive_v, faded, "if_fade"),
                           (drive_v, rng.normal(0, 0.02, len(mixer_v)), "unresolved_if"),
                           (drive_v[:30], mixer_v[:30], "short_record")]:
            with self.subTest(flag=flag):
                r = analyze_block(d, m, FS_HZ, 200e3)
                self.assertFalse(r["valid"])
                self.assertIn(flag, r["flags"])
                self.assertTrue(np.isnan(r["h_freq_hz_per_v"]))

    def test_free_running_beat_with_large_unrelated_low_frequency_fm(self):
        t = np.arange(125_037) / FS_HZ
        f_hz = 201_139.77  # Deliberately off the DFT-bin grid.
        drive_v = 0.072 * np.cos(2*np.pi*f_hz*t + 0.74)
        h_freq = 84_000 * np.exp(-0.59j)
        phi = np.real(0.072 * h_freq * np.exp(1j*(2*np.pi*f_hz*t + 0.74)) / (1j*f_hz))
        # Independent peak FM of 130 and 58 kHz produces tens of radians of wander.
        phi += (130e3 / 2473) * np.sin(2*np.pi*2473*t + 1.18)
        phi += (58e3 / 7789) * np.sin(2*np.pi*7789*t - 0.81)
        rng = np.random.default_rng(715)
        mixer_v = 0.18*np.cos(2*np.pi*(IF_HZ+37e3)*t + phi) + rng.normal(0, 0.0018, len(t))
        drive_v += rng.normal(0, 0.0003, len(t))
        drive_v = np.rint(8192*drive_v) / 8192
        mixer_v = np.rint(8192*mixer_v) / 8192
        r = analyze_block(drive_v, mixer_v, FS_HZ, f_hz)
        self.assertTrue(r["valid"], r["flags"])
        self.assertGreater(r["phase_residual_rms_rad"], 30)
        np.testing.assert_allclose(r["h_freq_hz_per_v"], h_freq, rtol=0.007)

    def test_detuned_carrier_places_upper_sideband_outside_passband(self):
        f_hz = 300e3
        t = np.arange(16_127) / FS_HZ
        drive_v = 0.04 * np.cos(2*np.pi*f_hz*t)
        mixer_v = 0.2 * np.cos(2*np.pi*(IF_HZ+1.35e6)*t + 0.06*np.cos(2*np.pi*f_hz*t))
        r = analyze_block(drive_v, mixer_v, FS_HZ, f_hz)
        self.assertFalse(r["valid"])
        self.assertIn("if_sidebands_out_of_band", r["flags"])

    def test_chunked_iq_matches_known_timestamps_amplitudes_and_sideband(self):
        t = np.arange(32_651) / FS_HZ
        f_hz = 205_173
        drive_v = 0.027 * np.cos(2*np.pi*f_hz*t + 0.43)
        mixer_v = (0.21 * np.cos(2*np.pi*IF_HZ*t - 0.71)
                   + 0.034 * np.cos(2*np.pi*(IF_HZ-187e3)*t + 0.62)
                   + 0.12 * np.cos(2*np.pi*(IF_HZ+1.2e6)*t))
        volts_per_count = (1 / 8192, 0.5 / 8192)
        drive_raw = np.rint(drive_v / volts_per_count[0]).astype(np.int16)
        mixer_raw = np.rint(mixer_v / volts_per_count[1]).astype(np.int16)
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "test"
            meta = export_iq(base, drive_raw, mixer_raw, FS_HZ, f_hz, decimation=8,
                             drive_bandwidth_hz=52e3, mixer_bandwidth_hz=350e3,
                             chunk_samples=379, input_scale_v=volts_per_count)
            record = np.load(base.with_suffix(".npy"), mmap_mode="r")
            self.assertEqual(record.shape, (meta["sample_count"], 2))
            self.assertEqual(record.dtype, np.dtype("<c8"))
            self.assertEqual(json.loads(base.with_suffix(".json").read_text()), meta)
            t_record = meta["t0_s"] + np.arange(len(record)) / meta["output_fs_hz"]
            expected_mixer = (0.21*np.exp(-0.71j)
                              + 0.034*np.exp(1j*(0.62-2*np.pi*187e3*t_record)))
            np.testing.assert_allclose(record[:, 0], 0.027*np.exp(0.43j), atol=9e-5)
            np.testing.assert_allclose(record[:, 1], expected_mixer, atol=1.2e-4)


if __name__ == "__main__":
    unittest.main()
