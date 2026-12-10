"""Compare the two optical FM measurements and estimate local phase-loop return phase."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


out = Path(__file__).resolve().parent
scope = pd.read_csv(out / "tekscope_per_frequency.csv").set_index("drive_hz")
iq = pd.read_csv(out / "iq_drive_per_frequency.csv").set_index("nominal_hz")
assert np.array_equal(scope.index, iq.index)

# Estimate the electrical FLI 9 phase from the preceding closed-loop records
# with the compensation filter inserted. CH3 is mixer IF and CH4 is FALC MON.
root = Path("/media/levlabcukomen/0123-4567")
cross_power = 0j
mixer_power = 0.0
for index in range(18, 22):
    folder = root / f"ALL{index:04d}"
    t_s, mixer_v = np.loadtxt(folder / f"F{index:04d}CH3.CSV", delimiter=",", usecols=(3, 4)).T
    t_mon_s, mon_v = np.loadtxt(folder / f"F{index:04d}CH4.CSV", delimiter=",", usecols=(3, 4)).T
    np.testing.assert_array_equal(t_s, t_mon_s)
    f_hz = np.fft.rfftfreq(len(t_s), np.mean(np.diff(t_s)))
    band = (f_hz > 203e3) & (f_hz < 213e3)
    taper = np.hanning(len(t_s))
    x = np.fft.rfft((mixer_v - mixer_v.mean()) * taper)[band]
    y = np.fft.rfft((mon_v - mon_v.mean()) * taper)[band]
    cross_power += np.vdot(x, y)
    mixer_power += np.vdot(x, x).real

electrical = cross_power / mixer_power
# Remove the static FALC inversion for the L convention in S=1/(1+L).
electrical_phase_deg = np.angle(-electrical, deg=True)
response = pd.DataFrame(index=scope.index)
response["drive_mvpp"] = scope.drive_mvpp
response["iq_fm_peak_khz"] = iq.mean_fm_peak_hz / 1e3
response["iq_gain_mhz_per_v"] = iq.mean_fm_peak_hz / (scope.drive_mvpp * 500)
response["scope_gain_mhz_per_v"] = scope.gain_mhz_per_v
response["fm_phase_deg"] = scope.phase_deg
response["fm_phase_sem_deg"] = scope.phase_sem_deg
response["estimated_return_phase_deg"] = scope.phase_deg - 90 + electrical_phase_deg
# This is the MAIN-output/input gain for local unity return assuming that the
# closed-loop fringe slope is 0.18 V/rad. The actuator includes the 2x preamp.
response["unity_controller_v_per_v_at_0p18_v_per_rad"] = (
    scope.index / (0.18 * response.iq_gain_mhz_per_v * 1e6)
)
response.to_csv(out / "combined_transfer.csv")
print(f"Prior MON/mixer {abs(electrical):.3f} V/V, sign-adjusted phase {electrical_phase_deg:.1f} deg")
print(response.round(3))

f_khz = scope.index / 1e3
fig, (ax, ap) = plt.subplots(2, 1, figsize=(8.2, 6.5), sharex=True, layout="constrained")
ax.errorbar(f_khz, scope.gain_mhz_per_v, yerr=scope.gain_sem_mhz_per_v, fmt="o",
            color="#256188", capsize=3, ms=7, label="Scope, mean ± repeat SEM")
ax.plot(f_khz, response.iq_gain_mhz_per_v, marker="D", ms=5.8, lw=1.2, color="#bd562b",
        label="Long I/Q, scaled by measured CH1 voltage")
ax.set(ylabel="FM tuning (MHz/V at CH1)", title="Custom intermediate EOM drive, fast feedback open")
ax.legend(frameon=False, loc="best")
ap.errorbar(f_khz, scope.phase_deg, yerr=scope.phase_sem_deg, fmt="o-", ms=5.8,
            color="#256188", lw=1.2, capsize=3, label="Measured drive → beat frequency")
ap.plot(f_khz, response.estimated_return_phase_deg, "s--", color="#833a59", ms=5.5,
        label="Estimated fast-loop return")
ap.axhline(-180, color="0.35", lw=1, ls=":")
ap.set(ylabel="Phase (degrees)", xlabel="Drive frequency (kHz)",
       yticks=[-240, -210, -180, -150, -120, -90, -60, -30], xticks=[205, 207.9, 209, 209.7, 213])
ap.legend(frameon=False, loc="lower left", fontsize=9)
for axis in (ax, ap):
    axis.spines[["right", "top"]].set_visible(False)
    axis.grid(alpha=.22)
fig.savefig(out / "drive_response.png", dpi=175)
