"""Compare digital voltage transfer and screen against archived FLI 9 loop measurements.

The filter curve is determined by the committed integers. The stability
screen uses a MON proxy for the FALC and excludes frequencies below 30 kHz.
It cannot certify the real optical loop or predict a carrier fraction.
"""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parent
out = root / "commissioning"
sys.path.insert(0, str(root / "tests"))
from check_profiles import response, common_weights

sys.path.insert(0, str(root.parent / "ILAData/eom_controller_20261213/falc_trials"))
import trial_gain

sys.path.insert(0, str(root.parent / "red_pitaya_eom_iir"))
from design import response as old_rp

profiles = common_weights()
freq_khz = np.array(
    [
        0,
        1.04348,
        5,
        10,
        20,
        25,
        30,
        40,
        50,
        60,
        75,
        90,
        100,
        120,
        140,
        150,
        175,
        190,
        200,
        205,
        207.8,
        209.5,
        213,
        219,
        225,
        250,
        298,
        300,
        350,
        380,
        528,
        674,
        900,
        1000,
    ]
)
f = np.unique(np.r_[freq_khz, np.geomspace(0.5, 1000, 1800), np.arange(140, 400, 0.01)]) * 1e3
idx = np.searchsorted(f, freq_khz * 1e3)
colors = dict(legacy="#475978", restored="#007b72", damped="#9b5296", balanced="#cb6536")
H = {name: response(p, f) for name, p in profiles.items()}
H["balanced"] = trial_gain.rp("Balanced", f)
np.testing.assert_allclose(H["legacy"], old_rp(f), atol=1.0e-12, rtol=0)
stop = (f >= 205000) & (f <= 225000)
rows = []
for name, h in H.items():
    print(name, "peak gain from 205–225 kHz", abs(h[stop]).max())
    for k, v in zip(freq_khz, h[idx]):
        rows.append((name, k, abs(v), 20 * np.log10(abs(v)), np.angle(v, deg=True)))
    if name in ("restored", "damped"):
        assert abs(h[idx[1]] - 1) < 0.08 and max(abs(h[stop])) < 0.27
df = pd.DataFrame(rows, columns=["profile", "frequency_kHz", "gain_V_V", "gain_dB", "phase_deg"])
df.to_csv(out / "response.csv", index=False, float_format="%.8g")
print(df.pivot(index="frequency_kHz", columns="profile", values="gain_V_V").round(3))

# Robust distance from -1 with +2 dB, ±10 degrees and ±20 ns, from
# zero up to the trial gain. The notch has the additional |L| <= 0.25 test.
_, plants = trial_gain.m.plants_pair()
meas_f = np.concatenate([f0 for f0, h in plants.values()])
unit = np.concatenate([h for f0, h in plants.values()])
f_model, plant = plants["Dec 11 fitted grid"]
rows = []
for name, p in profiles.items():
    loop = response(p, meas_f) * unit
    cap, lim, peak, cos_error = trial_gain.gain_guard(meas_f, loop, 20e-9)
    print(name, "gain screen", cap, "limit kHz", lim)
    for g in [0.05, 0.08, 0.10, 0.15, 0.20, 0.25, 0.30]:
        d = trial_gain.min_return_distance(loop, cos_error, g)
        L = g * response(p, f_model) * plant
        rows.append(
            [
                name,
                g,
                cap,
                d.min(),
                meas_f[d.argmin()] / 1e3,
                g * peak,
                -20 * np.log10(min(abs(1 + L))),
                f_model[abs(1 + L).argmin()] / 1e3,
            ]
        )
pd.DataFrame(
    rows,
    columns=[
        "profile",
        "gain200_V_V",
        "gain_screen_V_V",
        "min_distance_with_errors",
        "worst_frequency_kHz",
        "peak_triplet_with_errors",
        "nominal_peak_dB",
        "nominal_worst_kHz",
    ],
).to_csv(out / "gain_screen.csv", index=False, float_format="%.7g")

