"""Test prompt Pockels tuning plus signed displacement of damped modes against optical FM/V.
Fit physical poles and real couplings. The numerator zeros are outputs of the model.
Frequency and modal FWHM are in kHz, gain is in preamp-referred MHz/V.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.linalg import block_diag
from scipy.optimize import least_squares, lsq_linear

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'fit'))
from fit_modes import read_records, averages, fit, rms

SEEDS = np.array([207.92, 209.75, 213.05, 219.42, 225.60, 238.60])
# Local loaded amplifier lag inferred from approx -14 degrees at 210 kHz.
# Optical sweep compares two ADCs, and excludes RP IN1 -> OUT1 bypass delay.
ELECTRICAL_DELAY_S = 185e-9


def mechanical_fit(f_khz, h_mhz_v, seeds, delay_s, coupling_sign=0):
    weights = np.sqrt(np.clip(np.gradient(f_khz) / np.median(np.diff(f_khz)), .25, 4))

    def basis(f, parameters):
        centers, widths = parameters.reshape(-1, 2).T
        columns = [np.ones_like(f)]
        for center, width in zip(centers, widths):
            columns.append(center * width / (center**2 - f**2 + 1j*width*f))
        return np.column_stack(columns) * np.exp(-2j*np.pi*f*1e3*delay_s)[:, None]

    def solve(par):
        m = basis(f_khz, par) * weights[:, None]
        rhs = h_mhz_v * weights
        a, y = np.vstack([m.real, m.imag]), np.r_[rhs.real, rhs.imag]
        if coupling_sign:
            # Prompt tuning is free signed. Restrict only the modal products b_j*c_j.
            lo = np.r_[-np.inf, np.zeros(len(seeds))]
            return coupling_sign * lsq_linear(a, coupling_sign*y, bounds=(lo, np.inf),
                                               method='bvls').x
        return np.linalg.lstsq(a, y, rcond=None)[0]

    def residual(par):
        e = (basis(f_khz, par) @ solve(par) - h_mhz_v) * weights
        return np.r_[e.real, e.imag]

    f_tol = np.full(len(seeds), 2.)
    f_tol[seeds > 230] = 4.
    bound_lo = np.column_stack([seeds - f_tol, np.full(len(seeds), .15)])
    bound_hi = np.column_stack([seeds + f_tol, np.full(len(seeds), 15.)])
    par0 = np.column_stack([seeds, np.full(len(seeds), 2.)])
    par = least_squares(residual, par0.ravel(), bounds=(bound_lo.ravel(), bound_hi.ravel())).x
    coef = solve(par)
    return lambda f: basis(np.asarray(f), par) @ coef, par.reshape(-1, 2), coef


def numerator_zeros(par, coef):
    # H = D+C(sI-A)^(-1)B. Rescale s by 2*pi*220 kHz for conditioning.
    centers, widths = par.T / 220.
    A = block_diag(*[np.array([[0., 1.], [-v*v, -w]]) for v, w in zip(centers, widths)])
    B = np.tile([0., 1.], len(par))
    C = np.column_stack([coef[1:]*centers*widths, np.zeros(len(par))]).ravel()
    z = np.linalg.eigvals(A - np.outer(B, C)/coef[0]) * 220.
    return sorted((val for val in z if val.imag > 0), key=lambda x: x.imag)


def main():
    d = read_records()
    d = d[d.f.between(192, 251)]
    train = averages(d[d['repeat'] <= 3])
    fourth = averages(d[d['repeat'] == 4])
    old_path = next((HERE.parents[1] / 'eom_sweep_20261210').glob('optical_bypass_*.csv'))
    old_df = pd.read_csv(old_path)
    old_df = old_df[old_df.valid.astype(str).str.lower().eq('true') & old_df['flags'].fillna('').eq('')].copy()
    old_df['f'] = old_df.frequency_hz.round()/1000
    old_df['h'] = (old_df.fm_real_hz_per_v+1j*old_df.fm_imag_hz_per_v)/1e6
    old = averages(old_df[old_df.f.between(192,251)])
    f, h = train.index.to_numpy(), train.to_numpy()
    held_f = fourth.index.to_numpy()
    trend = np.polyfit(f - 220, h, 1)
    curves = {'Smooth background': lambda x: np.polyval(trend, x-220)}
    for n_modes in [3, 4, 6]:
        pred, parameters, coef = mechanical_fit(f, h, SEEDS[:n_modes], ELECTRICAL_DELAY_S)
        curves[f'{n_modes} strain modes'] = pred
    empirical_poles, empirical_zeros, curves['Empirical complex fit'], _ = fit(f, h, SEEDS)
    # Refit with altered assumed electrical lag to reveal model dependence.
    rows = []
    for name, pred in curves.items():
        rows.append([name, rms(pred(f)-h), rms(pred(held_f)-fourth.values), rms(pred(old.index.to_numpy())-old.values)])
    for sign in [1, -1]:
        pred = mechanical_fit(f, h, SEEDS, ELECTRICAL_DELAY_S, coupling_sign=sign)[0]
        rows.append([f'6 strain modes, all couplings sign {sign:+d}', rms(pred(f)-h),
                     rms(pred(held_f)-fourth.values), rms(pred(old.index.to_numpy())-old.values)])
    for delay_s in (145e-9, 225e-9):
        pred = mechanical_fit(f, h, SEEDS, delay_s)[0]
        rows.append([f'6 strain modes, {delay_s*1e9:.0f} ns', rms(pred(f)-h), rms(pred(held_f)-fourth.values), rms(pred(old.index.to_numpy())-old.values)])
    # Remove every fourth frequency as well as the fourth repeat. The physics
    # model must then interpolate the unseen frequencies in both quadratures.
    withheld = f[2::4]
    learn = ~np.isin(f, withheld)
    test = fourth[fourth.index.isin(withheld)]
    pred = mechanical_fit(f[learn], h[learn], SEEDS, ELECTRICAL_DELAY_S)[0]
    rows.append(['6 strain modes, frequency holdout', rms(pred(f[learn])-h[learn]),
                 rms(pred(test.index.to_numpy())-test.values), rms(pred(old.index.to_numpy())-old.values)])
    tab = pd.DataFrame(rows, columns=['model','train_rms_MHz_V','heldout_repeat4_rms_MHz_V','dec10_other_run_rms_MHz_V'])
    tab.to_csv(HERE/'mechanical_fit_checks.csv',index=False)
    print(tab.to_string(index=False), 'repeat scatter', rms((fourth-train).dropna()), flush=True)
    zeros = numerator_zeros(parameters, coef)
    pd.DataFrame({'real_s_over_2pi_kHz': [z.real for z in zeros],
                  'imag_s_over_2pi_kHz': [z.imag for z in zeros]}).to_csv(HERE/'mechanical_zeros.csv',index=False)
    # The independently evaluated numerator roots must cancel H(s)/G_e(s).
    for root in zeros:
        v, w = parameters.T
        value = coef[0] + np.sum(coef[1:]*v*w/(root**2+w*root+v**2))
        assert abs(value)<1e-8
    print('six-mode zeros (Re s, Im s)/2pi kHz:', zeros, 'centers/FWHM',parameters,'coef',coef)
    pd.DataFrame({'center_kHz':parameters[:,0], 'width_kHz':parameters[:,1], 'signed_weight_MHz_per_V':coef[1:],
                  'ringdown_amplitude_us': 1000/(np.pi*parameters[:,1])}).to_csv(HERE/'mechanical_modes.csv',index=False)
    fig, axes = plt.subplots(3,1,figsize=(9.1,8.1),sharex=True,layout='constrained',
                             gridspec_kw={'height_ratios':[1,1,.85]})
    fq = np.linspace(192,251,1901)
    for ax,component,label in zip(axes,[np.real,np.imag],['In-phase FM (MHz/V)','Quadrature FM (MHz/V)']):
        ax.plot(held_f, component(fourth.values), '.',color='#577b96',ms=2.6,alpha=.56,label='Dec 11 repeat 4 (held out)')
        ax.plot(old.index, component(old.values), '.',color='#c4851b',ms=2.1,alpha=.52,label='Dec 10 independent scan')
        ax.plot(fq,component(curves['6 strain modes'](fq)),color='#26775e',lw=2,label='Prompt + 6 damped strain modes')
        ax.plot(fq,component(curves['Empirical complex fit'](fq)),'--',color='#762760',lw=1.6,label='Empirical 6-pole fit')
        ax.axhline(0,color='.72',lw=.65)
        ax.set_ylabel(label)
        ax.grid(alpha=.18)
    axes[0].set_title('Can direct electro-optic tuning and damped mechanical modes explain the data?')
    axes[0].legend(ncol=2,fontsize=8.5,frameon=False)
    v, w = parameters.T
    poles = 1j*np.sqrt(v*v-(w/2)**2) - w/2
    # Bottom plot uses Laplace s, so positive vertical displacement denotes RHP.
    ax = axes[-1]
    ax.axhspan(0,7,alpha=.07,color='#c07b36')
    for values,color,marker,label in [(poles,'#26775e','x','Physical poles'),
                                      (np.array(zeros),'#26775e','o','Physical-model zeros'),
                                      (1j*empirical_zeros,'#762760','d','Empirical zeros')]:
        use = (values.imag > 195) & (values.imag < 243)
        ax.scatter(values.imag[use],values.real[use],s=46,marker=marker,
                   **({'color':color} if marker=='x' else {'edgecolors':color,'facecolors':'none'}),
                   linewidths=1.5,label=label)
    ax.axhline(0,lw=.8,color='.45')
    ax.text(196,4.3,'Right-half-plane',fontsize=8,color='#805a31')
    ax.grid(alpha=.18)
    ax.legend(ncol=3,loc='lower right',fontsize=8,frameon=False)
    ax.set(xlabel='Frequency (kHz)',ylabel='Re(s) / 2π (kHz)',xlim=(195,243),ylim=(-9.2,6.1))
    fig.savefig(HERE/'mechanical_model.png',dpi=165)

if __name__ == '__main__':
    main()
