"""Synthetic phase modulation, off-frequency carrier and winding tests."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.special import j0

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from beat_metrics import analyze, windings


def main():
    fs_hz = 3.84e6
    t_s = np.arange(192000) / fs_hz
    beta_rad = 0.5
    with TemporaryDirectory(dir=ROOT/'tests') as tmp:
        path = Path(tmp) / 'synthetic.npz'

        def measure(iq):
            np.savez(path, sample_rate_hz=fs_hz, i_adc_counts=iq.real, q_adc_counts=iq.imag)
            return analyze(path)

        # The phasor is near the ±π branch cut, with a sinusoidal phase dither.
        phi = 3.0 + beta_rad*np.sin(2*np.pi*60e3*t_s)
        result = measure(600*np.exp(1j*phi))
        assert result['flags'] == 'ok' and result['winding_count'] == 0
        np.testing.assert_allclose(result['carrier_fraction'], j0(beta_rad)**2, atol=1e-6)
        for name in ['wrapped_rms_rad', 'rms_50_100_kHz_rad', 'rms_30_580_kHz_rad']:
            np.testing.assert_allclose(result[name], beta_rad / np.sqrt(2.), atol=1e-6)
        assert result['rms_300_380_kHz_rad'] < 1e-5
        print(f"60 kHz PM carrier fraction {result['carrier_fraction']:.7f}, RMS {result['wrapped_rms_rad']:.7f} rad")

        # A perfectly clean tone 2 kHz away must not be fitted back to DC.
        result = measure(600*np.exp(2j*np.pi*2000*t_s))
        assert result['carrier_fraction'] < 1e-10 and 'weak_center' in result['flags']
        assert np.isnan(result['winding_count']) and np.isnan(result['wrapped_rms_rad'])

        # One advance and one reversal, with no net winding.
        turns = np.interp(t_s, [0,.01,.0101,.03,.0301,.05], [0,0,1,1,0,0])
        iq = 600*np.exp(2j*np.pi*turns)
        result = measure(iq)
        assert result['winding_count'] == 2 and result['windings_per_s'] == 40
        iq[(t_s>.009) & (t_s<.011)] = 0
        result = measure(iq)
        assert 'amplitude_fades' in result['flags'] and result['winding_count'] == 1

        # Multiple crossings of π do not imply multiple full turns.
        phase_rad = np.pi*np.array([0, .7, 1.2, .9, 1.3, .7, .1])
        assert windings(phase_rad, np.ones(len(phase_rad), bool)) == 0
    print("Passed PM sidebands, off-frequency carrier, reversal, hysteresis and gap tests.")


if __name__ == '__main__':
    main()
