"""Classical g² from the 1 ms holds in the earlier Dy self-organization model.

Run with Python from any directory. The input archive is produced by
../cavity_ramp_20261209/cavity_ramp.py. Both cases already eliminate electronic
excitation. Their difference tests measured pump FM in that model. This is a
calculation from intensities conditional on the simulated shot, without quantum
emission correlations, detector afterpulsing or simulated counting noise.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.fft import rfft, irfft, next_fast_len
from scipy.optimize import brentq


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "cavity_ramp_20261209" / "results.npz"
DEAD_TIME_S = 22e-9
MEAN_OBSERVED_RATE_HZ = 2e6


def registered_rate(photons, counts_per_photon_hz):
    """Quasistatic mean rate for a nonparalyzable detector under Poisson light."""
    incident_hz = photons * counts_per_photon_hz
    return incident_hz / (1 + DEAD_TIME_S * incident_hz)


def shuffled_g2(rate_hz):
    """Divide same-shot pairs by the mean over all ordered distinct shot pairs.

    Zero padding computes linear correlations, keeping each shot separate.
    Sums over emission time include only overlapping samples. The overlap
    factor at each lag cancels between numerator and denominator.
    """
    shots, samples = rate_hz.shape
    fft_length = next_fast_len(2 * samples - 1)
    spectra = rfft(rate_hz, n=fft_length, axis=1)
    same_power = np.sum(np.abs(spectra)**2, axis=0)
    all_power = np.abs(spectra.sum(axis=0))**2
    same_pairs = irfft(same_power, n=fft_length)[:samples] / shots
    shuffled_pairs = irfft(all_power - same_power, n=fft_length)[:samples]
    shuffled_pairs /= shots * (shots - 1)
    return same_pairs / shuffled_pairs


def main():
    with np.load(SOURCE) as record:
        sample_rate_hz = float(record["sample_rate_hz"])
        hold_start = round(5e-3 * sample_rate_hz)
        hold_samples = round(1e-3 * sample_rate_hz)
        # Remove the endpoint at release so every sample represents one dwell.
        photons = record["full_photon"][:2, :, hold_start:hold_start + hold_samples]
    photons = photons.astype(float)
    assert photons.shape[1:] == (32, hold_samples) and np.min(photons) >= 0

    # Use the shapes of the earlier trajectories and prescribe the measured-FM
    # run's mean count rate. Its absolute modeled photon number is too low to
    # yield 2 Mcps at 440 kHz FWHM even with ideal collection (3.37 Mcps per
    # modeled photon here, versus 2.76 Mcps total leakage per physical photon).
    scale_hz = brentq(lambda s: registered_rate(photons[1], s).mean()
                      - MEAN_OBSERVED_RATE_HZ, 0, 1e8)
    rates_hz = registered_rate(photons, scale_hz)
    assert np.isclose(rates_hz[1].mean(), MEAN_OBSERVED_RATE_HZ)
    g2 = np.array([shuffled_g2(case) for case in rates_hz])
    # The same deterministic envelope in every shot must normalize to unity.
    common = np.repeat(rates_hz[1].mean(axis=0, keepdims=True), 3, axis=0)
    assert np.max(np.abs(shuffled_g2(common)[:hold_samples // 2] - 1)) < 1e-10

    time_us = np.arange(hold_samples) * 1e6 / sample_rate_hz
    show = (time_us > 1) & (time_us <= 400)
    fig, (rate_ax, corr_ax) = plt.subplots(1, 2, figsize=(10.3, 4.1),
                                           layout="constrained")
    colors = ["#196384", "#bb5626"]
    names = ["Clean pump", "Recorded pump FM"]
    for j, (name, color) in enumerate(zip(names, colors)):
        rate_ax.plot(time_us, rates_hz[j].mean(axis=0)/1e6, color=color,
                     linewidth=1.6, label=name)
        corr_ax.semilogx(time_us[show], g2[j, show], label=name, color=color,
                         linewidth=1.8)
    low_hz, high_hz = np.percentile(rates_hz[1], [10, 90], axis=0)
    rate_ax.fill_between(time_us, low_hz/1e6, high_hz/1e6, color=colors[1],
                         alpha=.16, label="Recorded FM, 10th–90th percentile")
    rate_ax.set(xlabel="Time into 1 ms hold (µs)", ylabel="Registered rate (Mcps)",
                title="Spread over 32 simulated shots", xlim=(0, 1000), ylim=(0, None))
    corr_ax.axhline(1, color="#797575", linestyle="--", linewidth=1)
    corr_ax.set(xlabel="Photon-pair delay (µs)", ylabel="Shot-shuffled normalized g²",
                title="Correlations during the hold", xlim=(1, 400))
    for ax in (rate_ax, corr_ax):
        ax.grid(True, alpha=.2)
        ax.legend(frameon=False, fontsize=9)
    fig.suptitle("Dy density ordering at 1.10 times threshold · electronic state eliminated")
    fig.savefig(HERE / "ramp_correlations.png", dpi=180)
    for delay_us in (1.1, 5, 20, 50, 100, 200, 400):
        k = np.abs(time_us - delay_us).argmin()
        print(f"{time_us[k]:8.3f} µs   clean {g2[0, k]:.5f}   FM {g2[1, k]:.5f}")
    print("Mean registered rates (Mcps):", rates_hz.mean(axis=(1, 2))/1e6)


if __name__ == "__main__":
    main()
