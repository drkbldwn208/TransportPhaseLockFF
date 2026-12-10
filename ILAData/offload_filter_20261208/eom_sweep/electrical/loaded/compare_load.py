"""Compare voltage at the EOM enclosure tee to the voltage before the preamp."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import minimize_scalar

out = Path(__file__).resolve().parent
source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/media/levlabcukomen/0123-4567')
prior = pd.read_csv(out.parent/'electrical_per_capture.csv').set_index('record')
optical = pd.read_csv(out.parent/'transfer_functions.csv').set_index('frequency_hz')


def phasors(t, volts, frequency_hz):
    angle = 2*np.pi*frequency_hz*t
    basis = np.column_stack((np.cos(angle), np.sin(angle), np.ones_like(t)))
    coeff = np.linalg.lstsq(basis, volts, rcond=None)[0]
    return coeff[0] - 1j*coeff[1], np.std(volts-basis@coeff, axis=0)


rows = []
for record in range(58, 66):
    stem = source/f'ALL{record:04d}'/f'F{record:04d}'
    t, vin = np.loadtxt(str(stem)+'CH1.CSV', usecols=(3, 4), delimiter=',').T
    t2, vout = np.loadtxt(str(stem)+'CH2.CSV', usecols=(3, 4), delimiter=',').T
    np.testing.assert_array_equal(t, t2)
    volts = np.stack([vin, vout],axis=1)
    fs = 1/np.mean(np.diff(t))
    df = fs/len(t)
    nfft = 8*len(t)
    guess = fs/nfft*np.argmax(abs(np.fft.rfft((vin-vin.mean())*np.hanning(len(t)),nfft)))
    f = minimize_scalar(lambda hz: phasors(t,vin,hz)[1],bounds=(guess-df/2,guess+df/2),method='bounded').x
    v, noise = phasors(t, volts, f)
    h = v[1]/v[0]
    if record in (58, 59):
        # The same captures were included in the previously fitted scope-only dataset.
        baseline = prior.loc[record]
        np.testing.assert_allclose(h, baseline.h_real+1j*baseline.h_imag, rtol=1e-5)
        continue
    key = round(f/100)*100
    old = optical.loc[key]
    voltage_gain_ratio = h/(old.amp_v_per_v*np.exp(1j*np.deg2rad(old.amp_deg)))
    eom = (old.composite_mhz_per_v*1e3*np.exp(1j*np.deg2rad(old.composite_deg)))/h
    rows.append(dict(record=f'ALL{record:04}',frequency_hz=key,fitted_hz=f,
                     input_vpp=2*abs(v[0]),tee_vpp=2*abs(v[1]), loaded_gain_v_per_v=abs(h),
                     loaded_phase_deg=np.angle(h,deg=True), loaded_real=h.real,loaded_imag=h.imag,
                     scope_only_gain_v_per_v=old.amp_v_per_v,scope_only_phase_deg=old.amp_deg,
                     gain_change_db=20*np.log10(abs(voltage_gain_ratio)),phase_change_deg=np.angle(voltage_gain_ratio,deg=True),
                     previous_composite_mhz_per_v=old.composite_mhz_per_v,previous_composite_fm_phase_deg=old.composite_deg,
                     inferred_tuning_khz_per_v=abs(eom),inferred_fm_phase_deg=np.angle(eom,deg=True),
                     previous_optical_phase_sem_deg=old.composite_phase_sem_deg))
r=pd.DataFrame(rows)
r.to_csv(out/'loaded_transfer.csv',index=False)
f=r.frequency_hz/1e3
fig,axes=plt.subplots(2,2,figsize=(10.4,6.2),sharex='col',layout='constrained')
for ax,loaded,old,units in [(axes[0,0],r.loaded_gain_v_per_v,r.scope_only_gain_v_per_v,'Voltage gain (V/V)'),
                            (axes[1,0],r.loaded_phase_deg,r.scope_only_phase_deg,'Phase (degrees)')]:
    ax.plot(f,old,'o--',mfc='white',c='#66737e',ms=6,lw=1.2,label='Scope only')
    ax.plot(f,loaded,'o-',c='#007865',ms=5,lw=1.3,label='EOM + scope')
    ax.set_ylabel(units)
axes[0,0].set_ylim(42.3,44.4)
axes[0,0].legend(frameon=False,loc='upper left')
axes[0,0].set_title('Amplifier voltage gain at the tee',weight='bold')
axes[0,1].plot(f,r.inferred_tuning_khz_per_v,'o-',color='#a34420')
axes[0,1].set_title('Earlier optical FM ÷ loaded voltage gain',weight='bold')
axes[0,1].set_ylabel('FM tuning (kHz/V at tee)')
axes[1,1].errorbar(f,r.inferred_fm_phase_deg,yerr=r.previous_optical_phase_sem_deg,fmt='o-',color='#a34420',capsize=3)
axes[1,1].set_ylabel('FM phase (degrees)')
for ax in axes.ravel():
    ax.spines[['right','top']].set_visible(False)
    ax.grid(alpha=.22)
for ax in axes[1]: ax.set_xlabel('Drive frequency (kHz)')
fig.savefig(out/'loaded_response.png',dpi=165)
print(r[['record','fitted_hz','tee_vpp','loaded_gain_v_per_v','loaded_phase_deg','gain_change_db','phase_change_deg','inferred_tuning_khz_per_v','inferred_fm_phase_deg']].round(3).to_string(index=False))
print('205–213 kHz electrical gain and phase ranges',20*np.log10(r.loaded_gain_v_per_v[1:].max()/r.loaded_gain_v_per_v[1:].min()),np.ptp(r.loaded_phase_deg[1:]))
