"""Apply ideal small-signal P/PI sensitivities to measured frequency-noise PSDs.

This is an optimistic, band-limited noise-rejection benchmark. It is not a
nonlinear capture simulation, a fit of the amplifier response, or a prediction
including interactions with the existing frequency loop. Run this file after
the parent linewidth analysis has produced the three named NPZ files.
"""

from pathlib import Path
import csv
import json

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


OUTPUT = Path(__file__).resolve().parent
INPUT = OUTPUT.parent / "linewidth"
LOW_HZ, HIGH_HZ = 20.0, 400e3
CASES = [
    ("free_D3", "Free running, D=3"),
    ("frequency_lock_234303", "Frequency lock, earlier record"),
    ("frequency_lock_234633", "Frequency lock, best later record"),
]


def phase_per_frequency_squared(frequency_hz, proportional_scale_hz, integral_corner_hz):
    """|H_phi,nu|^2 in rad^2/Hz^2, for one-sided Snu [Hz^2/Hz].

    F is ideal P-only zero-offset crossover, not PI's exact crossover.
    C(s)=G*(1+2pi*fi/s); a flat frequency actuator supplies the phase integral.
    The factors 2pi cancel when temporal frequencies are expressed in Hz.
    """
    f = frequency_hz
    F = proportional_scale_hz
    fi = integral_corner_hz
    if fi == 0:
        return 1 / (f*f + F*F)
    return f*f / ((F*fi - f*f)**2 + (F*f)**2)


def load_case(stem):
    with np.load(INPUT / f"{stem}_analysis.npz") as data:
        f = data["noise_frequency_hz"]
        density = data["frequency_noise_psd_hz2_per_hz"]
    selected = (f >= LOW_HZ) & (f <= HIGH_HZ)
    assert np.all(np.diff(f) > 0)
    assert np.all(np.isfinite(density)) and np.all(density >= 0)
    return f[selected], density[selected]


def phase_variance(frequency_hz, density, F_hz, fi_hz):
    residual_density = density * phase_per_frequency_squared(frequency_hz, F_hz, fi_hz)
    return float(np.trapz(residual_density, frequency_hz))


