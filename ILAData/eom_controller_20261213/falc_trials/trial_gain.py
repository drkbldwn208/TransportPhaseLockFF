"""Which analog settings still work with one 22-mode pole bank?

For each profile, recalculate the complex RP response from the fixed-point
header words, using a common mode exponent for the three drive vectors. Use
the old sweep loader, but compute the gain guard again by searching distance
from the full gain ramp to -1, including the extra phase error.
"""
from pathlib import Path
import re
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
MAIN = HERE.parent / "main"
sys.path.insert(0, str(MAIN))
import integrator as m

# Numbers in the filter headers are signed Verilog literals with fixed exponents.
def read_words(file):
    words = {}
    for line in file.read_text().splitlines():
        if '=' not in line:
            continue
        lhs, rhs = line.split('=')
        key = lhs.split(' [0:')[0].split()[-1]
        values = [int(i) for i in re.findall(r'-?\d+', rhs.replace("18'sd", ""))]
        words[key] = np.asarray(values, dtype=int)
    return words

profiles = {'Balanced':'compromise','Low':'rms','Upper':'band'}
words = {key:read_words(MAIN / ('PI_SLI5D_' + suffix) / 'controller_modes.svh')
         for key,suffix in profiles.items()}
shift = np.min([item['DRIVE_SHIFT'] for item in words.values()], axis=0)
for profile,item in words.items():
    for key in ('POLE_REAL','POLE_IMAG','POLE_SHIFT','STATE_SHIFT','DIRECT_FRAC'):
        np.testing.assert_array_equal(item[key], words['Balanced'][key])
    assert item['N_MODES'].item() == 22
    for key in ('DRIVE_REAL','DRIVE_IMAG'):
        item[key] = np.rint(item[key]*2.**(shift-item['DRIVE_SHIFT'])).astype(int)

# Compare these independently rounded coefficients with the deployed RTL constants.
rtl = read_words(HERE.parents[2]/'red_pitaya_eom_profiles/rtl/controller_modes.svh')
np.testing.assert_array_equal(rtl['DRIVE_SHIFT'], shift)
for profile,item in words.items():
    for key in ('POLE_REAL','POLE_IMAG','POLE_SHIFT','DIRECT_FRAC'):
        np.testing.assert_array_equal(item[key], rtl[key])
    for key in ('DRIVE_REAL','DRIVE_IMAG','DIRECT'):
        np.testing.assert_array_equal(item['DIRECT_GAIN' if key=='DIRECT' else key],
                                      rtl[profile.upper()+'_'+key])

def rp(profile, f_hz):
    """Fundamental response relative to delayed bypass, dimensionless."""
    u = words[profile]
    pole = 1 + (u['POLE_REAL']+1j*u['POLE_IMAG'])/2.**(17+u['POLE_SHIFT'])
    residue = (u['DRIVE_REAL']+1j*u['DRIVE_IMAG']) * 2.**(u['STATE_SHIFT']-shift-17)
    assert np.max(abs(pole)) < 1
    zinv = np.exp(-2j*np.pi*f_hz/31.25e6)
    correction = np.full(f_hz.shape, (u['DIRECT_GAIN']/2.**u['DIRECT_FRAC']).item(), complex)
    for p, r in zip(pole, residue):
        correction += .5*(r/(1-p*zinv)+r.conjugate()/(1-p.conjugate()*zinv))
    # The state input averages four samples and the output repeats four times.
    return 1+correction*(np.sinc(f_hz/31.25e6)/np.sinc(f_hz/125e6))**2

def min_return_distance(loop, cos_error, gain_vv):
    """Minimum |1+L| at each frequency, from zero gain through gain_vv plus 2 dB."""
    r = np.clip(cos_error, 0., 10**.1*gain_vv*abs(loop))
    return np.sqrt(np.maximum(0., 1+r*r-2*r*cos_error))

def gain_guard(f_hz, loop, delay_s):
    """Largest gain before |S| exceeds 2 or the resonant |L| exceeds 0.25."""
    angle_rad = np.maximum(0., abs(np.angle(-loop))-np.deg2rad(10.)-2*np.pi*f_hz*delay_s)
    cos_error = np.cos(angle_rad)
    triplet = (f_hz.round()>=205e3)&(f_hz.round()<=225e3)
    stop_unit = 10**.1*abs(loop[triplet]).max()
    low,high = 0., .25/stop_unit
    for _ in range(36):
        test = (low+high)/2
        if min_return_distance(loop,cos_error,test).min() >= .5:
            low=test
        else:
            high=test
    j = np.argmin(min_return_distance(loop,cos_error,low))
    return low, f_hz[j]/1e3 if high*stop_unit < .249999 else np.nan, stop_unit, cos_error

