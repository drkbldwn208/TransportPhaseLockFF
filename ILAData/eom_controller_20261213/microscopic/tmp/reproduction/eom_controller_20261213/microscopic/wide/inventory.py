"""Check which local optical FM structures survive on the fourth repeat.

Read the December 11 sweeps and existing complex fit poles, without writing
to the measurement archive. All frequencies and widths below are in kHz.
The voltage is measured at the preamp input, upstream of the high-voltage
amplifier. Nothing here identifies a mechanical displacement eigenvector.
"""

from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "eom_inverse_20261211"
windows = {
    "50": (30, 67),
    "low": (67, 99),
    "175": (151, 191),
    "298": (280, 313),
    "325": (309, 349),
    "400": (355, 450),
    "550_detail": (503, 582),
    "850": (805, 910),
}


def rms(y):
    return np.sqrt(np.mean(np.abs(y) ** 2))


def signed_fit(f, h, ftest, w, poles, b, r):
    """Impose one shared optical phase, local linear delay and real couplings.

    The constant phase approximates smooth electronic/background phase at
    this band's center. The delay fixes its slope. This local approximation
    need not extrapolate to DC, where a real transfer function is required.
    """
    midpoint = np.mean(f)
    phase0 = np.angle(b)
    f0, widths = np.abs(poles), 2 * poles.imag
    gain = (r * np.exp(-1j * phase0)).real
    initial = np.r_[phase0, abs(b), f0, widths, gain]
    n = len(f0)

    def value(x, params):
        phase, a = params[:2]
        freq, width, g = np.split(params[2:], 3)
        common = np.exp(1j * (phase - 2 * np.pi * (x - midpoint) * 1e3 * 185e-9))
        modal = np.zeros_like(x, complex)
        for fj, Bj, Gj in zip(freq, width, g):
            modal += Gj * fj * Bj / (fj**2 - x**2 + 1j * x * Bj)
        return common * (a + modal)

    def resid(params):
        e = w * (value(f, params) - h)
        return np.r_[e.real, e.imag]

    # Stay near each initial fitted mode, preventing reordering when the fit is weak.
    lower = np.r_[phase0 - 1.0, 0.0, f0 - widths, widths / 5, np.full(n, -np.inf)]
    upper = np.r_[phase0 + 1.0, np.inf, f0 + widths, widths * 5, np.full(n, np.inf)]
    sol = least_squares(resid, initial, bounds=(lower, upper), max_nfev=1500)
    assert sol.success
    phase, a = sol.x[:2]
    freqs, widths, gs = np.split(sol.x[2:], 3)
    # p=s/(2 pi), with p in kHz. A positive Re(p) would be a RHP zero.
    # Substituting the zero-output condition u = -sum(q_j)/a into
    # the oscillator equations avoids a poorly scaled high-order polynomial.
    coupling = gs * freqs * widths / a
    stiffness = np.diag(freqs**2) + np.outer(coupling, np.ones(n))
    dynamics = np.block(
        [[np.zeros((n, n)), midpoint * np.eye(n)], [-stiffness / midpoint, -np.diag(widths)]]
    )
    roots = np.linalg.eigvals(dynamics)
    for z in roots:
        assert abs(a + np.sum(gs * freqs * widths / (freqs**2 + z**2 + z * widths))) < 1e-6
    return value(ftest, sol.x), a, phase, freqs, widths, gs, roots


