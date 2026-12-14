"""Compare the measured optical FM resonances with predicted phase rejection for FLI 9."""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from fli9_near_threshold import HERE, SCAN, installed_response, optical_plant
from nyquist_bandwidth import first_gain_at_minus_one, unit_return
sys.path.insert(0, str(SCAN))
from design_inverse import modes


def main():
    # Find the lowest marginal gain over the whole characterized feedback band.
    frequency_hz = np.arange(50_000., 580_001., 25.)
    fm_hz_per_v = optical_plant(frequency_hz)
    bypass_loop = unit_return(frequency_hz, fm_hz_per_v, None)
    proposed = unit_return(frequency_hz, fm_hz_per_v, SCAN / "inverse_sos.csv")

    # Remove half the parallel correction associated with the two local modes.
    # Each mode's response includes the four-sample average and hold.
    coefficients = pd.read_csv(SCAN / "design_modes.csv")
    local = coefficients[coefficients.center_kHz.between(160, 180)]
    assert len(local) == 2
    local_transfer = modes(frequency_hz, local.center_kHz.to_numpy(),
                           local.width_kHz.to_numpy()) @ np.r_[local.real_weight, local.imag_weight]
    cases = [
        ("Installed", bypass_loop * installed_response(frequency_hz), "#8c522e"),
        ("Proposed", proposed, "#176998"),
        ("Half correction near 175 kHz", proposed - 0.5 * bypass_loop * local_transfer, "#277652"),
    ]
    fig, (plant_ax, noise_ax) = plt.subplots(1, 2, figsize=(11.6, 4.1), layout="constrained")
    window = (frequency_hz >= 162e3) & (frequency_hz <= 187e3)
    khz = frequency_hz[window] / 1000
    points = pd.read_csv(SCAN / "qc/frequency_quality.csv")
    points = points[points.frequency_hz.between(162e3, 187e3) & (points.n_valid > 0)]
    plant_ax.plot(khz, abs(fm_hz_per_v[window]) / 1e6, color="#4a555b", label="Fit")
    plant_ax.scatter(points.frequency_hz / 1000, points.gain_MHz_per_V,
                     color="#111111", s=10, label="Measured complex mean", zorder=3)
    plant_ax.set(title="Intermediate electrode, fast loop open", ylabel="Optical frequency response (MHz/V)")
    for name, unit_loop, color in cases:
        critical_gain, critical_hz = first_gain_at_minus_one(frequency_hz, unit_loop)
        loop = 0.9 * critical_gain * unit_loop
        rejection_db = 20 * np.log10(abs(1 + loop))
        print(name, "limit [V/V], marginal frequency [kHz], rejection at 175 and 185 kHz [dB]:",
              critical_gain, critical_hz/1000, *rejection_db[np.isin(frequency_hz, [175000., 185000.])])
        noise_ax.plot(khz, rejection_db[window], color=color, label=name, lw=1.9)
    noise_ax.axhline(0, color=".38", ls="--", lw=.9)
    noise_ax.set(title="Predicted rejection at 90% of each gain limit",
                 ylabel="Disturbance rejection (dB, positive is quieter)")
    for ax in (plant_ax, noise_ax):
        ax.set(xlabel="Frequency (kHz)", xlim=(162, 187))
        ax.axvline(175, color=".65", ls=":", lw=.9)
        ax.grid(alpha=.20)
        ax.legend(fontsize=8.5)
    fig.savefig(HERE / "rejection_175.png", dpi=155)


if __name__ == "__main__":
    main()