# Check for gain peaks above the control band, where the voltage model has
# a correction averaged and held over four clocks. Compute a separate bound
# on absolute DAC excursion under any bounded input, including transients.
rows = []
for name, p in profiles.items():
    poles = 1 + (np.asarray(p["POLE_REAL"]) + 1j * np.asarray(p["POLE_IMAG"])) / 2.0 ** (
        17 + np.asarray(p["POLE_SHIFT"])
    )
    residue = (np.asarray(p["DRIVE_REAL"]) + 1j * np.asarray(p["DRIVE_IMAG"])) / 2.0 ** (
        17 + np.asarray(p["DRIVE_SHIFT"])
    )
    n = np.arange(100000)
    v = np.zeros(len(n))
    v[0] = p["DIRECT_GAIN"][0] / 2**17
    for a, b in zip(poles, residue):
        v += (b * a**n).real
    tail = sum(abs(residue) * abs(poles) ** len(n) / (1 - abs(poles)))
    peak = abs(1 + v[0] / 4) + 0.75 * abs(v[0]) + sum(abs(v[1:])) + tail
    # Q9 state roundoff and truncation error included here in ADC counts.
    err = (
        np.sum(
            (
                1
                + abs(poles - 1) / np.sqrt(2) / (1 - abs(poles))
                + 2 * np.sqrt(2) / 2**17 / (1 - abs(poles))
            )
        )
        / 512
        + 1 / 512
    )
    high = np.linspace(1e6, 62.49e6, 80000)
    top = max(abs(response(p, high)))
    rows.append([name, peak, err, int((8191 - err) / peak), top])
print("input limits", rows)
pd.DataFrame(
    rows,
    columns=[
        "profile",
        "worst_peak_ratio",
        "roundoff_bound_codes",
        "guaranteed_unclipped_input_codes_peak",
        "max_fundamental_gain_above_1MHz",
    ],
).to_csv(out / "headroom.csv", index=False, float_format="%.7g")

fig, axs = plt.subplots(2, 1, figsize=(11, 6.8))
fig.subplots_adjust(left=0.098, right=0.974, bottom=0.1, top=0.81, hspace=0.42)
fig.text(
    0.097,
    0.938,
    "RP feedback gain restored at the internal modulation frequency",
    size=16,
    weight="bold",
    color="#17334a",
)
fig.text(
    0.097,
    0.893,
    "Digital gain relative to the delayed bypass. The mixer slope, converter gains and FALC are separate.",
    size=10.2,
    color="#344e62",
)
for i, ax in enumerate(axs):
    ax.axhline(0, color="#b0bbc4", ls="--", lw=0.9)
    ax.axvspan(205, 225, color="#ffd784", alpha=0.27, lw=0)
    for name, label in [
        ("balanced", "Previous Balanced"),
        ("legacy", "Legacy · original three modes"),
        ("damped", "Damped"),
        ("restored", "Restored"),
    ]:
        sel = f > 0
        if i == 1 and name == "balanced":
            continue
        ax.plot(
            f[sel] / 1e3,
            20 * np.log10(abs(H[name][sel])),
            label=label,
            color=colors[name],
            lw=2.1 if name == "restored" else 1.4,
            ls="--" if name == "damped" else "-",
        )
    ax.spines[["right", "top"]].set_visible(False)
    ax.set(ylabel="Gain vs bypass (dB)", xlabel="Frequency (kHz)")
    ax.grid(alpha=0.16)
a, b = axs
a.set_xscale("log")
a.set(xlim=(0.85, 1000), ylim=(-45, 7))
a.legend(
    frameon=False, loc="lower left", ncol=4, bbox_to_anchor=(-0.01, 1.01), fontsize=9.5, borderaxespad=0
)
ticks = [1, 2, 5, 10, 20, 30, 50, 75, 100, 150, 213, 300, 400, 528, 674, 1000]
a.set_xticks(ticks, labels=ticks)
a.axvline(1.04348, color="#758993", lw=0.8)
line = f"1.043 kHz\n{abs(H['balanced'][idx[1]]):.3f} → {abs(H['restored'][idx[1]]):.3f} V/V"
a.text(1.16, -16, line, fontsize=10, color="#24465e")
b.set(xlim=(150, 392), ylim=(-19, 6))
b.text(212, -17.7, "205–225 kHz", ha="center", fontsize=9.5, color="#69542c")
b.set_xticks([150, 175, 200, 213, 225, 250, 275, 298, 325, 350, 375])
fig.savefig(out / "gain.png", dpi=155)
