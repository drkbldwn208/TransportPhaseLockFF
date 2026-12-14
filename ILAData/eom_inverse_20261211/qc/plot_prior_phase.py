"""Compare optical FM winding on the original frequency grid of each dated sweep."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def complex_mean(path):
    rows = pd.read_csv(path)
    rows = rows[rows.valid & rows["flags"].fillna("").eq("")].copy()
    rows["f_hz"] = rows.frequency_hz.round().astype(int)
    rows["fm_mhz_per_v"] = (rows.fm_real_hz_per_v + 1j * rows.fm_imag_hz_per_v) / 1e6
    return rows.groupby("f_hz").fm_mhz_per_v.mean().sort_index()


def main():
    out = Path(__file__).resolve().parent
    dec8 = Path.home() / "Desktop/falcmon-rp-data/eom_fra_demod/eom_records/eom_fm_20261208T220113_318436Z.csv"
    dec10 = next((out.parent.parent / "eom_sweep_20261210").glob("optical_bypass_*.csv"))
    dec11 = next((out.parent / "raw").glob("optical*.csv"))
    fig, (phase_ax, mag_ax) = plt.subplots(1, 2, figsize=(11, 4.1), layout="constrained",
                                            gridspec_kw={"width_ratios": [1.55, 1]})
    for label, path, color, marker in [("Dec 11", dec11, "#18678a", "."),
                                       ("Dec 10", dec10, "#c4612a", "o"),
                                       ("Dec 8", dec8, "#614899", "x")]:
        h = complex_mean(path).loc[195000:235000]
        f_khz = h.index.to_numpy() / 1000
        phase_deg = np.rad2deg(np.unwrap(np.angle(h)))
        # Retain the entire original grid for unwrapping. Thin only the dense
        # December 10 markers below 215 kHz so both sets of traces remain visible.
        show = np.ones(len(h), dtype=bool)
        if label == "Dec 10":
            show = (f_khz >= 215) | np.isclose(f_khz, np.round(f_khz), atol=.001, rtol=0)
        style = dict(color=color, marker=marker, ls="-" if label == "Dec 11" else "none",
                     lw=1.25, ms=3 if label == "Dec 11" else 6, markerfacecolor="none", label=label)
        phase_ax.plot(f_khz[show], phase_deg[show], **style)
        mag_ax.plot(f_khz[show], abs(h.to_numpy()[show]), **style)
    phase_ax.axhline(-360, c=".55", ls=":", lw=1)
    phase_ax.set(xlim=(195, 235), xlabel="Drive frequency (kHz)", ylabel="Optical FM phase (°)",
                 title="Measured phase on each sweep’s own grid")
    mag_ax.set(xlim=(217.8, 225.2), ylim=(.035, 4), yscale="log", xlabel="Drive frequency (kHz)",
               ylabel="Optical FM gain (MHz/V)", title="Sampling around the optical minimum")
    for ax in (phase_ax, mag_ax):
        ax.legend(fontsize=9)
        ax.grid(alpha=.18, which="both")
    fig.savefig(out / "prior_phase_comparison.png", dpi=160)


if __name__ == "__main__":
    main()
