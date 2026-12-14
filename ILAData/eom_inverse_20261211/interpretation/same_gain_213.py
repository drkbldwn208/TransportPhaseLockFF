"""Compare FLI 9 loop predictions at one fixed electronics gain near 213 kHz."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from rejection_175 import HERE, SCAN, installed_response, modes, optical_plant, unit_return


def main():
    frequency_hz = np.arange(205_000., 216_001., 10.)
    gain_v_per_v = 0.58  # FALC magnitude at 200 kHz, chosen for comparison
    plant = optical_plant(frequency_hz)
    bypass = gain_v_per_v * unit_return(frequency_hz, plant, None)
    installed = bypass * installed_response(frequency_hz)
    proposed = gain_v_per_v * unit_return(frequency_hz, plant, SCAN / "inverse_sos.csv")
    weights = pd.read_csv(SCAN / "design_modes.csv")
    local = weights[weights.center_kHz.between(160, 180)]
    correction = modes(frequency_hz, local.center_kHz.to_numpy(), local.width_kHz.to_numpy())
    half_local = proposed - 0.5 * bypass * (correction @ np.r_[local.real_weight, local.imag_weight])

    fig, axes = plt.subplots(3, 1, figsize=(8.1, 6.3), sharex=True, layout="constrained")
    for label, loop, color, style in [
        ("Installed", installed, "#8c522e", "-"),
        ("Proposed", proposed, "#176998", "-"),
        ("Half correction near 175 kHz", half_local, "#277652", "--"),
    ]:
        phase_deg = np.rad2deg(np.unwrap(np.angle(loop)))
        # Display the continuous branch nearest -180 degrees at 210 kHz.
        phase_deg -= 360 * np.round((phase_deg[frequency_hz == 210000].item() + 180) / 360)
        for ax, y in zip(axes, [20*np.log10(abs(loop)), phase_deg, -20*np.log10(abs(1+loop))]):
            ax.plot(frequency_hz/1000, y, color=color, ls=style, lw=1.8, label=label)
    axes[0].legend(fontsize=9, ncol=3, loc="upper left")
    for ax, target, ylabel in zip(axes, [0, -180, 0], [
        "Loop gain (dB)", "Loop phase (°)", "Disturbance gain (dB)\npositive = louder"
    ]):
        ax.axhline(target, color=".38", lw=.8, ls=":")
        ax.axvline(213, color=".55", lw=.8, ls=":")
        ax.set_ylabel(ylabel)
        ax.grid(alpha=.18)
    axes[-1].set(xlabel="Frequency (kHz)", xlim=(205, 216), xticks=np.arange(205, 217))
    axes[0].set_ylim(top=12)
    fig.suptitle("Same FALC gain for all three filters · FLI 9 only · 0.58 V/V at 200 kHz")
    fig.savefig(HERE / "same_gain_213.png", dpi=160)


if __name__ == "__main__":
    main()
