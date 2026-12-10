"""Plot the cavity light and atomic diffraction from paired pump-ramp simulations.

Run next to results.npz. Each noisy or tone-driven realization is compared with
its own clean realization at the same time, using the same initial atomic seed.
Shading and printed ranges describe the simulated shots, not uncertainties on
the mean. The release kinetic energy includes coherent recoil peaks.
"""
from pathlib import Path
import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, sosfiltfilt


CASES = ("Clean", "Measured FM", "100 kHz FM")
COLORS = ("#262a32", "#087e83", "#ce6531")
MARKERS = ("o", "o", "^")
HOLD_START_S = 5e-3
RECOIL_NK = 107.647  # E_r / k_B, 162Dy at 741 nm


def fast_photons(full_photon, fs_hz):
    """Separate driven photon fluctuations from the slow ordering transient."""
    t_s = np.arange(full_photon.shape[-1])/fs_hz
    bandpass = butter(3, (30e3, 1e6), btype="bandpass", fs=fs_hz, output="sos")
    fast = sosfiltfilt(bandpass, full_photon, axis=-1)
    # Drop the edge response of the zero-phase measurement filter.
    hold = (t_s > .00503) & (t_s < .00597)
    relative = 100*fast/full_photon[:, :, hold].mean(axis=2)[:, :, None]
    rms = np.sqrt(np.mean(relative[:, :, hold]**2, axis=2))
    return t_s, relative, rms


def print_summary(time_s, obs, fast_rms):
    # Integrate only full-power samples. Endpoints count half a sample.
    hold = time_s >= HOLD_START_S - 1e-12
    n_hold = np.trapz(obs[:, :, hold, 0], x=time_s[hold], axis=2)
    n_hold /= time_s[hold][-1] - time_s[hold][0]
    release = obs[:, :, -1, :]
    quantities = {
        "Hold-average intracavity photons": n_hold,
        "Release intracavity photons": release[:, :, 0],
        "Release checkerboard peaks (% atoms)": 100 * release[:, :, 2],
        "Release pump-axis ±2ħk peaks (% atoms)": 100 * release[:, :, 3],
        "Release central peak (% atoms)": 100 * release[:, :, 5],
        "Release kinetic energy / k_B (nK)": RECOIL_NK * release[:, :, 4],
        "30 kHz–1 MHz photon RMS (% of hold mean)": fast_rms,
    }
    print(f"{obs.shape[1]} shots per case. Median [10th, 90th percentiles].")
    for name, values in quantities.items():
        print(f"\n{name}")
        for case, label in enumerate(CASES):
            low, middle, high = np.percentile(values[case], [10, 50, 90])
            delta_low, delta_middle, delta_high = np.percentile(
                values[case] - values[0], [10, 50, 90])
            print(f"  {label:12s} {middle:9.5g} [{low:.5g}, {high:.5g}]"
                  f"   paired shift {delta_middle:+.5g} [{delta_low:+.5g}, {delta_high:+.5g}]")


def trace_panel(ax, time_ms, values, ylabel, title):
    for case in (1, 2, 0):
        low, middle, high = np.percentile(values[case], [10, 50, 90], axis=0)
        ax.fill_between(time_ms, low, high, color=COLORS[case], alpha=.15, linewidth=0)
        ax.plot(time_ms, middle, color=COLORS[case], label=CASES[case],
                linestyle=("--" if case == 0 else "-"), linewidth=(1.7 if case == 0 else 1.25))
    ax.axvline(5, ls=":", color=".38", lw=1)
    ax.set(xlim=(4, 6), ylabel=ylabel, title=title)
    ax.margins(y=.1)


def paired_panel(ax, values, ylabel, title):
    # Every point is one noisy/tone result minus its paired clean shot.
    for case in (1, 2):
        delta = values[case] - values[0]
        offsets = np.linspace(-.15, .15, len(delta)) if len(delta) > 1 else np.zeros(1)
        ax.scatter(case + offsets, delta, color=COLORS[case], marker=MARKERS[case],
                   s=24, alpha=.65, edgecolors="white", linewidths=.35, zorder=3)
        ax.hlines(np.median(delta), case-.25, case+.25, colors=COLORS[case], lw=2, zorder=4)
    ax.axhline(0, color=".35", ls=":", lw=1)
    ax.set(xticks=(1, 2), xticklabels=CASES[1:], xlim=(.5, 2.5), ylabel=ylabel, title=title)


