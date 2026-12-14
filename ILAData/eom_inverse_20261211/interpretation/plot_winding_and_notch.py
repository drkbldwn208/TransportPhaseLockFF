"""Show measured optical rotation and predicted disturbance rejection for a band notch."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from band_notch_test import HERE, SCAN, fld9, installed_response, notch, optical_plant, unit_return


def main():
    data = pd.read_csv(next((SCAN / "raw").glob("optical*.csv")))
    data = data[data.valid].copy()
    data["f_hz"] = data.frequency_hz.round().astype(int)
    cluster = data[data.f_hz.between(195000, 235000)]
    fig, (phase_ax, rejection_ax) = plt.subplots(2, 1, figsize=(9, 7), layout="constrained")
    for repeat, points in cluster.groupby("repeat"):
        points = points.sort_values("f_hz")
        h = (points.fm_real_hz_per_v + 1j * points.fm_imag_hz_per_v).to_numpy()
        # Adjacent complex products measure local rotation independently in each repeat.
        increment_deg = np.angle(h[1:] * h[:-1].conj(), deg=True)
        phase_ax.plot(points.f_hz/1000, np.r_[0, np.cumsum(increment_deg)],
                      lw=1.2, label=f"Repeat {repeat}")
    phase_ax.axvline(220.625, color=".4", ls=":", label="Weakest response")
    phase_ax.axhline(-360, color=".6", ls="--", lw=.8)
    phase_ax.set(xlabel="Modulation frequency (kHz)", ylabel="Accumulated angle (°)",
                 title="Measured optical FM phase change from 195 kHz", xlim=(195, 235))
    phase_ax.legend(ncol=3, fontsize=8)

    f_hz = np.arange(50000., 580001., 25.)
    unit = unit_return(f_hz, optical_plant(f_hz), None)
    tests = pd.read_csv(HERE / "band_notch_test.csv")
    caps = [
        ("Installed RP, FLI 9", "installed", False, 215, 30, 0),
        ("Installed RP + notch, FLI 9", "installed", False, 212, 12, 12),
        ("Broad notch alone on RP, FLI 9 + FLD 9", "bypass", True, 212, 80, 20),
    ]
    for label, base, lead, center, width, depth in caps:
        row = tests[(tests.RP_base == base) & (tests.FLD9 == lead) &
                    (tests.center_kHz == center) & (tests.pole_bandwidth_kHz == width) &
                    (tests.depth_dB == depth)].iloc[0]
        loop = row.gain_V_V * unit * notch(f_hz, center, width, depth)
        if base == "installed":
            loop *= installed_response(f_hz)
        if lead:
            loop *= fld9(f_hz)
        rejection_ax.plot(f_hz/1000, 20*np.log10(abs(1+loop)), lw=1.5, label=label)
    rejection_ax.axhline(0, color=".4", ls="--", lw=.8)
    rejection_ax.set(xlabel="Disturbance frequency (kHz)", ylabel="Rejection (dB, positive = quieter)",
                     title="Composite-loop prediction at a common peaking limit on the fit and measured mean",
                     xlim=(50, 420))
    rejection_ax.legend(fontsize=8)
    for ax in (phase_ax, rejection_ax):
        ax.grid(alpha=.2)
    fig.savefig(HERE / "winding_and_band_notch.png", dpi=160)


if __name__ == "__main__":
    main()
