"""Separate the measured intermediate EOM response, RP filter, and predicted beat rejection."""
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from trial_gain import m, rp, profiles


here = Path(__file__).resolve().parent
f_hz, forward = m.stage('0D', *m.plants_pair())['Dec 11 fitted grid']
gain_falc = 2.6  # Loaded MAIN / INV magnitude, shaping switches flat
delay_s = (219.65 + 77.5) * 1e-9  # RP bypass plus assumed FALC delay


def detector_and_electronics(freq_hz):
    # Convert optical Hz/V to radians/V, then apply mixer slope, RP bypass gain and delay.
    return 0.18 * 1.036 * np.exp(-2j*np.pi*freq_hz*delay_s) / (1j*freq_hz)


def db(response):
    return 20*np.log10(abs(response))


# Compare to optical repeats without fitting or smoothing their amplitude or phase.
raw = pd.read_csv(next((m.validate.FIT / 'raw').glob('optical*.csv')))
raw = raw[raw.valid & raw['flags'].fillna('').eq('') & raw.frequency_hz.between(39999, 580001)]
freq = raw.frequency_hz.to_numpy()
meas = (raw.fm_real_hz_per_v + 1j*raw.fm_imag_hz_per_v).to_numpy()
raw_loop = gain_falc * detector_and_electronics(freq) * rp('Balanced', freq) * meas
fm_model = forward / detector_and_electronics(f_hz)
digital = rp('Balanced', f_hz)
loop = gain_falc * digital * forward
rejection = db(1 + loop)

results = pd.DataFrame(dict(frequency_hz=f_hz, fm_MHz_per_V=abs(fm_model)*1e-6,
                            fm_phase_deg=np.angle(fm_model, deg=True), rp_vs_bypass_dB=db(digital),
                            rp_phase_deg=np.angle(digital, deg=True), loop_gain=abs(loop),
                            loop_phase_deg=np.angle(loop, deg=True)))
# Keep the same loop magnitude at 90 kHz and replace the RP shape by a scalar.
# Compare only open-loop magnitudes. This counterfactual loop may be unstable.
scalar = abs(rp('Balanced', np.array([90e3]))[0])
results['scalar_loop_gain_matched_at_90kHz'] = abs(gain_falc * scalar * forward)
region = (f_hz >= 205e3) & (f_hz <= 225e3)
print('Maximum loop magnitude in 205–225 kHz at matched 90 kHz gain')
print(results.loc[region, ['loop_gain', 'scalar_loop_gain_matched_at_90kHz']].max())
for name in profiles:
    results[name+'_rejection_dB'] = db(1 + gain_falc * forward * rp(name, f_hz))
results.to_csv(here/'rejection_breakdown.csv', index=False, float_format='%.8g')

# Replay each measured slow-lock spectrum through the predicted linear sensitivity.
# Keep these separate from medians in dB, which give every frequency equal weight.
rows = []
for name in profiles:
    L = gain_falc * forward * rp(name, f_hz)
    power_ratio = abs(1 + np.interp(m.noise_f, f_hz, L))**-2
    for record in ['slow_train', 'slow_holdout']:
        variance = m.psd[record].to_numpy() * m.df
        for a, b in [(30, 50), (50, 100), (100, 205), (205, 225), (225, 300),
                     (300, 380), (380, 580), (30, 580)]:
            keep = (m.noise_f >= a*1e3) & (m.noise_f < b*1e3)
            before = np.sqrt(variance[keep].sum())
            after = np.sqrt(variance[keep] @ power_ratio[keep])
            rows.append([name, record, a, b, before, after, db(before/after)])
pd.DataFrame(rows, columns=['profile', 'record', 'low_kHz', 'high_kHz', 'measured_slow_rad_rms',
                             'predicted_rad_rms', 'weighted_rejection_dB']).to_csv(
    here/'rejection_bands.csv', index=False, float_format='%.6g')

# Check the transfer calculated from deployed coefficients against the saved RTL simulation.
rtl = pd.read_csv(here.parents[2] / 'red_pitaya_eom_profiles/validation/rtl_bode.csv')
rtl = rtl[rtl.profile == 'balanced']
assert abs(db(rp('Balanced', rtl.frequency_hz.to_numpy())) - db(rtl.rtl_gain.to_numpy())).max() < .05
for fk in [90, 100, 175, 207.9, 209.7, 213.1, 219, 300, 359, 528]:
    samples = db(1 + raw_loop[np.abs(freq - fk*1000) < 1])
    if samples.size:
        print(f'{fk:6.1f} kHz    predicted rejection using individual repeats {samples.round(2)} dB')