def main():
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    scales_hz = np.linspace(50e3, 300e3, 151)
    tabulated_scales_hz = (50e3, 100e3, 200e3, 300e3)
    plotted_corners_hz = (0, 5e3, 10e3)
    styles = [("P only", "#2760a5"), ("PI: 5 kHz corner", "#ce7b14"),
              ("PI: 10 kHz corner", "#23844a")]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.8), sharex=True, sharey=True)
    psd_fig, psd_axes = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    result_rows = []
    band_rows = []
    actual_limits = None
    for index, (stem, title) in enumerate(CASES):
        f, density = load_case(stem)
        actual_limits = [float(f[0]), float(f[-1])]
        for fi_hz, (label, color) in zip(plotted_corners_hz, styles):
            rms_rad = [np.sqrt(phase_variance(f, density, F, fi_hz)) for F in scales_hz]
            axes[index].semilogy(scales_hz / 1e3, rms_rad, label=label, color=color)
            axes[index].semilogy(
                np.array(tabulated_scales_hz) / 1e3,
                [np.sqrt(phase_variance(f, density, F, fi_hz)) for F in tabulated_scales_hz],
                "o", color=color, ms=3)
        axes[index].axhspan(1, 20, color="#eacb7a", alpha=0.15)
        axes[index].axhline(1, color="0.4", ls=":", lw=1)
        axes[index].set_ylim(0.25, 20)
        axes[index].set_title(title)
        axes[index].set_xlabel("Ideal P scale F [kHz]")
        axes[index].grid(alpha=0.3, which="both")
        for F_hz in tabulated_scales_hz:
            for fi_hz in (0, 1e3, 5e3, 10e3):
                variance = phase_variance(f, density, F_hz, fi_hz)
                result_rows.append({"record": stem, "F_hz": F_hz, "fi_hz": fi_hz,
                                    "phase_variance_rad2": variance,
                                    "phase_rms_rad": float(np.sqrt(variance))})
        for fi_hz in (0, 10e3):
            residual_density = density * phase_per_frequency_squared(f, 200e3, fi_hz)
            psd_axes[int(fi_hz > 0)].loglog(f, residual_density, label=title)
            for lo, hi in ((20, 3e3), (3e3, 10e3), (10e3, 400e3)):
                mask = (f >= lo) & (f <= hi)
                band_rows.append({"record": stem, "F_hz": 200e3, "fi_hz": fi_hz,
                                  "band_requested_hz": [lo, hi],
                                  "phase_variance_rad2": float(np.trapz(residual_density[mask], f[mask]))})
    axes[0].set_ylabel("Ideal residual phase RMS [rad]")
    axes[0].legend(fontsize=9, loc="upper right")
    fig.suptitle("Measured-noise benchmark: requested 20 Hz–400 kHz band; ideal actuator only")
    fig.text(0.5, 0.01, "Shaded ≥1 rad region is not self-consistent with a small-phase mixer approximation. No capture is predicted.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=[0, 0.04, 1, 0.95])
    fig.savefig(OUTPUT / "measured_noise_ideal_pi_benchmark.png", dpi=180)
    plt.close(fig)

    for ax, title in zip(psd_axes, ("P only, F = 200 kHz", "PI, F = 200 kHz; fi = 10 kHz")):
        ax.axvspan(3e3, 10e3, color="0.7", alpha=0.2)
        ax.set_title(title)
        ax.set_xlabel("Fourier frequency [Hz]")
        ax.grid(alpha=0.25, which="both")
        ax.legend(fontsize=8)
    psd_axes[0].set_ylabel("Ideal residual phase PSD [rad²/Hz]")
    psd_fig.suptitle("Ideal filtering of measured noise; shaded band is 3–10 kHz")
    psd_fig.tight_layout()
    psd_fig.savefig(OUTPUT / "measured_noise_ideal_residual_psd.png", dpi=180)
    plt.close(psd_fig)

    with (OUTPUT / "measured_noise_benchmark.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result_rows[0]))
        writer.writeheader()
        writer.writerows(result_rows)
    summary = {
        "requested_integration_band_hz": [LOW_HZ, HIGH_HZ],
        "actual_selected_bin_centres_hz": actual_limits,
        "psd_frequency_bin_spacing_hz": 14.6484375,
        "integration": "trapezoidal integration over available PSD bins; boundaries not extrapolated",
        "limitations": [
            "Optimistic ideal linear sensitivity; no amplifier pole, pure delay or voltage/slew limit",
            "No nonlinear acquisition or probability of maintaining lock is calculated",
            "Residual RMS >=1 rad is not self-consistent with the small-phase mixer model",
            "Frequency-lock spectra are treated as external disturbances; existing loop interactions are omitted",
            "Input PSD includes reference and measurement noise; weak free-running D3 I/Q raises measurement noise",
            "Only the specified frequency band is included; no DC drift or noise above400kHz",
            "The PI value F is its P coefficient scale, not its exact unity-gain frequency",
        ],
        "values": result_rows,
        "variance_by_band_at_F200kHz": band_rows,
    }
    (OUTPUT / "measured_noise_benchmark.json").write_text(json.dumps(summary, indent=2) + "\n")
    # Independent expected values supplied by the parent analysis guard scaling.
    expected = {"free_D3": (3.5360349034, 0.4828264329),
                "frequency_lock_234303": (1.2497262735, 0.7068481493),
                "frequency_lock_234633": (0.7235678996, 0.4242406658)}
    for stem, _ in CASES:
        f, density = load_case(stem)
        actual = [np.sqrt(phase_variance(f, density, 200e3, fi)) for fi in (0, 10e3)]
        assert np.allclose(actual, expected[stem], rtol=1e-8)
        print(stem, "P / PI10k RMS rad:", actual)


if __name__ == "__main__":
    main()
