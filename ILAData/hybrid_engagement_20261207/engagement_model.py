"""Compare observed mixer fringe rates with the frequency pull implied by FALC MON.

Use the scope trigger as the time origin. Each period spans two consecutive
like-going crossings. If it contains one net turn of phase, its unsigned mean
detuning is exactly the reciprocal period. Choose the early beat sense positive.
"""
from pathlib import Path
import csv

import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.ndimage import median_filter

from fringes.analyze_fringes import rising_crossings, read_channel

out_dir = Path(__file__).resolve().parent
gain_khz_per_v = 930.0  # 50 kHz actuator measurement; assume MON equals actuator input


def cycle_measurements(run, threshold_v=0.040):
    t_us, mixer_v = read_channel(run, 3)
    t_mon_us, mon_v = read_channel(run, 4)
    np.testing.assert_allclose(t_mon_us, t_us, atol=1e-6)
    smoothed_v = median_filter(mixer_v, size=3)
    # The two crossing directions give overlapping estimates, not independent trials.
    crossings = [rising_crossings(t_us, p * smoothed_v, threshold_v) for p in (1, -1)]
    start_us = np.concatenate([x[:-1] for x in crossings])
    stop_us = np.concatenate([x[1:] for x in crossings])
    period_us = stop_us - start_us
    integrated_v_us = cumulative_trapezoid(mon_v, t_us, initial=0)
    mean_v = (np.interp(stop_us, t_us, integrated_v_us)
              - np.interp(start_us, t_us, integrated_v_us)) / period_us
    return start_us, stop_us, 1000.0 / period_us, mean_v


def predict(start_us, stop_us, fringe_khz, mon_v, slope_khz_per_v):
    # Fit only the operating detuning in the early interval. Keep it fixed later.
    early = (start_us >= -49) & (stop_us <= -9)
    late = (start_us >= 15) & (stop_us <= 40)
    intercept_khz = np.median((fringe_khz - slope_khz_per_v * mon_v)[early])
    predicted_khz = np.abs(intercept_khz + slope_khz_per_v * mon_v)
    return predicted_khz, late


def main():
    rows = []
    for run in range(12):
        a, b, f_khz, u_v = cycle_measurements(run)
        m, late = predict(a, b, f_khz, u_v, -gain_khz_per_v)
        baseline, _ = predict(a, b, f_khz, u_v, 0.0)
        opposite, _ = predict(a, b, f_khz, u_v, gain_khz_per_v)
        rows.append([f'ALL{run:04d}', int(late.sum()), np.median(f_khz[late]),
                     np.median(m[late]), np.median(baseline[late]),
                     *[np.median(abs(f_khz[late] - p[late])) for p in (m, baseline, opposite)]])
    with (out_dir / 'model_check.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['record', 'overlapping_late_periods', 'measured_late_kHz',
                    'model_late_kHz', 'constant_prediction_kHz', 'model_median_abs_error_kHz',
                    'constant_median_abs_error_kHz', 'opposite_sign_median_abs_error_kHz'])
        w.writerows(rows)
    results = np.asarray([r[2:] for r in rows])
    print('Across-record medians, columns from measured_late_kHz', np.median(results, axis=0))
    print('Improved over constant forecast', sum(results[:, 3] < results[:, 4]), 'of 12')

    fig, axes = plt.subplots(2, 2, figsize=(12, 7.1), layout='constrained')
    colors = ['#18698a', '#b65325']
    for ax, run in zip(axes[0], [3, 11]):
        t_us, mon_v = read_channel(run, 4)
        _, mixer_v = read_channel(run, 3)
        ax.plot(t_us, mon_v, color=colors[0], lw=1.15, label='CH4  FALC MON')
        ax.plot(t_us, mixer_v, color=colors[1], lw=1.1, label='CH3  Mixer')
        ax.axvline(0, lw=1, ls=':', color='#555555')
        ax.set(xlabel='Time from MON trigger (µs)', ylabel='Voltage (V)', xlim=(-43, 46),
               title=f'ALL{run:04d}   ·   ' + ('Intermediate gain' if run == 3 else 'Highest gain'))
        ax.legend(loc='lower left', ncol=2, fontsize=8, framealpha=.9)
    with (out_dir / 'fringes/fringe_rates_by_record.csv').open() as f:
        fr = list(csv.DictReader(f))
    rates = np.asarray([[float(row[name]) for name in ('early_kHz', 'trigger_kHz', 'late_kHz')] for row in fr])
    ax = axes[1, 0]
    ax.plot(range(3), rates.T, '-', lw=1, alpha=.35, color='#427a94')
    ax.plot(range(3), np.median(rates, axis=0), 'o-', color='#823e19', lw=2.25, label='Across-record median')
    ax.set_xticks(range(3), ['−30 to −15', '−5 to +5', '+15 to +40'])
    ax.set(xlabel='Period midpoint relative to MON trigger (µs)', ylabel='Unsigned fringe rate (kHz)',
           title='Mixer fringes through engagement', ylim=(0, 520))
    ax.legend(loc='upper left', fontsize=8)
    ax = axes[1, 1]
    for n, (marker, color, label) in enumerate([('o', colors[0], 'Measured late'), ('x', colors[1], 'MON model'),
                                               ('_', '#777777', 'Early constant')]):
        ax.plot(np.arange(12), results[:, n], marker, color=color, label=label, markersize=7)
    ax.set(xlabel='Capture number', ylabel='Median fringe rate (kHz)', xticks=range(12), ylim=(0, 520),
           title='Late periods predicted from their mean MON voltage')
    ax.legend(loc='lower right', fontsize=8, ncol=3)
    for ax in axes.flat:
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=.18)
    fig.savefig(out_dir / 'engagement_model.png', dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    main()
