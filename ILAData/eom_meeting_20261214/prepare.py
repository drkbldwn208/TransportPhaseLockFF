"""Reproduce the physical fits and the three measured one-sided phase spectra."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
here = Path(__file__).resolve().parent
archive = here.parent
sys.path.insert(0, str(archive/'eom_controller_20261213/microscopic'))
sys.path.insert(0, str(archive/'hybrid_engagement_20261207/fli/gain_scan'))
import local_model as fit
from free_running_comparison import frequency_noise

rows = []
f = np.linspace(195, 245, 2001)
for name in ('signed', 'positive', 'weak', 'P3', 'P3P5'):
    parameters, gains = fit.parameters, fit.gains.copy()
    if name == 'positive':
        _, parameters, gains = fit.model.mechanical_fit(fit.f_kHz, fit.train.values, fit.model.SEEDS, fit.delay_s, coupling_sign=1)
    if name == 'weak':
        gains[1:] *= 0.35
    if name in ['P3','P3P5']:
        gains[1:]*=0
        gains[3]=fit.gains[3]
        if name=='P3P5':
            gains[5]=fit.gains[5]
    centers, widths = parameters.T
    h = np.full_like(f, gains[0], dtype=complex)
    for k, (c, b, g) in enumerate(zip(centers,widths,gains[1:])):
        rows.append([name, gains[0], c, b, g, fit.delay_s])
        h += g*c*b/(c*c-f*f+1j*b*f)
    h *= np.exp(-2j*np.pi*f*1e3*fit.delay_s)
    if name=='signed':
        assert max(abs(h-fit.response(f))) < 1e-9
    print(name, np.round(gains,3), 'min',abs(h).min(),'turns',np.ptp(np.unwrap(np.angle(h)))/(2*np.pi),
          'net deg',np.rad2deg(np.diff(np.unwrap(np.angle(h))[[0,-1]])), 'zero max', max(z.real for z in fit.model.numerator_zeros(parameters,gains)))
pd.DataFrame(rows,columns=['model','prompt_MHz_V','f0_kHz','width_kHz','G_MHz_V','delay_s']).to_csv(here/'models.csv',index=False)
d=fit.records
print('drive mVpp:', d.drive_mVpp.median(), 'IF',d.measured_if_hz.median())
print('frequencies',len(fit.held))
spectra={}
for label,pattern in [('free','FreeRunning*235410*.npz'),('slow1','FreqLockOnly*234521*.npz'),('slow2','FreqLockOnly*234633*.npz')]:
    path, = (Path.home()/'Downloads').glob(pattern)
    f_hz, Snu, Sphi = frequency_noise(path)
    print(label, 'RMS kHz, total and 195-245',np.sqrt(Snu.sum()*f_hz[0])/1e3,np.sqrt(Snu[(f_hz>=195e3)&(f_hz<=245e3)].sum()*f_hz[0])/1e3)
    spectra[label]=Sphi
np.savez(here/'spectra.npz',frequency_hz=f_hz,**spectra)
