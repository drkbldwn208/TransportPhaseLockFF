"""Predict residual beat phase from the measured slow-lock-only noise and the complete FLI 9 loop."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from fli9_near_threshold import HERE, SCAN, installed_response, optical_plant, unit_return
from gain_headroom import sensitivity_limit
from rejection_175 import modes

sys.path.insert(0, str(SCAN.parent / "hybrid_engagement_20261207/fli/gain_scan"))
from free_running_comparison import frequency_noise


def loop_responses(f_hz, fm_hz_per_v):
    bypass = unit_return(f_hz, fm_hz_per_v, None)
    proposed = unit_return(f_hz, fm_hz_per_v, SCAN / "inverse_sos.csv")
    local = pd.read_csv(SCAN / "design_modes.csv").query("160 < center_kHz < 180")
    local_response = modes(f_hz, local.center_kHz.to_numpy(), local.width_kHz.to_numpy())
    half = proposed - 0.5 * bypass * (local_response @ np.r_[local.real_weight, local.imag_weight])
    return {"Installed": bypass * installed_response(f_hz), "Proposed": proposed, "Half local": half}


def main():
    # Apply the same factor-of-two sensitivity ceiling to both the fitted response
    # and measured complex mean. The distinction matters near steep features.
    f_hz = np.arange(50000., 580001., 25.)
    fitted = loop_responses(f_hz, optical_plant(f_hz))
    raw = pd.read_csv(SCAN / "qc/frequency_quality.csv")
    raw = raw[raw.frequency_hz.between(f_hz[0], f_hz[-1]) & (raw.n_valid > 0)]
    measured_hz = raw.frequency_hz.to_numpy()
    measured = loop_responses(measured_hz, (raw.real_MHz_per_V + 1j * raw.imag_MHz_per_V).to_numpy() * 1e6)

    sources = sorted((Path.home() / "Downloads").glob("FreqLockOnly_ch0_D5_20261206_*.npz"))
    assert len(sources) == 2
    rows = []
    for path in sources:
        noise_hz, _, phase_psd = frequency_noise(path)
        df_hz = noise_hz[1] - noise_hz[0]
        for name, unit_loop in fitted.items():
            gain = min(sensitivity_limit(f_hz, unit_loop)[0], sensitivity_limit(measured_hz, measured[name])[0])
            noise_ratio = 1 / abs(1 + gain * unit_loop)**2
            for low_khz, high_khz in [(50, 100), (100, 200), (200, 300), (300, 580), (50, 300), (50, 580)]:
                band = (noise_hz >= low_khz*1000) & (noise_hz < high_khz*1000)
                open_var = sum(phase_psd[band]) * df_hz
                closed_var = sum(phase_psd[band] * np.interp(noise_hz[band], f_hz, noise_ratio)) * df_hz
                rows.append([path.name, name, gain, low_khz, high_khz, np.sqrt(open_var), np.sqrt(closed_var)])
    tab = pd.DataFrame(rows, columns=["capture", "filter", "gain_V_V", "low_kHz", "high_kHz",
                                      "fast_open_rms_rad", "predicted_rms_rad"])
    tab.to_csv(HERE / "composite_phase_noise.csv", index=False, float_format="%.7g")
    for band, values in tab.groupby(["low_kHz", "high_kHz"]):
        print(band, np.sqrt((values.groupby("filter").predicted_rms_rad.apply(lambda x: np.mean(x*x)))).round(4).to_dict())
    print(tab[tab.low_kHz.eq(50) & tab.high_kHz.eq(300)].to_string(index=False))


if __name__ == "__main__":
    main()