def plot(time_s, obs, rf_time_s, rf_percent, output):
    fig, axs = plt.subplots(3, 2, figsize=(11.5, 8.9),
                            gridspec_kw={"width_ratios": [1.65, 1]})
    show = time_s >= .003995
    time_ms = 1e3*time_s[show]
    trace_panel(axs[0, 0], time_ms, obs[:, :, show, 0], "Intracavity photons",
                "Cavity light during the ramp and hold")
    trace_panel(axs[1, 0], time_ms, 100*obs[:, :, show, 2], "Atoms in four peaks (%)",
                "Population at (±ħk, ±ħk)")
    paired_panel(axs[0, 1], obs[:, :, -1, 0], "Difference (photons)",
                 "Photon number just before release")
    paired_panel(axs[1, 1], 100*obs[:, :, -1, 2], "Difference (percentage points)",
                 "Checkerboard population at release")
    # A representative seed is chosen with median clean brightness at 5.55 ms.
    sample = np.argmin(abs(time_s-.00555))
    clean = obs[0,:,sample,0]
    shot = np.argsort(clean)[len(clean)//2]
    zoom = (.00553 <= rf_time_s) & (rf_time_s <= .00557)
    for case in (1, 2, 0):
        axs[2,0].plot((rf_time_s[zoom]-.00553)*1e6, rf_percent[case,shot,zoom],
                      color=COLORS[case], linewidth=(1.5 if case==0 else 1.25),
                      ls=("--" if case==0 else "-"))
    axs[2,0].set(xlim=(0,40), xlabel="Time after 5.53 ms (µs)",
                 title="Photon fluctuations, one matched shot",
                 ylabel="30 kHz–1 MHz signal\n(% of mean photons during hold)")
    paired_panel(axs[2, 1], RECOIL_NK*obs[:,:,-1,4], "Difference in E/k$_B$ (nK)",
                 "Kinetic energy at release")
    axs[1, 0].set_xlabel("Time since pump ramp began (ms)")
    axs[0, 0].tick_params(labelbottom=False)
    for ax in axs.flat:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.16)
        ax.tick_params(color=".6")
    fig.suptitle("Cavity self-organization with measured laser frequency noise",
                 x=.09, ha="left", y=.978, weight="bold", fontsize=16)
    fig.text(.09, .934, "5 ms linear power ramp to 1.10 × threshold   ·   1 ms hold   ·   release at 6 ms",
             fontsize=10, color=".32")
    handles, labels = axs[0, 0].get_legend_handles_labels()
    fig.legend([handles[i] for i in (2, 0, 1)], [labels[i] for i in (2, 0, 1)],
               loc="upper left", bbox_to_anchor=(.08, .921), ncol=3, frameon=False,
               fontsize=10)
    fig.subplots_adjust(left=.09, right=.97, top=.85, bottom=.10, wspace=.31, hspace=.47)
    fig.text(.09, .028, "Shading spans the middle 80% of shots. Each point on the right is paired with its clean shot. Bars mark medians.",
             color=".30", fontsize=9)
    fig.savefig(output, dpi=190, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="?", type=Path, default=Path(__file__).with_name("results.npz"))
    args = parser.parse_args()
    with np.load(args.results) as record:
        time_s, obs = record["t_s"], record["obs"]
        fast_time, fast_percent, fast_rms = fast_photons(record["full_photon"], float(record["sample_rate_hz"]))
    if obs.shape[0] != 3 or obs.shape[2] != len(time_s) or obs.shape[-1] != 8:
        raise ValueError("Expected clean, measured, tone trajectories with eight observables.")
    if abs(time_s[-1] - .006) > 1e-5 or not np.all(np.diff(time_s) > 0):
        raise ValueError("Expected ordered samples ending at the 6 ms release.")
    print_summary(time_s, obs, fast_rms)
    figure_name = "cavity_ramp.png" if args.results.stem == "results" else args.results.stem + ".png"
    plot(time_s, obs, fast_time, fast_percent, args.results.with_name(figure_name))
