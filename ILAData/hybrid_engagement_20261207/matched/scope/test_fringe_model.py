"""Test a fixed MON-to-frequency coefficient in time windows withheld from the offset fit.

Model f_signed = offset + sign * 930 kHz/V * mean_MON. Each pair of
like-going mixer crossings is treated as one rotation, which can fail when
phase reverses. All training periods are assigned positive sense. The sign
is relative to that orientation. No hardware or intensity model is fitted.
"""
from pathlib import Path
import csv
import sys

import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.ndimage import median_filter

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1]/"fringes"))
from analyze_fringes import read_channel, rising_crossings

rows = []
for run in range(19, 25):
    t_us, x_v = read_channel(run, 3)
    tu_us, u_v = read_channel(run, 4)
    np.testing.assert_allclose(t_us, tu_us)
    u_integral = cumulative_trapezoid(u_v, t_us, initial=0)
    start, end = t_us[[0, -1]]
    windows = {
        "common_EXT": (-200, -120, -75, 20),
        "common_EXT_short": (-155, -85, -45, 20),
        "first_last_75us": (start, start+75, end-75, end),
        "first_last_40pct": (start, start+0.40*(end-start), end-0.40*(end-start), end),
    }
    # Rising and falling are reported separately because they overlap. The
    # raw 40 mV threshold is primary. Filtering can miss narrow excursions.
    for method, h_v, width in [("raw40", .04, 1), ("raw25", .025, 1),
                               ("raw55", .055, 1), ("median3_40", .04, 3)]:
        trace = median_filter(x_v, size=width)
        for direction, sense in (("rising", 1), ("falling", -1)):
            crossings = rising_crossings(t_us, trace*sense, h_v)
            a, b = crossings[:-1], crossings[1:]
            f_khz = 1000/(b-a)
            mean_u = (np.interp(b, t_us, u_integral)-np.interp(a, t_us, u_integral))/(b-a)
            for window, (t0, t1, t2, t3) in windows.items():
                train = (a >= t0) & (b <= t1)
                test = (a >= t2) & (b <= t3)
                row = dict(record=f"ALL{run:04d}", window=window, edge=direction, method=method,
                           training_start_us=t0, training_end_us=t1, test_start_us=t2,
                           test_end_us=t3, training_cycles=sum(train), test_cycles=sum(test))
                for name, slope in (("constant", 0), ("minus", -930), ("plus", 930)):
                    offset_khz = np.median(f_khz[train]-slope*mean_u[train]) if train.any() else np.nan
                    pred_abs_khz = abs(offset_khz+slope*mean_u[test])
                    row[f"{name}_training_intercept_kHz"] = offset_khz
                    row[f"{name}_test_median_abs_error_kHz"] = (np.median(abs(f_khz[test]-pred_abs_khz))
                                                               if test.any() else np.nan)
                rows.append(row)
with (here/"held_out_fringe_model.csv").open("w", newline="") as out:
    writer = csv.DictWriter(out, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