def fit_window(name, data, roots):
    lo, hi = windows[name]
    local = data[data.f.between(lo, hi)]
    train = local[local.repeat < 4].groupby("f").h.mean()
    test = local[local.repeat == 4].groupby("f").h.mean()
    f, h = train.index.values, train.values
    ft, ht = test.index.values, test.values
    weights = np.sqrt(np.clip(np.gradient(f) / np.median(np.diff(f)), 0.25, 4))
    records = roots[(roots.band == name) & (roots.variant == "nominal")]
    pole_set = records[records.kind == "pole"]
    poles = (pole_set.center_kHz + 0.5j * pole_set.signed_full_width_kHz).values

    # R_j multiplies -b_j/(f-f_j-i b_j), with b_j the half width.
    # At resonance the individual contribution is -i R_j.
    def basis(x):
        terms = [x * 0 + 1, (x - f.mean()) / np.ptp(f)]
        terms += [-p.imag / (x - p) for p in poles]
        return np.column_stack(terms)

    def refit(mask):
        a = basis(f)[:, mask]
        c = np.linalg.lstsq(weights[:, None] * a, weights * h, rcond=None)[0]
        return c, rms(basis(ft)[:, mask] @ c - ht)

    c, full = refit(slice(None))
    bg = basis(poles.real)[:, :2] @ c[:2]
    pole_rows = []
    for j, p in enumerate(poles):
        mask = np.arange(len(c)) != 2 + j
        _, removed = refit(mask)
        rel = c[2 + j] / bg[j]
        near = abs(f - p.real) <= p.imag
        pole_rows.append(
            dict(
                band=name,
                center_kHz=p.real,
                width_kHz=2 * p.imag,
                decay_us=1000 / (2 * np.pi * p.imag),
                n_frequencies_within_width=near.sum(),
                relative_G_real=rel.real,
                relative_G_imag=rel.imag,
                repeat4_full_rms_MHz_V=full,
                repeat4_without_rms_MHz_V=removed,
                removed_error_reduction_pct=100 * (1 - (full / removed) ** 2),
            )
        )
    baseline = np.polyfit(f, h, 1)
    summary = dict(
        band=name,
        low_kHz=lo,
        high_kHz=hi,
        n_f_test=len(test),
        spacing_median_kHz=np.median(np.diff(f)),
        baseline_rms_MHz_V=rms(np.polyval(baseline, ft) - ht),
        test_rms_MHz_V=full,
        repeat_floor_MHz_V=rms((train - test).dropna().values),
    )
    signed = []
    if name in ["low", "175", "298", "550_detail", "850"]:
        htest, a, phase, freqs, widths, gs, zs = signed_fit(f, h, ft, weights, poles, c[0], c[2:])
        summary["signed_model_rms_MHz_V"] = rms(htest - ht)
        for fj, Bj, Gj in zip(freqs, widths, gs):
            signed.append(
                dict(
                    band=name,
                    kind="pole",
                    center_kHz=np.sqrt(fj**2 - Bj**2 / 4),
                    full_width_kHz=Bj,
                    G_MHz_V=Gj,
                    G0_MHz_V=a,
                    phase_center_deg=np.rad2deg(phase),
                )
            )
        for z in zs[zs.imag > 0]:
            signed.append(
                dict(band=name, kind="zero", center_kHz=z.imag, full_width_kHz=-2 * z.real)
            )
    return summary, pole_rows, signed


if __name__ == "__main__":
    raw = pd.read_csv(next((DATA / "raw").glob("*.csv")))
    data = raw[raw.valid & raw["flags"].fillna("").eq("")].copy()
    data["f"] = data.frequency_hz.round() / 1000
    data["h"] = (data.fm_real_hz_per_v + 1j * data.fm_imag_hz_per_v) / 1e6
    roots = pd.read_csv(DATA / "fit/resonance_roots.csv")
    all_rows, pole_rows, signed_rows = [], [], []
    for key in windows:
        summary, p, s = fit_window(key, data, roots)
        all_rows.append(summary)
        pole_rows += p
        signed_rows += s
    for name, rows in [
        ("band_checks", all_rows),
        ("ablation", pole_rows),
        ("signed_local", signed_rows),
    ]:
        pd.DataFrame(rows).to_csv(HERE / (name + ".csv"), index=False, float_format="%.7g")

    # Keep even the affine-background roots for traceability. Confidence is
    # a judgement about the structure, never a unique mechanical assignment.
    levels = {
        "50": ["broad trend"],
        "low": ["moderate", "strong", "moderate"],
        "175": ["strong", "strong"],
        "298": ["moderate", "strong"],
        "325": ["weak"],
        "400": ["weak", "weak", "weak"],
        "550_detail": [
            "moderate",
            "moderate",
            "moderate",
            "moderate",
            "weak",
            "moderate",
            "moderate",
        ],
        "850": ["coarse", "coarse"],
    }
    selected = roots[(roots.variant == "nominal") & roots.band.isin(windows)].copy()
    root_rows = []
    for band, (lo, hi) in windows.items():
        group = selected[selected.band == band]
        for kind in ["pole", "zero"]:
            rows = group[group.kind == kind].sort_values("center_kHz")
            index = 0
            for _, q in rows.iterrows():
                x, y = q.center_kHz, q.signed_full_width_kHz
                if not lo <= x <= hi or abs(y) > hi - lo and band != "50":
                    judgement = "affine background only"
                else:
                    judgement = levels[band][index]
                    index += 1
                root_rows.append(
                    dict(
                        fit_band=band,
                        lo_kHz=lo,
                        hi_kHz=hi,
                        kind=kind,
                        real_s_over_2pi_kHz=-y / 2,
                        imag_s_over_2pi_kHz=x,
                        signed_width_kHz=y,
                        evidence=judgement,
                    )
                )
            assert index == len(levels[band])
    pd.DataFrame(root_rows).to_csv(HERE / "root_inventory.csv", index=False, float_format="%.7g")
    evaluated = pd.DataFrame(all_rows).set_index("band")
    archived = pd.read_csv(DATA / "fit/validation.csv")
    reference = archived[archived.variant == "nominal"].set_index("band")
    np.testing.assert_allclose(
        evaluated.test_rms_MHz_V, reference.loc[evaluated.index].test_rms_MHz_V, rtol=1e-6
    )