def evaluate():
    flat, fli9 = m.plants_pair()
    # A separate screen for the sparse 0.8–1 MHz region, for the flat + SLI models.
    raw = pd.read_csv(next((m.validate.FIT/'raw').glob('optical*.csv')))
    edge = raw[raw.valid & raw['flags'].fillna('').eq('') & (raw.frequency_hz.round()>8e5)]
    f = edge.frequency_hz.to_numpy()
    fm = (edge.fm_real_hz_per_v+1j*edge.fm_imag_hz_per_v).to_numpy()
    flat['Sparse high'] = (f,.18*1.036*np.exp(-2j*np.pi*f*(219.65e-9+25e-9))*fm/(1j*f))
    rows, sweeps, gains, bode = [], [], [], []
    for pname in profiles:
        test_hz = np.array([0,5,10,30,40,50,60,75,90,100,130,175,200,208,210,213,219,225,300,350,359,400,528,555,650,750,850,990])*1e3
        for f_hz, digital in zip(test_hz, rp(pname,test_hz)):
            bode.append([pname,f_hz/1e3,abs(digital),20*np.log10(abs(digital)),np.angle(digital,deg=True)])
        for state in ('0D','SLI1D','SLI2D','SLI5D','FLI9'):
            delay_s = 20e-9 if state=='FLI9' else 72.5e-9
            groups = m.stage(state,flat,fli9)
            all_f = np.concatenate([f for f,h in groups.values()])
            all_loop = np.concatenate([h for f,h in groups.values()])*rp(pname,all_f)
            cap, low_fc, stop, cosine = gain_guard(all_f,all_loop,delay_s)
            f,h=groups['Dec 11 fitted grid']
            unit=h*rp(pname,f)
            for gain in ([.3,.5,.7] if state=='FLI9' else [.75,1.5,2.2,2.6,3.]):
                L=gain*unit
                rejection=20*np.log10(abs(1+L))
                noise=abs(1+np.interp(m.noise_f,f,L))**-2
                peak=-20*np.log10(min_return_distance(all_loop,cosine,gain).min())
                gains.append([pname,state,gain,cap,low_fc,peak,stop*gain])
                line = dict(profile=pname,stage=state,gain_V_V=gain,peak_dB=-min(rejection),
                            peak_kHz=f[np.argmin(rejection)]/1e3)
                for low,high in [(30,50),(30,300),(205,225),(300,380),(300,580)]:
                    use=(m.noise_f>=low*1e3)&(m.noise_f<high*1e3)
                    w=m.psd.slow_holdout.to_numpy()[use]*m.df
                    line[f'rms_{low}_{high}_rad']=np.sqrt(w@noise[use])
                    sel=(f>=low*1e3)&(f<high*1e3)
                    line[f'median_{low}_{high}_dB']=np.median(rejection[sel])
                rows.append(line)
                if (gain,state) in [(.75,'0D'),(1.5,'0D'),(2.2,'0D'),(2.6,'0D'),(2.6,'SLI2D'),(.7,'FLI9')]:
                    sweeps.append((pname,state,gain,f,rejection))
    pd.DataFrame(gains,columns=['profile','stage','gain_V_V','guard_V_V','limit_kHz',
        'guarded_peak_dB','guarded_stop_return']).to_csv(HERE/'limits.csv', index=False,float_format='%.6g')
    pd.DataFrame(rows).to_csv(HERE/'predictions.csv', index=False,float_format='%.6g')
    pd.DataFrame(bode,columns=['profile','freq_kHz','filter_over_bypass_V_V',
        'filter_over_bypass_dB','phase_deg']).to_csv(HERE/'rp_check.csv',index=False,float_format='%.6g')
    return sweeps

def plot(sweeps):
    fig,(ax,bx)=plt.subplots(2,1,figsize=(11,6.5),layout='constrained',sharex=True)
    colors={.75:'#a3abb7',1.5:'#6196a8',2.2:'#006191',2.6:'#163965'}
    by_profile={'Balanced':'#077b73','Low':'#146992','Upper':'#bc4c0c'}
    for name,state,gain,f,rejection in sweeps:
        if name=='Balanced' and state=='0D':
            ax.plot(f/1e3,rejection,color=colors[gain],label=f'{gain:g} V/V')
        if name=='Balanced' and state=='FLI9':
            ax.plot(f/1e3,rejection,color='#b45b24',ls='--',lw=1.3,label='FLI 9 at 0.7 V/V')
        if state=='SLI2D' and gain==2.6:
            bx.plot(f/1e3,rejection,color=by_profile[name],label=name,lw=1.5)
    for a in (ax,bx):
        a.set_xscale('log')
        a.legend(loc='upper right',ncol=3,fontsize=9,frameon=False)
        a.set_xlim(30,580)
        a.set_ylim(-4.5,10)
        a.set_ylabel('Predicted rejection (dB)')
        a.axhline(0,color='.15',ls='--',lw=.9)
        a.axvspan(205,225,color='#c2cbd2',alpha=.4,lw=0)
        a.axvspan(300,380,color='#eab898',alpha=.2,lw=0)
        a.grid(alpha=.15)
        a.spines[['right','top']].set_visible(False)
    ticks=[30,40,50,60,75,90,110,130,150,175,210,250,300,350,400,480,580]
    bx.set_xticks(ticks,labels=[str(x) for x in ticks])
    bx.set_xlabel('Fourier frequency (kHz)')
    ax.set_title('Balanced profile   /   flat FALC gain ladder with one FLI 9 comparison',loc='left',fontsize=12)
    bx.set_title('Profile comparison   /   SLI at 2 kHz, FALC gain 2.6 V/V',loc='left',fontsize=12)
    fig.suptitle('Positive rejection means a quieter beat    ·    gain measured at loaded MAIN / FALC input, 200 kHz',fontsize=13)
    fig.savefig(HERE/'trial_gain.png',dpi=150)

if __name__=='__main__':
    plot(evaluate())
