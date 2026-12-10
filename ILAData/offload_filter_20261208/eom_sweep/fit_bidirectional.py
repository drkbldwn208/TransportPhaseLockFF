"""Estimate local optical FM poles from the direction-averaged Red Pitaya sweep."""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from numpy.polynomial import Polynomial
from scipy.optimize import least_squares


def direction_means(rows, region):
    groups = {}
    for row in rows:
        if row["valid"] != "True" or row["scan_pass"] not in (region+"_forward", region+"_backward"):
            continue
        key = (float(row["frequency_hz"]), row["scan_pass"])
        h = complex(float(row["fm_real_hz_per_v"]), float(row["fm_imag_hz_per_v"]))
        groups.setdefault(key, []).append(h / 1e6)
    f_hz = sorted({f for f, _ in groups if (f, region+"_forward") in groups
                   and (f, region+"_backward") in groups})
    h = [[np.mean(groups[f, region+"_"+d]) for d in ("forward", "backward")] for f in f_hz]
    return np.array(f_hz), np.array(h)  # MHz/V


def fit_local(f_khz, h, seeds_khz):
    # Positive-frequency approximation, stable damped modes in parallel with
    # a smooth complex background. Frequencies and full pole widths are in kHz.
    x = f_khz - 209
    def evaluate(params):
        poles = params[::2] + 0.5j * params[1::2]
        basis = np.column_stack([np.ones_like(x), x] + [1/(x-p) for p in poles])
        coefficients = np.linalg.lstsq(basis, h, rcond=None)[0]
        return basis @ coefficients - h, poles, coefficients
    def residual(params):
        err, _, _ = evaluate(params)
        return np.r_[err.real, err.imag]
    initial = np.column_stack([np.asarray(seeds_khz)-209, np.ones(len(seeds_khz))]).ravel()
    sol = least_squares(residual, initial, bounds=(np.tile([min(x), 0.03], len(seeds_khz)),
                                                   np.tile([max(x), 20.], len(seeds_khz))))
    err, poles, coeff = evaluate(sol.x)
    background = Polynomial(coeff[:2])
    den = Polynomial.fromroots(poles)
    num = background * den
    for p, residue in zip(poles, coeff[2:]):
        num += residue * divmod(den, Polynomial([-p, 1]))[0]
    def response(freq_khz):
        offset = np.asarray(freq_khz) - 209
        return background(offset) + sum(r/(offset-p) for p, r in zip(poles, coeff[2:]))
    return poles+209, num.roots()+209, np.sqrt(np.mean(abs(err)**2)), response


def main(csv_path):
    with csv_path.open() as src:
        rows = list(csv.DictReader(src))
    fig, axes = plt.subplots(2, 2, figsize=(10.4, 6.1), sharex="col", layout="constrained")
    for col, region in enumerate(("wide", "fine")):
        f_hz, directions = direction_means(rows, region)
        f = f_hz/1e3
        h = directions.mean(axis=1)
        if region == "fine":
            keep = (f >= 203.999) & (f <= 211.001)
            for label, y in zip(("both", "forward", "backward"), (h, *directions.T)):
                poles, zeros, rms, model = fit_local(f[keep], y[keep], [207.6, 209.5])
                print(label, "complex frequencies in kHz, width = 2 x imaginary part")
                print("poles", poles, "zeros", zeros, "RMS MHz/V", rms)
                if label == "both":
                    fit_f = np.linspace(f[keep].min(), f[keep].max(), 700)
                    fit_h = model(fit_f)
                    for ax, transform in zip(axes[:,col], (np.abs, lambda z: np.angle(z, deg=True))):
                        ax.plot(fit_f, transform(fit_h), color="C1", label="Two-mode fit")
        for ax, transform in zip(axes[:,col], (np.abs, lambda z: np.angle(z, deg=True))):
            ax.plot(f, transform(h), ".", color="C0", ms=8, label="Complex mean")
            ax.grid(alpha=.25)
        axes[1,col].set_xlabel("Drive frequency (kHz)")
        axes[0,col].set_title("Wide survey" if col == 0 else "Resonance region")
    axes[0,1].legend()
    axes[0,0].set_ylabel("Optical FM gain (MHz/V)")
    axes[1,0].set_ylabel("Optical FM phase (degrees)")
    fig.savefig(Path(__file__).with_name("bidirectional_fit.png"), dpi=170)


if __name__ == "__main__":
    import sys
    main(Path(sys.argv[1]))
