"""Compare relative beat phase spectra measured by I/Q with a linear candidate prediction.
One-sided PSD in rad^2/Hz. Disturbance projection assumes additive external phase
noise and uses fast-open records with the slow frequency lock engaged.
"""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'hybrid_engagement_20261207/fli/gain_scan'))
from free_running_comparison import frequency_noise


def display_spectrum(ax, f_hz, psd, edges_hz, **style):
    # Average spectral density in logarithmic display bins, in linear power.
    use = np.isfinite(psd)
    total = np.histogram(f_hz[use], edges_hz, weights=psd[use].astype(float))[0]
    n = np.histogram(f_hz[use], edges_hz)[0]
    center_hz = np.sqrt(edges_hz[:-1]*edges_hz[1:])
    ax.loglog(center_hz[n>0]/1e3, total[n>0]/n[n>0], **style)


def main():
    downloads = Path.home() / 'Downloads'
    files = {
        'slow_train': next(downloads.glob('FreqLockOnly*234521*.npz')),
        'slow_holdout': next(downloads.glob('FreqLockOnly*234633*.npz')),
        'installed_1': next((downloads/'laser_iq_records').glob('FLI 9 with RP*032733*.npz')),
        'installed_2': next((downloads/'laser_iq_records').glob('FLI 9 with RP*032816*.npz')),
    }
    path = HERE/'measured_phase_psd.csv'
    if path.exists():   # Reuse calibrated I/Q spectra when evaluating another controller.
        psd = pd.read_csv(path)
    else:
        spectra = {}
        for name, iq_path in files.items():
            f_hz, _, spectra[name] = frequency_noise(iq_path)
        psd = pd.DataFrame({'frequency_hz': f_hz, **spectra})
        psd.to_csv(path,index=False,float_format='%.10g')
    f_hz = psd.frequency_hz.to_numpy()
    models = {'predicted':HERE/'optimized_return.csv'}
    if (HERE/'wideband/optimized_return.csv').is_file():
        models['wideband'] = HERE/'wideband/optimized_return.csv'
    if (HERE/'balanced/optimized_return.csv').is_file():
        models['balanced'] = HERE/'balanced/optimized_return.csv'
    predictions = []
    for model, model_path in models.items():
        loop = pd.read_csv(model_path)
        s_squared = 1/abs(1 + loop.loop_real + 1j*loop.loop_imag)**2
        gain = np.interp(f_hz,loop.frequency_hz,s_squared,left=np.nan,right=np.nan)
        for record in ('train','holdout'):
            column = model+'_'+record
            psd[column] = psd['slow_'+record] * gain
            predictions.append(column)
    psd[['frequency_hz',*predictions]].dropna(how='all',subset=predictions).to_csv(HERE/'predicted_phase_psd.csv',index=False,float_format='%.10g')
    rms_rows = []
    for lo, hi in [(10,30),(30,50),(50,100),(100,170),(170,200),(200,230),(230,300),(50,300),(30,300),(300,580)]:
        band = (f_hz >= 1000*lo) & (f_hz < 1000*hi)
        for name in list(files)+predictions:
            values = psd[name].to_numpy()[band]
            rms_rows.append([lo, hi, name, np.sqrt(np.mean(np.diff(f_hz))*values.sum())])
    rms = pd.DataFrame(rms_rows,columns=['low_kHz','high_kHz','condition','phase_rms_rad'])
    rms.to_csv(HERE/'phase_psd_integrals.csv',index=False,float_format='%.6g')
    print(rms.query('low_kHz==50 and high_kHz==300').to_string(index=False))
    fig,(ax,bx) = plt.subplots(1,2,figsize=(12.3,4.7),layout='constrained')
    edges = np.geomspace(1e3,600e3,430)
    for col, color, fmt, label in [
        ('slow_train','#116395','-','Slow lock only, shot 1'),
        ('slow_holdout','#60a1bf','--','Slow lock only, shot 2'),
        ('installed_1','#a24c15','-','Installed RP + FLI 9 + offload, shot 1'),
        ('installed_2','#de8d45','--','Installed RP + FLI 9 + offload, shot 2')]:
        display_spectrum(ax,f_hz,psd[col].values,edges,color=color,linestyle=fmt,lw=1.35,label=label)
    ax.set(title='Measured optical beat phase noise',xlim=(1,600))
    colors = [('slow_holdout','#2c729a','-','Measured slow lock only, shot 2'),
              ('predicted_holdout','#80765c','--','Controller optimized over 50–300 kHz')]
    if 'wideband' in models:
        colors.append(('wideband_holdout','#238259','-','Controller optimized over 30–300 kHz'))
    if 'balanced' in models:
        colors = [colors[0], ('wideband_holdout','#8c7450','--','Lowest modeled 30–300 kHz variance'),
                  ('balanced_holdout','#238259','-','Candidate improving both bands')]
    for col,color,style,label in colors:
        display_spectrum(bx, f_hz, psd[col].values,np.geomspace(30e3,580e3,430),color=color,linestyle=style,lw=1.4,label=label)
    bx.set(title='Predicted residual on the held-out noise record',xlim=(30,580))
    bx.axvspan(206,225,color='#d2a146',alpha=.17,label='206–225 kHz resonance cluster')
    for a in (ax,bx):
        a.grid(which='both',alpha=.15)
        a.legend(fontsize=8.2,frameon=False,loc='upper right')
        a.set(xlabel='Offset frequency (kHz)',ylabel='One-sided phase PSD (rad²/Hz)')
    fig.savefig(HERE/'phase_psd.png',dpi=175)

if __name__ == '__main__':
    main()
