"""Test whether three optical paths excite the same resonant shapes.

The mode centers and widths come from the independent Dec 11 optical sweep.
A smooth complex background accounts for unknown gain, polarity and slope of
each input connection. Only signed weights relative to the prompt response
can be compared this way. Frequencies are in kHz and H is in MHz/V.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2]
SWEEPS = DATA / 'eom_electrodes_20261213'
modes = pd.read_csv(DATA / 'eom_inverse_20261211/noise_optimized/mechanical_modes.csv')
center = modes.center_kHz.to_numpy()
width = modes.width_kHz.to_numpy()
initial_ratio = modes.signed_weight_MHz_per_V.to_numpy() / 1.079
patterns = {'Custom': 'raw/custom_150V*.csv',
            'Direct': 'raw/custom_15V*204314*.csv',
            'Sirah': 'sirah/*213656*.csv'}


def read(pattern):
    d = pd.read_csv(next(SWEEPS.glob(pattern)))
    d = d[d.valid & d['flags'].fillna('').eq('')].copy()
    d['f'] = d.frequency_hz.round()/1000.
    index = ['direction', 'repeat']
    real = d.pivot(index='f', columns=index, values='fm_real_hz_per_v').sort_index(axis=1)
    imag = d.pivot(index='f', columns=index, values='fm_imag_hz_per_v').sort_index(axis=1)
    assert list(real.columns) == [('down', 1), ('down', 2), ('up', 1), ('up', 2)]
    H = (real.to_numpy() + 1j*imag.to_numpy())/1e6
    assert H.shape == (87, 4) and np.isfinite(H).all()
    return real.index.to_numpy(), H


def rms(x):
    return np.sqrt(np.mean(abs(x)**2))


def fit(f, H, omit=None, per_kHz=False, template=None):
    """Fit either real signed mode weights or a smooth multiple of a template."""
    active = np.arange(len(center)) != omit
    c, b = center[active], width[active]
    shape = c*b / (c**2 - f[:, None]**2 + 1j*b*f[:, None])
    t = (f - 215)/20
    # No frequency weighting by default. A spacing-weighted refit gives
    # less influence to densely sampled peaks relative to the shoulders.
    w = np.sqrt(np.gradient(f)) if per_kHz else 1.

    def predict(x):
        gain = np.exp(x[0] + 1j*x[1] + (x[2] + 1j*x[3])*t)
        return gain * (1 + shape @ x[4:] if template is None else template)

    def residual(x):
        z = w * (predict(x) - H)
        return np.r_[z.real, z.imag]

    ratio = initial_ratio[active] if template is None else np.array([])
    ref = 1 + shape @ ratio if template is None else template
    a = np.vdot(ref, H) / np.vdot(ref, ref)
    x0 = np.r_[np.log(abs(a)), np.angle(a), 0, 0, ratio]
    opt = least_squares(residual, x0)
    assert opt.success
    return opt.x, predict(opt.x)


def main():
    f, custom = read(patterns['Custom'])
    weights, tests, ratios = [], [], []
    for name, pattern in patterns.items():
        grid, H = read(pattern)
        np.testing.assert_array_equal(grid, f)
        up = H[:, 2:].mean(axis=1)
        down = H[:, :2].mean(axis=1)
        mean = H.mean(axis=1)
        if name != 'Custom':
            x, prediction = fit(f, mean, template=custom.mean(axis=1))
            gain = np.exp(x[0] + 1j*x[1] + (x[2] + 1j*x[3])*(f-215)/20)
            # Estimated rms error of a difference of two four-repeat means.
            # Does not account for correlations, systematic drift or parameters fitted.
            sem_sq = (H.var(axis=1, ddof=1) + abs(gain)**2 * custom.var(axis=1, ddof=1))/4
            ratios.append([name, np.exp(x[0]), np.rad2deg(x[1]), x[2], np.rad2deg(x[3]),
                           rms(prediction-mean)/rms(mean), np.sqrt(sem_sq.mean())/rms(mean)])

        # Ranges below test sensitivity to choice of direction and point density.
        estimates = np.array([fit(f, signal, per_kHz=use_spacing)[0][4:]
                              for use_spacing in [False, True]
                              for signal in [mean, up, down]])
        for c, values in zip(center, estimates.T):
            weights.append([name, c, values[0], values.min(), values.max()])
        for omit in [None, *range(len(center))]:
            _, p_up = fit(f, up, omit=omit)
            _, p_down = fit(f, down, omit=omit)
            error = rms(np.r_[p_up-down, p_down-up])/rms(np.r_[down, up])
            tests.append([name, center[omit] if omit is not None else 0., error])

    w = pd.DataFrame(weights, columns=['path', 'center_kHz', 'G_j_over_G0', 'min_ratio', 'max_ratio'])
    t = pd.DataFrame(tests, columns=['path', 'omitted_center_kHz', 'held_direction_rel_rms'])
    r = pd.DataFrame(ratios, columns=['path', 'gain_vs_custom_at_215', 'angle_deg_at_215',
                                     'log_mag_per_20kHz', 'phase_deg_per_20kHz',
                                     'relative_rms', 'estimated_repeat_rms'])
    for name, table in [('overlaps', w), ('ablation', t), ('direct_comparison', r)]:
        table.to_csv(HERE / (name + '.csv'), index=False, float_format='%.7g')
        print(table.round(4).to_string(index=False))
    plot(w, t)


def plot(w, t):
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(7.3, 4.75), layout='constrained')
    for i, (name, color) in enumerate(zip(patterns, ['#1C3649', '#B74B14', '#006F71'])):
        delta = (i-1)*.23
        data = w[w.path == name]
        y = data.G_j_over_G0
        ax.errorbar(np.arange(1, 7)+delta, y, yerr=[y-data.min_ratio, data.max_ratio-y],
                    capsize=3, fmt='o', ms=4, color=color, label=name)
        bx.bar(np.arange(7)+delta, 100*t[t.path == name].held_direction_rel_rms,
               width=.215, color=color)
    ticks = [f'{c:.2f}' for c in center]
    for a in (ax, bx):
        a.spines[['right', 'top']].set_visible(False)
        a.set_axisbelow(True)
        a.grid(axis='y', alpha=.18)
        a.tick_params(labelsize=8.5)
        a.axvspan(5.55, 6.45, color='#EFEBDF', lw=0, zorder=0)
        a.set_xlim(-.48, 6.48)
    ax.set_xticks(np.arange(1, 7), ticks)
    ax.set_ylabel(r'Signed weight $G_j/G_0$')
    ax.set_title('Fixed frequencies and widths from the Dec 11 sweep', loc='left', fontsize=10.5)
    ax.axhline(0, color='.4', lw=.75)
    ax.legend(frameon=False, loc='lower left', fontsize=8.5)
    bx.set_xticks(np.arange(7), ['Full fit'] + ticks)
    bx.set_ylabel('Relative RMS error (%)')
    bx.set_xlabel('Omitted mode (kHz)')
    bx.set_title('Predict one sweep direction from the other after removing a mode', loc='left', fontsize=10.5)
    fig.savefig(HERE/'overlaps.png', dpi=170)
    fig.savefig(HERE/'overlaps.pdf')


if __name__ == '__main__':
    main()
