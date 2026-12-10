"""Recover optical FM poles and phase-sensitive zeros from complex sweep points."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eom_fit import fit_modes


def conjugate_factor(s_hz, natural_hz, width_hz):
    # s is Laplace frequency divided by 2π. Positive width places both roots
    # in the left half plane. Reversing width reflects them into the right half.
    root = -width_hz / 2 + 1j * np.sqrt(natural_hz**2 - (width_hz / 2)**2)
    return (s_hz - root) * (s_hz - root.conjugate())


@pytest.mark.parametrize("modes_hz", [
    [(207_425, 410, 208_240, 275)],
    [(207_425, 410, 208_240, -275)],
    [(207_425, 410, 208_240, -275), (211_165, 690, 210_470, 545)],
])
def test_recovers_noisy_signed_zeros_and_poles(modes_hz):
    f_hz = np.linspace(202e3, 216e3, 351)
    center_hz = (f_hz[0] + f_hz[-1]) / 2
    delay_s = 2.8e-6
    gain_hz_per_v = 1.9e6 * np.exp(-0.72j)
    response = gain_hz_per_v * np.exp(-2j*np.pi*(f_hz-center_hz)*delay_s)
    for fp, wp, fz, wz in modes_hz:
        response *= conjugate_factor(1j*f_hz, fz, wz) / conjugate_factor(1j*f_hz, fp, wp)
    rng = np.random.default_rng(3021)
    sigma_hz_per_v = np.linspace(2e3, 8e3, len(f_hz))
    measured = response + sigma_hz_per_v * (rng.normal(size=len(f_hz)) + 1j*rng.normal(size=len(f_hz)))
    result = fit_modes(f_hz, measured, [m[0]+125 for m in modes_hz],
                       [m[2]-90 for m in modes_hz], width_hz=600, delay_s=delay_s,
                       sigma_hz_per_v=sigma_hz_per_v)
    assert not result["touches_fit_bound"]
    for found, expected in zip(result["modes"], modes_hz):
        parameters_hz = [found[key] for key in
                         ("pole_hz", "pole_width_hz", "zero_hz", "signed_zero_width_hz")]
        np.testing.assert_allclose(parameters_hz, expected, atol=3, rtol=0)
    np.testing.assert_allclose(result["background_gain_hz_per_v"], gain_hz_per_v, rtol=0.001)
    reduced_chi2 = np.mean(abs(result["residual_hz_per_v"] / sigma_hz_per_v)**2) / 2
    assert 0.8 < reduced_chi2 < 1.2
