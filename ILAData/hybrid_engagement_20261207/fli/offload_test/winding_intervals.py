"""How often can an interrogation of a given length avoid an optical phase winding?"""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


def winding_record(path):
    with np.load(path) as data:
        fs_hz = float(data["sample_rate_hz"])
        z = data["i_adc_counts"].astype("complex64")
        z.imag = data["q_adc_counts"]
    phase_step_rad = np.angle(z[1:] * z[:-1].conj())
    phase_rad = np.r_[0, np.cumsum(phase_step_rad, dtype=float)] + np.angle(z[0])
    preferred_rad = np.angle(np.mean(z / abs(z), dtype="complex128"))
    turns = (phase_rad - preferred_rad) / (2 * np.pi)
    index = np.rint(turns).astype("int32")
    # Require the phase to enter ±0.1 turn of a new equivalent lock point.
    visits = np.flatnonzero(abs(turns - index) < 0.1)
    winding_samples = visits[1:][np.diff(index[visits]) != 0]
    edges_s = np.r_[0, winding_samples, len(z)] / fs_hz
    return fs_hz, turns, np.diff(edges_s)


def fraction_without_winding(gaps_s, interval_s):
    # Within each gap only the first (gap − interval) seconds can start a good interval.
    return np.maximum(gaps_s - interval_s, 0).sum() / (gaps_s.sum() - interval_s)


def main():
    out = Path(__file__).resolve().parent
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained")
    rows = []
    for label, prefix, color in [("Off", "no", "#52657e"),
                                 ("Intermediate", "intermediate", "#00716d"),
                                 ("High", "high", "#b45b21")]:
        path, = (Path.home() / "Downloads").glob(f"{prefix} p gain_ch0_D2_20261207_*.npz")
        fs_hz, turns, gaps_s = winding_record(path)
        intervals_ms = np.geomspace(.01, 30, 230)
        fraction = [fraction_without_winding(gaps_s, t * .001) for t in intervals_ms]
        axes[1].semilogx(intervals_ms, 100 * np.array(fraction), color=color, label=label)
        # Display the full-rate phase range in each bin.
        block_n = 4096
        blocks = turns[:len(turns)//block_n*block_n].reshape(-1, block_n)
        time_ms = (np.arange(len(blocks))+.5) * block_n * 1000 / fs_hz
        axes[0].fill_between(time_ms, blocks.min(axis=1)-turns[0], blocks.max(axis=1)-turns[0],
                             color=color, linewidth=.8, label=label)
        row = {"setting": label, "capture": path.name}
        for interval_ms in (.1, .5, 1, 5, 10):
            row[f"no_winding_{interval_ms:g}ms_fraction"] = fraction_without_winding(
                gaps_s, interval_ms * .001)
        print(row)
        rows.append(row)
    axes[0].set(xlabel="Time (ms)", ylabel="Signed phase change (turns)",
                title="Optical beat relative to its reference")
    axes[1].set(xlabel="Observation time (ms)", ylabel="Start times with no center change (%)",
                title="No confirmed visit to a different phase center",
                ylim=(0, 102))
    for ax in axes:
        ax.grid(alpha=.23)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False)
    fig.savefig(out / "winding_intervals.png", dpi=165)
    with (out / "winding_intervals.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
