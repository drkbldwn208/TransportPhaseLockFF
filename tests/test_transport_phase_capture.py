"""Run the passive recorder in XSim and check one-sided phase PSD and RMS.

Run with python3 tests/test_transport_phase_capture.py. Set VIVADO_BIN if needed.
Append --full-shot for a full 190 ms record at the hardware clock.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python_scripts"))
import transport_phase_capture as capture

BIN = Path(os.environ.get("VIVADO_BIN", Path.home() / "tools/Vivado/2024.1/bin"))
RTL = ROOT / "TransportPhaseLockFF.srcs/sources_1/new/transport_phase_capture.v"
TB = ROOT / "tests/transport_phase_capture_tb.sv"


def check_psd(words):
    fabric_hz = 245.76e6
    sample_rate_hz = fabric_hz / 32
    assert words.size == 3840
    phase_rad = words * capture.RAD_PER_CODE
    assert abs(phase_rad.mean() - 2*np.pi) < 0.001
    phase_rad -= phase_rad.mean()

    # Both tones complete integer cycles. Use a rectangular window and remove
    # only the mean. Positive frequencies represent both sidebands except DC/Nyquist.
    df_hz = sample_rate_hz / words.size
    hz, psd, rms_rad = capture.phase_psd(phase_rad)
    assert hz[1] == df_hz
    np.testing.assert_allclose(rms_rad, phase_rad.std(), rtol=1e-10)

    expected_variance = 0.0
    for tone_hz, peak_codes in [(2000, 30), (300000, 18)]:
        f = tone_hz / fabric_hz
        lane_mean = np.sinc(f) / np.sinc(f/8)
        cic = (np.sinc(32*f) / np.sinc(f))**3
        expected_rad = peak_codes * (2*np.pi/1024) * lane_mean * cic / np.sqrt(2)
        expected_variance += expected_rad**2
        power = psd[round(tone_hz / df_hz)]
        np.testing.assert_allclose(power, expected_rad**2 / df_hz, rtol=0.01)
        print(f"{tone_hz} Hz tone, {power:.6g} rad²/Hz in {df_hz:g} Hz RBW")
    np.testing.assert_allclose(rms_rad, np.sqrt(expected_variance), rtol=0.005)
    print(f"PASS: {rms_rad:.6f} rad RMS, ideal {np.sqrt(expected_variance):.6f} rad")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="transport_phase_") as work:
        options = ["-testplusarg", "full_shot"] if "--full-shot" in sys.argv else []
        for command in [
            ["xvlog", RTL, "--sv", TB],
            ["xelab", "transport_phase_capture_tb", "-s", "phase_capture_sim"],
            ["xsim", "phase_capture_sim", *options, "-runall"],
        ]:
            result = subprocess.run([BIN / command[0], *command[1:]], cwd=work,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if result.returncode or "Fatal:" in result.stdout:
                raise RuntimeError(result.stdout)
        assert "PASS: trigger" in result.stdout, result.stdout
        if options:
            assert "PASS: 190 ms" in result.stdout, result.stdout
        for line in result.stdout.splitlines():
            if line.startswith("PASS:"):
                print(line)
        check_psd(np.loadtxt(Path(work) / "phase_words.txt", dtype=np.int32))
