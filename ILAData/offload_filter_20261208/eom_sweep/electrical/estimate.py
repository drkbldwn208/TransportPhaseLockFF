"""Split preamp-input → optical FM response using the scope-loaded amplifier measurement."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

out = Path(__file__).resolve().parent
optical_dir = out.parent
prior = out.parents[2] / 'hybrid_engagement_20261207/fli/custom_intermediate'
tek = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/media/levlabcukomen/0123-4567')


def tone(t_s, y_v, f_hz):
    angle = 2 * np.pi * f_hz * t_s
    basis = np.column_stack((np.cos(angle), np.sin(angle), np.ones_like(t_s)))
    coeff = np.linalg.lstsq(basis, y_v, rcond=None)[0]
    return coeff[0] - 1j*coeff[1], np.std(y_v - basis @ coeff)


records = []
for i in range(44, 60):
    stem = tek / f'ALL{i:04}' / f'F{i:04}'
    t, vin = np.loadtxt(str(stem)+'CH1.CSV', delimiter=',', usecols=(3, 4)).T
    t2, vout = np.loadtxt(str(stem)+'CH2.CSV', delimiter=',', usecols=(3, 4)).T
    np.testing.assert_array_equal(t, t2)
    fs = 1/np.mean(np.diff(t))
    df = fs/len(t)
    coarse = df*np.argmax(abs(np.fft.rfft((vin-vin.mean())*np.hanning(len(t)))))
    f = minimize_scalar(lambda freq: tone(t, vin, freq)[1],
                        bounds=(coarse-df/2, coarse+df/2), method='bounded').x
    drive, _ = tone(t, vin, f)
    response, noise = tone(t, vout, f)
    h = response/drive
    records.append(dict(record=i, frequency_hz=f, nominal_hz=round(f/100)*100,
                        drive_vpp=2*abs(drive), output_vpp=2*abs(response),
                        output_fit_residual_vrms=noise, gain_v_per_v=abs(h),
                        phase_deg=np.angle(h, deg=True), h_real=h.real, h_imag=h.imag))
records = pd.DataFrame(records)
records.to_csv(out/'electrical_per_capture.csv', index=False)
amp = records.groupby('nominal_hz')[['h_real','h_imag']].mean()
h = amp.h_real + 1j*amp.h_imag
result = pd.DataFrame(dict(amp_v_per_v=abs(h), amp_deg=np.angle(h, deg=True),
                           n_electrical=records.groupby('nominal_hz').size()), index=amp.index)
broad = pd.read_csv(prior/'fli9_three_point_estimate.csv').drop_duplicates('frequency_hz').set_index('frequency_hz')
name = 'composite_mhz_per_v'
result[name] = broad.measured_frequency_gain_mhz_per_v
result['composite_deg'] = broad.measured_fm_phase_deg
result['composite_magnitude_source'] = np.where(result[name].notna(), 'scope', '')
wide = pd.read_csv(prior/'amplifier_comparison.csv')
wide = wide[wide.path=='Custom intermediate'].set_index('drive_hz')
result['composite_phase_sem_deg'] = wide.phase_sem_deg
four = pd.read_csv(prior/'scope_400khz.csv')
v = np.asarray(four.real_hz_v + 1j*four.imag_hz_v)
project = v * np.exp(-1j*np.angle(v.mean()))
result.loc[400000,'composite_phase_sem_deg'] = np.degrees(project.imag.std(ddof=1)/np.sqrt(len(v))/abs(v.mean()))
fine = pd.read_csv(optical_dir/'combined_transfer.csv').set_index('drive_hz')
assert set(fine.index) <= set(result.index)
result.loc[fine.index, name] = fine.iq_gain_mhz_per_v
result.loc[fine.index, 'composite_magnitude_source'] = 'long IQ, scope drive calibration'
result.loc[fine.index,'composite_deg'] = fine.fm_phase_deg
result.loc[fine.index,'composite_phase_sem_deg'] = fine.fm_phase_sem_deg
result['independent_scope_mhz_per_v'] = fine.scope_gain_mhz_per_v
result['effective_eom_khz_per_v'] = 1000*result[name]/result.amp_v_per_v
result['effective_eom_deg'] = result.composite_deg - result.amp_deg
result.to_csv(out/'transfer_functions.csv',index_label='frequency_hz')
delay_s, intercept = np.polyfit(result.index.to_numpy(), np.radians(result.amp_deg), 1)
delay_s /= -2*np.pi
print(result.round(3).to_string())
print('Apparent electrical delay, ns:',round(delay_s*1e9,2))

for detail in (True, False):
    r = result.loc[205000:213000] if detail else result
    fig, ax = plt.subplots(2, 3, figsize=(12.6, 5.7), sharex='col', layout='constrained')
    specs = [('Amplifier into scope','amp_v_per_v','amp_deg','Gain (V/V)','#007060'),
             ('Preamp input → beat frequency',name,'composite_deg','FM gain (MHz/V input)','#285b94'),
             ('Effective EOM tuning','effective_eom_khz_per_v','effective_eom_deg','FM gain (kHz/V amp output)','#a54a22')]
    for j,(title, mag, phase, ylabel, color) in enumerate(specs):
        g = r.dropna(subset=[mag])
        x = g.index/1e3
        style = '.-' if detail or j==0 else '.'
        ax[0,j].plot(x,g[mag],style, c=color,ms=9,lw=1.15)
        ax[1,j].plot(x,g[phase],style, c=color,ms=9,lw=1.15)
        if j:
            ax[1,j].errorbar(x,g[phase],yerr=g.composite_phase_sem_deg, fmt='none',ecolor=color,capsize=3)
            check = g.independent_scope_mhz_per_v
            if j==2: check = 1000*check/g.amp_v_per_v
            ax[0,j].plot(x,check,'o',mfc='none',mec=color,ms=7, label='scope-only cross-check')
            ax[0,j].legend(frameon=False, fontsize=8,loc='best')
        if detail and j==0:
            ax[0,j].set_ylim(42.4,43.8)
            ax[1,j].set_ylim(-14.5,-12)
        ax[0,j].set_title(title, fontsize=11,weight='bold')
        ax[0,j].set_ylabel(ylabel)
        ax[1,j].set_ylabel('Phase (deg)')
        ax[1,j].set_xlabel('Drive frequency (kHz)')
        for a in ax[:,j]:
            a.grid(alpha=.2)
            a.spines[['top','right']].set_visible(False)
    fig.suptitle('Amplifier and optical response, '+('205–213 kHz' if detail else '60–600 kHz'),fontsize=15)
    fig.savefig(out/('local_response.png' if detail else 'wide_response.png'),dpi=170)
    plt.close(fig)
