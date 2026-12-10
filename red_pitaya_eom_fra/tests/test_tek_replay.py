"""Optional replay of the 2026-12-08 Tektronix EOM sweep (ALL0027 to ALL0043)."""
import os
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eom_demod import analyze_block


def test_scope_records_match_archived_complex_means():
    if "TEK_EOM_TRACES" not in os.environ:
        pytest.skip("Set TEK_EOM_TRACES to the directory containing the 2026-12-08 ALLxxxx traces.")
    root = Path(os.environ["TEK_EOM_TRACES"])

    def analyze(index, drive_hz):
        t1, drive_v = np.loadtxt(root / f"ALL{index:04d}/F{index:04d}CH1.CSV",
                                 delimiter=",", usecols=(3, 4)).T
        t3, mixer_v = np.loadtxt(root / f"ALL{index:04d}/F{index:04d}CH3.CSV",
                                 delimiter=",", usecols=(3, 4)).T
        np.testing.assert_array_equal(t1, t3)
        return analyze_block(drive_v, mixer_v, 1 / np.median(np.diff(t1)), drive_hz,
                             if_hz=2e6, beat_above_lo=True)

    undriven = analyze(27, 208e3)
    assert not undriven["valid"] and "missing_drive" in undriven["flags"]
    # Previously measured complex repeat means from the independent tapered
    # Hilbert phase fits in ILAData/offload_filter_20261208/eom_sweep.
    for drive_hz, indices, old_mhz_per_v, old_phase_deg in [
        (205e3, range(28, 31), 2.121, -33.02),
        (207.9e3, range(31, 35), 2.639, -74.93),
        (209e3, range(35, 38), 2.399, -61.01),
        (209.7e3, range(38, 41), 2.567, -82.00),
        (213e3, range(41, 44), 2.223, -130.02),
    ]:
        points = [analyze(i, drive_hz) for i in indices]
        assert all(p["valid"] for p in points), [p["flags"] for p in points]
        mean = np.mean([p["h_freq_hz_per_v"] for p in points]) / 1e6
        reference = old_mhz_per_v * np.exp(1j * np.deg2rad(old_phase_deg))
        # Both estimators see the same noisy 100 μs records with different tapers.
        assert abs(abs(mean/reference) - 1) < 0.10
        assert abs(np.angle(mean/reference, deg=True)) < 10