fig, axes = plt.subplots(3, 2, figsize=(13.6, 8.6), sharex='col',
                         gridspec_kw={'width_ratios': [1.9, 1]})
fig.subplots_adjust(left=.088, right=.976, bottom=.10, top=.835, wspace=.14, hspace=.23)
navy, teal, orange = '#143350', '#007d74', '#c55212'
fig.text(.088, .947, 'Where the 90 kHz rejection peak comes from', fontsize=19,
         weight='bold', color=navy)
fig.text(.088, .905, 'Balanced profile    /    flat FALC at 2.6 V/V    /    0.18 V/rad mixer    /    custom intermediate amplifier and electrode',
         color='#3f5367', fontsize=11.5)
axes[0,0].set_title('Full band', loc='left', weight='bold', color=navy)
axes[0,1].set_title('Detail near 100 kHz', loc='left', weight='bold', color=navy)
for col, (left, right) in enumerate([(30, 580), (78, 106)]):
    top, mid, bottom = axes[:, col]
    x = f_hz / 1e3
    dots = dict(s=6 if col == 0 else 10, alpha=.38, color='#73879a', edgecolors='none')
    top.scatter(freq/1e3, abs(meas)/1e6, label='Dec 11 optical repeats', **dots)
    top.plot(x, abs(fm_model)/1e6, color=navy, lw=1.7, label='Model used for tuning')
    mid.plot(x, db(digital), color=teal, lw=2, label='Filter coefficients')
    mid.scatter(rtl.frequency_hz/1e3, db(rtl.rtl_gain), s=16, edgecolors=teal,
                facecolors='white', zorder=4, label='RTL simulation')
    bottom.axhline(0, color='#708396', lw=.8)
    bottom.scatter(freq/1e3, db(1 + raw_loop), label='Using individual optical repeats', **dots)
    bottom.plot(x, rejection, color=navy, lw=1.7, label='Using optical model')
    bottom.fill_between(x, rejection, 0, where=rejection<0, color=orange, alpha=.18)
    for ax in (top, mid, bottom):
        ax.set_xlim(left, right)
        ax.spines[['right','top']].set_visible(False)
        ax.spines[['left','bottom']].set_color('#a8b5c0')
        ax.grid(alpha=.14)
        ax.tick_params(labelsize=9)
        if col == 0:
            ax.axvspan(205, 225, color='#ebac4a', alpha=.21, lw=0)
            ax.legend(loc='upper right' if ax!=mid else 'lower right', fontsize=9,
                      framealpha=.95, edgecolor='none', ncol=2)
        else:
            for mark in (90, 100):
                ax.axvline(mark, color=orange, ls=':', lw=1.25)
    top.set_ylim(0, 6.55 if col == 0 else 2.55)
    mid.set_ylim((-54, -6) if col == 0 else (-30, -13))
    bottom.set_ylim(-4.1, 9)
    bottom.set_xticks([30, 90, 130, 175, 215, 250, 300, 350, 400, 450, 500, 550, 580]
                      if col == 0 else [80,85,90,95,100,105])
    bottom.set_xlabel('Fourier frequency (kHz)')
for ax, label in zip(axes[:,0], ['Optical tuning\n(MHz/V)', 'RP amplitude relative\nto bypass (dB)',
                                'Predicted beat\nrejection (dB)']):
    ax.set_ylabel(label)
axes[1,0].text(215, -9.5, '205–225', ha='center', fontsize=9, color='#864400')
for fk, y in [(90, 7.1), (100, 1.6)]:
    i = np.argmin(abs(f_hz - 1000*fk))
    axes[2,1].scatter(fk, rejection[i], color=orange, s=28, zorder=5)
    axes[2,1].text(fk, y, f'{rejection[i]:+.1f} dB', ha='center', color=orange,
                   fontsize=10, weight='bold', backgroundcolor='white')
fig.text(.088, .021, 'Positive rejection means lower beat noise. Orange below zero marks peaking. Only the optical response was measured on the bench.',
         color='#3f5367', fontsize=10.3)
fig.savefig(here/'rejection_breakdown.png', dpi=150)
