"""Can one real, signed oscillator model explain 151–313 kHz?

Use three independently resolved multiplets, one common prompt coefficient
and one common delay. Fit in optical frequency units. Frequencies in kHz.
"""

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from inventory import DATA, HERE, rms

# The voltage phasor is referenced to the preamp input. Positive time
# delay therefore contributes a negative slope of phase versus frequency.
raw = pd.read_csv(next((DATA / "raw").glob("*.csv")))
d = raw[raw.valid & raw["flags"].fillna("").eq("")].copy()
d["f"] = d.frequency_hz.round() / 1000
d["h"] = (d.fm_real_hz_per_v + 1j * d.fm_imag_hz_per_v) / 1e6
d = d[d.f.between(151, 313)]
train = d[d.repeat < 4].groupby("f").h.mean()
test = d[d.repeat == 4].groupby("f").h.mean()
r = pd.read_csv(DATA / "fit/resonance_roots.csv")
p = r[(r.variant == "nominal") & (r.kind == "pole") & (r.band.isin(["175", "cluster", "298"]))]
freqs = p.center_kHz.to_numpy()
width = p.signed_full_width_kHz.to_numpy()
f = train.index.values
h = train.values
ft = test.index.values
ht = test.values
# Limit the influence of changes in spacing across the fine and coarse grids.
w = np.sqrt(np.clip(np.gradient(f) / np.median(np.diff(f)), 0.25, 4))


def response(f, theta):
    a, delay_ns = theta[:2]
    centers, B, G = np.split(theta[2:], 3)
    H = np.zeros_like(f, complex)
    for fc, b, g in zip(centers, B, G):
        H += g * fc * b / (fc**2 - f**2 + 1j * f * b)
    return (H + a) * np.exp(-2j * np.pi * f * delay_ns * 1e-6)


def residual(theta):
    e = w * (response(f, theta) - h)
    return np.r_[e.real, e.imag]


initial = np.r_[1.1, 185, freqs, width, np.zeros(len(freqs))]
lower = np.r_[0.1, 50, freqs - width, width / 5, np.full(len(freqs), -12.0)]
upper = np.r_[3.0, 350, freqs + width, width * 5, np.full(len(freqs), 12.0)]


# Pole locations and widths come from three empirical windows. The initial
# weights are all zero. Also try purely positive and negative initial guesses.
def solve(x):
    result = least_squares(residual, x, bounds=(lower, upper), max_nfev=500)
    assert result.success and not np.any(result.active_mask)
    return result.x


theta = solve(initial)
for sign in (-1.0, 1.0):
    x = initial.copy()
    x[-len(freqs) :] = sign
    np.testing.assert_allclose(solve(x), theta, atol=0.001)
print("A, lag(ns)", theta[:2])
centers, B, G = np.split(theta[2:], 3)
print(np.array([centers, B, G]).T)
for a, b in ((151, 191), (192, 251), (252, 279), (280, 313), (151, 313)):
    j = (ft >= a) & (ft <= b)
    print(
        a,
        b,
        "test RMS",
        rms(ht[j] - response(ft[j], theta)),
        "floor",
        rms((test - train).dropna().loc[a:b].values),
    )
n = len(centers)
# Zero output requires the common drive to cancel the weighted mode sum.
# Eliminating that drive gives a rank-one stiffness correction.
K = np.diag(centers**2) + np.outer(G * centers * B / theta[0], np.ones(n))
dynamics = np.block([[np.zeros((n, n)), 220 * np.eye(n)], [-K / 220, -np.diag(B)]])
roots = np.linalg.eigvals(dynamics)
z = np.array(sorted(roots[roots.imag > 0], key=lambda x: x.imag))
for y in z:
    assert abs(theta[0] + np.sum(G * centers * B / (centers**2 + y**2 + B * y))) < 1e-6
print("zeros", z)
pd.DataFrame(
    dict(
        f0_kHz=centers,
        width_kHz=B,
        G_MHz_V=G,
        pole_real_kHz=-B / 2,
        pole_imag_kHz=np.sqrt(centers**2 - B**2 / 4),
        tau_us=1e3 / (np.pi * B),
    )
).to_csv(HERE / "joint_poles.csv", index=False, float_format="%.9g")
pd.DataFrame(dict(zero_real_kHz=z.real, zero_imag_kHz=z.imag)).to_csv(
    HERE / "joint_zeros.csv", index=False, float_format="%.9g"
)
old = pd.read_csv(next((DATA.parent / "eom_sweep_20261210").glob("optical_bypass*.csv")))
old = old[old.valid & old["flags"].fillna("").eq("")].copy()
old["f"] = old.frequency_hz.round() / 1000
old["h"] = (old.fm_real_hz_per_v + 1j * old.fm_imag_hz_per_v) / 1e6
old = old[old.f.between(151, 313)].groupby("f").h.mean()
print("Dec 10 retained tones", len(old), "RMS", rms(response(old.index.values, theta) - old.values))
print("Dec 11 retained tones", len(test))
summary = []
for a, b in ((151, 191), (192, 251), (252, 279), (280, 313), (151, 313)):
    j = (ft >= a) & (ft <= b)
    prev = old.loc[a:b]
    summary.append(
        dict(
            low_kHz=a,
            high_kHz=b,
            n_Dec11=j.sum(),
            rms_Dec11_MHz_V=rms(ht[j] - response(ft[j], theta)),
            rms_floor_MHz_V=rms((test - train).dropna().loc[a:b].values),
            n_Dec10=len(prev),
            rms_Dec10_MHz_V=(
                rms(prev.values - response(prev.index.values, theta)) if len(prev) > 0 else np.nan
            ),
        )
    )
pd.DataFrame(summary).to_csv(HERE / "joint_validation.csv", index=False, float_format="%.8g")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update(
    {"font.size": 10, "axes.spines.right": False, "axes.spines.top": False, "pdf.fonttype": 42}
)
fig, (ax, bx) = plt.subplots(2, 1, sharex=True, figsize=(8.2, 4.2), layout="constrained")
grid = np.arange(151, 313, 0.005)
model = response(grid, theta)
measured = ht
mphase = np.unwrap(np.angle(model))
# Display only. All error metrics and fits used complex values.
branch = np.interp(ft, grid, mphase)
phase = branch + np.angle(measured * np.exp(-1j * branch))
for a in [ax, bx]:
    a.grid(axis="y", alpha=0.18)
    a.set_xlim(151, 313)
    a.axvspan(192, 251, alpha=0.5, color="#e9f3f3", lw=0)
    a.set_xticks([155, 172, 185, 205, 220, 235, 250, 265, 280, 298, 310])
ax.scatter(ft, abs(measured), s=7, color="#536d80", alpha=0.58, linewidths=0, label="Repeat 4")
ax.plot(grid, abs(model), color="#ad4815", lw=1.5, label="Joint model")
ax.set_ylim(0, 6.8)
ax.set_ylabel("FM gain (MHz/V)")
ax.legend(frameon=False, loc="upper right", ncol=2)
bx.scatter(ft, np.rad2deg(phase), s=7, color="#536d80", alpha=0.58, linewidths=0)
bx.plot(grid, np.rad2deg(mphase), color="#ad4815", lw=1.5)
bx.set_ylabel("FM phase (deg)")
bx.set_xlabel("Drive frequency (kHz)")
bx.set_yticks([-450, -300, -150, 0, 150])
fig.savefig(HERE / "joint.pdf")
fig.savefig(HERE / "joint.png", dpi=170)
