"""Rebuild the optical FM/V and modal-response figures from the archived lab sweeps.

Run inside the TransportPhaseLockFF checkout. Report source and the two vector
PDFs alone suffice to compile the note elsewhere.
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DATA = ROOT / "ILAData"
FIT = DATA / "eom_inverse_20261211" / "noise_optimized"
BLUE, ORANGE, GREEN = "#1c5f91", "#cb731d", "#133d30"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.1, "axes.titlesize": 8.9,
    "axes.titleweight": "semibold", "axes.titlelocation": "left",
    "axes.labelsize": 8.2, "axes.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "xtick.labelsize": 7.3, "ytick.labelsize": 7.3,
    "xtick.major.size": 3, "ytick.major.size": 3, "legend.fontsize": 7.5,
    "pdf.fonttype": 42, "axes.axisbelow": True,
})


def read_sweep(path, repeats):
    """Complex FM/V mean of unflagged observations at each measured frequency."""
    df = pd.read_csv(path)
    mask = df.valid.astype(str).str.lower().eq("true") & df["flags"].fillna("").eq("")
    df = df[mask & df["repeat"].isin(repeats)].copy()
    df["f_khz"] = df.frequency_hz.round() / 1e3
    df["h_mhz_v"] = (df.fm_real_hz_per_v + 1j*df.fm_imag_hz_per_v) / 1e6
    df = df[df.f_khz.between(192, 251) & np.isfinite(df.h_mhz_v)]
    return df.groupby("f_khz").h_mhz_v.mean().sort_index()


def main():
    current = FIT.parent / "raw" / "optical_bypass_20261211_160639_562998.csv"
    previous = DATA / "eom_sweep_20261210" / "optical_bypass_20261210_172008_969069.csv"
    train = read_sweep(current, [1, 2, 3])
    held = read_sweep(current, [4])
    old = read_sweep(previous, [1, 2, 3, 4])

    modes = pd.read_csv(FIT / "mechanical_modes.csv")
    zeros = pd.read_csv(FIT / "mechanical_zeros.csv")
    f0 = modes.center_kHz.to_numpy()
    b = modes.width_kHz.to_numpy()
    amplitude = modes.signed_weight_MHz_per_V.to_numpy()
    delay_s = 185e-9

    def modal_sum(f_khz):
        f = np.asarray(f_khz)[:, None]
        return (f0*b / (f0**2 - f**2 + 1j*b*f)) @ amplitude

    def delay(f_khz):
        return np.exp(-2j*np.pi*f_khz*1e3*delay_s)

    # Archived mode parameters are fixed. The real feedthrough minimizing
    # the same weighted complex LS objective is a weighted real mean.
    f_train = train.index.to_numpy()
    weights_squared = np.clip(np.gradient(f_train) / np.median(np.diff(f_train)), .25, 4)
    direct = np.average((train.to_numpy()/delay(f_train) - modal_sum(f_train)).real,
                        weights=weights_squared)

    def plant(f_khz):
        return delay(f_khz) * (direct + modal_sum(f_khz))

    for name, series, expected in [("training", train, .1760635074),
                                   ("held-out repeat", held, .2128097374),
                                   ("earlier run", old, .1825789010)]:
        err = plant(series.index.to_numpy()) - series.to_numpy()
        rms = np.sqrt(np.mean(np.abs(err)**2))
        print(f"{name}: {series.size} frequencies, complex RMS {rms:.6f} MHz/V")
        np.testing.assert_allclose(rms, expected, atol=2e-9)

    f_plot = np.linspace(195, 251, 2801)
    panels = [
        ("In-phase response", "Re $H$ (MHz/V)", np.real),
        ("Quadrature response", "Im $H$ (MHz/V)", np.imag),
        ("Magnitude", r"$|H|$ (dB re 1 MHz/V)", lambda h: 20*np.log10(np.abs(h))),
        ("Unwrapped phase", "Phase (degrees)", lambda h: np.rad2deg(np.unwrap(np.angle(h)))),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(6.6, 4.1), sharex=True)
    fig.subplots_adjust(left=.107, bottom=.115, right=.988, top=.848, wspace=.30, hspace=.39)
    for ax, (title, ylabel, transform) in zip(axes.flat, panels):
        for series, color, label, marker in [
            (old, ORANGE, "Dec 10 sweep", "x"),
            (held, BLUE, "Dec 11 repeat 4", "."),
        ]:
            # Every trace is unwrapped independently in increasing frequency.
            ax.plot(series.index, transform(series.to_numpy()), marker, color=color,
                    alpha=.68, ms=2.5, mew=.6, label=label)
        ax.plot(f_plot, transform(plant(f_plot)), color=GREEN, lw=1.28, label="Six-mode prediction")
        ax.grid(color="#dfe4e7", linewidth=.55)
        ax.set(title=title, ylabel=ylabel, xlim=(194, 252), xticks=[195, 205, 215, 225, 235, 245])
    for ax in axes[1]:
        ax.set_xlabel("Drive frequency (kHz)")
    artists, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(artists, labels, loc="upper center", ncol=3, frameon=False, handlelength=1.9,
               columnspacing=1.8, markerscale=1.8, bbox_to_anchor=(.52,.987))
    fig.savefig(HERE / "optical_response.pdf")
    plt.close(fig)

    fig, (az, at) = plt.subplots(1, 2, figsize=(6.6, 2.55))
    fig.subplots_adjust(left=.100, bottom=.218, right=.975, top=.855, wspace=.34)
    poles = -b/2 + 1j*np.sqrt(f0**2 - b**2/4)
    az.axhspan(0, 6, alpha=.09, color=ORANGE)
    az.axhline(0, color="#727777", linewidth=.7)
    az.plot(poles.imag, poles.real, "x", color=BLUE, mew=1.3, ms=5.5, label="Pole")
    az.plot(zeros.imag_s_over_2pi_kHz, zeros.real_s_over_2pi_kHz, "o", mfc="none", color=GREEN,
            mew=1.05, ms=4.8, label="Zero")
    az.set(xlim=(203, 243), ylim=(-8.5, 6.5), title="Poles and zeros near 210 kHz",
           xlabel=r"Im $s/(2\pi)$ (kHz)", ylabel=r"Re $s/(2\pi)$ (kHz)",
           xticks=[205, 215, 225, 235])
    az.legend(loc="lower right", frameon=False, handlelength=1.1)
    at.set(title="Predicted mode decay", xlabel="Time after switch-off (ms)",
           ylabel="Amplitude / initial amplitude", xlim=(-.015, 1.2), ylim=(-.025, 1.05))
    time_us = np.linspace(0, 1200, 401)
    for i, color in [(3, GREEN), (2, ORANGE)]:
        tau_us = float(1e3/(np.pi*b[i]))
        at.plot(time_us/1e3, np.exp(-time_us/tau_us), color=color, lw=1.5,
                label=f"{f0[i]:.2f} kHz, {tau_us:.0f} µs")
        at.plot(tau_us/1e3, np.exp(-1), "o", ms=3.6, color=color)
    at.axhline(np.exp(-1), color="#777c7d", linewidth=.65, ls=":")
    at.legend(loc="upper right", frameon=False, fontsize=7.1, handlelength=1.6)
    at.set_xticks([0,.3,.6,.9,1.2])
    for ax in (az, at):
        ax.grid(color="#dfe4e7", linewidth=.55)
    fig.savefig(HERE / "poles_and_decay.pdf")
    plt.close(fig)


if __name__ == "__main__":
    main()
