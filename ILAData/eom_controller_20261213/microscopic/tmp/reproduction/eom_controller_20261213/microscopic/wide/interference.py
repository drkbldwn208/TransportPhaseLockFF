"""Find the optical contributions that cancel at each noncentral zero.

The positive-frequency fits use xi = -i*s/(2*pi) in kHz, real on the sweep.
Divide each term by the smooth complex background at the same complex
frequency. Terms should sum to -1. No phase unwrapping is involved.
"""
import numpy as np
import pandas as pd
from inventory import HERE, DATA, windows

sweep = pd.read_csv(next((DATA / 'raw').glob('optical*.csv')))
good = sweep.valid & sweep['flags'].fillna('').eq('') & (sweep['repeat'] < 4)
frequency_kHz = sweep.frequency_hz.round()/1000
response = (sweep.fm_real_hz_per_v + 1j*sweep.fm_imag_hz_per_v)/1e6
mean = response[good].groupby(frequency_kHz[good]).agg(lambda x: np.mean(x.to_numpy()))
roots = pd.read_csv(DATA / 'fit/resonance_roots.csv')
roots = roots[roots.variant == 'nominal']
inventory = pd.read_csv(HERE / 'root_inventory.csv')
rows = []
table = []
for key, (lo, hi) in windows.items():
    local = mean.loc[lo:hi]
    f = local.index.to_numpy()
    h = local.to_numpy()
    band = roots[roots.band == key]
    poles = band[band.kind == 'pole']
    poles = (poles.center_kHz + 0.5j*poles.signed_full_width_kHz).to_numpy()
    zeros = band[band.kind == 'zero']
    freq_step = np.median(np.diff(f))
    weights = np.sqrt(np.clip(np.gradient(f)/freq_step, .25, 4))
    basis = np.column_stack([np.ones(len(f)), f-f.mean(), 1/(f[:, None]-poles)])
    coeff = np.linalg.lstsq(weights[:, None]*basis, weights*h, rcond=None)[0]
    for _, z in zeros.iterrows():
        xi = z.center_kHz + 0.5j*z.signed_full_width_kHz
        background = coeff[0] + coeff[1]*(xi-f.mean())
        terms = coeff[2:]/(xi-poles)/background
        assert abs(1+sum(terms)) < 1e-6
        evidence = inventory.loc[(inventory.fit_band == key) & (inventory.kind == 'zero') &
                                 np.isclose(inventory.imag_s_over_2pi_kHz, xi.real), 'evidence'].item()
        for pole,value in zip(poles,terms):
            rows.append([key,-xi.imag,xi.real,pole.real,value.real,value.imag,evidence])
        if evidence == 'affine background only':
            continue
        # A value near -1 means one term cancels most of the background.
        j = abs(terms).argmax()
        value = terms[j]
        table.append(f'{xi.real:.2f} & $ {-xi.imag:+.2f}$ & {poles[j].real:.2f} & '
                     f'$ {value.real:+.2f}{value.imag:+.2f}\\ii$ & {evidence}'+r'\\')
pd.DataFrame(rows,columns=['band','zero_real_kHz','zero_imag_kHz','pole_imag_kHz',
                           'normalized_I','normalized_Q','evidence']).to_csv(
    HERE/'zero_contributions.csv',index=False,float_format='%.9g')
(HERE/'terms.tex').write_text('\n'.join(table)+'\n')
