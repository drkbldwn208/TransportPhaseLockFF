"""Local six-pair inversion of measured optical FM resonances, 195–245 kHz.

Mirror the fitted RHP zero to keep the inverse stable. Broaden only the
inverse pole near 220.44 kHz until the controller stays within 8.55 dB.
Use the same 31.25 MS/s matched-z mapping and four-sample boxcar path model
as the existing digital design. This standalone calculation leaves existing
coefficients and hardware untouched.
"""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import signal
from scipy.optimize import brentq

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
sys.path.insert(0, str(ROOT))
from design_inverse import FS_HZ, background, scan

max_boost_db = 8.55
fit = pd.read_csv(ROOT / "fit/cluster_zero_sign_test.csv").query("model == 'signed'")
pole_khz = fit.pole_kHz.to_numpy()
pole_width_khz = fit.pole_width_kHz.to_numpy()
zero_khz = fit.zero_kHz.to_numpy()
zero_width_khz = fit.signed_zero_width_kHz.to_numpy()
null_index = np.argmin(abs(zero_khz - 220.44))


def inverse_sos(null_width_khz):
    widths = abs(zero_width_khz)
    widths[null_index] = null_width_khz
    digital_zeros = np.exp(np.pi * 1000 * (-pole_width_khz + 2j * pole_khz) / FS_HZ)
    digital_poles = np.exp(np.pi * 1000 * (-widths + 2j * zero_khz) / FS_HZ)
    sections = []
    for z, p in zip(digital_zeros, digital_poles):
        num = np.poly([z, z.conjugate()]).real
        den = np.poly([p, p.conjugate()]).real
        sections.append(np.r_[num * den.sum()/num.sum(), den])
    return np.array(sections)


def response(sos, freq_hz):
    h = signal.sosfreqz(sos, worN=freq_hz, fs=FS_HZ)[1]
    box = (np.sinc(freq_hz/FS_HZ) / np.sinc(freq_hz/(4*FS_HZ)))**2
    return 1 + (h-1)*box


def db(x):
    return 20*np.log10(abs(x))


def principal_phase_rms(h):
    return np.sqrt(np.mean(np.angle(h, deg=True)**2))


freq_hz = np.arange(195000.,245001.,5.)
guard_hz = np.unique(np.r_[freq_hz, np.arange(0.,1e6+100,100.), np.linspace(1e6,FS_HZ/2,4000)])
width_khz = brentq(lambda w: max(db(response(inverse_sos(w),guard_hz)))-max_boost_db,
                   abs(zero_width_khz[null_index]),8.)
wide = inverse_sos(width_khz)
mirror = inverse_sos(abs(zero_width_khz[null_index]))
old = np.loadtxt(ROOT/'inverse_sos.csv',delimiter=',',skiprows=1)
for name,sos in [('limited',wide),('unity_dc_mirror',mirror)]:
    assert np.all([max(abs(np.roots(row[3:])))<1 for row in sos])
    pd.DataFrame(sos,columns="b0 b1 b2 a0 a1 a2".split()).to_csv(OUT/f'cluster_only_{name}_sos.csv',index=False,float_format='%.17g')

train, test = scan()
background_response,_,_ = background(train.index.to_numpy(),train.to_numpy())
curve = pd.read_csv(ROOT/'fit/local_fit_curves.csv').query("band=='cluster'")
plant = np.interp(freq_hz,curve.frequency_hz,curve.fit_real_MHz_V+1j*curve.fit_imag_MHz_V)
ideal_gain = abs(background_response(freq_hz)/plant)
qwide = response(wide,freq_hz)
qmirror = response(mirror,freq_hz)
qold = response(old,freq_hz)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,ax = plt.subplots(3,1,figsize=(10,8.1),layout='constrained',sharex=True)
gray,blue,orange,green = '#585d68','#006aad','#cf5d0e','#107865'
for a in ax:
    a.grid(alpha=.19)
    a.axvspan(219.,221.,color='#efe5d1',alpha=.55)
for name,h,c,ls in [('Full-band candidate',qold,orange,'-'),('Six-pair local inverse, boost limited',qwide,blue,'-'),
                    ('Local inverse, boost unlimited',qmirror,green,'--')]:
    ax[0].plot(freq_hz/1000,db(h),color=c,ls=ls,lw=1.7,label=name)
    ax[1].plot(freq_hz/1000,abs(plant*h),color=c,ls=ls,lw=1.8)
    ax[2].plot(freq_hz/1000,np.rad2deg(np.unwrap(np.angle(plant*h))),color=c,ls=ls,lw=1.8)
# A prior run of the clocked multisine test provides directly measured
# simulated controller gains. Optical predictions use the same fitted plant.
rtl_csv = OUT/'cluster_rtl/rtl_response.csv'
if rtl_csv.is_file():
    import hashlib
    import json
    meta=json.loads((rtl_csv.parent/'rtl_metrics.json').read_text())
    assert meta['inverse_sos_sha256']==hashlib.sha256((OUT/'cluster_only_limited_sos.csv').read_bytes()).hexdigest()
    data=pd.read_csv(rtl_csv)
    data=data[data.frequency_hz.between(freq_hz.min(),freq_hz.max())].iloc[::6]
    f=data.frequency_hz.to_numpy(); h=(data.simulated_real+1j*data.simulated_imag).to_numpy()
    simulated=np.interp(f,freq_hz,plant)*h
    relphase=np.angle(simulated,deg=True)
    unwrap_reference=np.interp(f,freq_hz,np.rad2deg(np.unwrap(np.angle(plant*qwide))))
    relphase+=360*np.rint((unwrap_reference-relphase)/360)
    for a,y in zip(ax,[db(h),abs(simulated),relphase]):
        a.scatter(f/1000,y,facecolors="white",edgecolors=blue,linewidth=.9,s=17,zorder=4)
    ax[1].scatter([],[],facecolors="white",edgecolors=blue,s=17,label="Clocked RTL · limited inverse")
ax[0].axhline(max_boost_db,color='0.45',ls=':',lw=1.1)
ax[0].text(196,max_boost_db+1.2,'Chosen 8.55 dB boost ceiling',fontsize=9,color='#444')
ax[1].plot(freq_hz/1000,abs(plant),color=gray,lw=1.2,alpha=.67,label="Fitted plant without filter")
ax[2].plot(freq_hz/1000,np.rad2deg(np.unwrap(np.angle(plant))),color=gray,lw=1.2,alpha=.67)
ax[1].legend(loc='upper right',fontsize=8.5)
ax[0].legend(ncol=3,fontsize=8.5,loc='upper left')
ax[0].set_ylabel('Controller gain (dB)')
ax[1].set_ylabel('Optical FM gain (MHz/V)')
ax[2].set_ylabel('Optical FM phase (degrees)')
ax[2].set_xlabel('Modulation frequency (kHz)')
ax[0].set_ylim(-20,28)
ax[2].set_yticks([-360,-270,-180,-90,0])
ax[2].set_xlim(195,245)
fig.suptitle("How much flatter can the 195–245 kHz response be?",fontsize=16)
fig.savefig(OUT/'magnitude_inverse_comparison.png',dpi=155)
plt.close(fig)

rows=[]
for lo,hi in [(195,245),(207,214),(215,230)]:
    y = test.loc[lo*1e3:hi*1e3]
    f = y.index.to_numpy()
    for label,h in [('bypass',np.ones(len(f))),('18-mode',response(old,f)),('6-mode limited',response(wide,f)),('6-mode unlimited',response(mirror,f))]:
        v=y.to_numpy()*h; rel=v/background_response(f)
        rows.append((lo,hi,label,len(f),abs(v).min(),abs(v).max(),np.ptp(db(v)),db(rel).min(),db(rel).max(),principal_phase_rms(rel)))
table = pd.DataFrame(rows,columns=['lo_kHz','hi_kHz','filter','points','min_MHz_per_V','max_MHz_per_V',
                                   'absolute_ripple_p2p_dB','min_relative_dB','max_relative_dB','relative_phase_rms_deg'])
table.to_csv(OUT/'heldout_local_benchmarks.csv',index=False)
print(table.to_string(index=False,float_format=lambda x:f'{x:.3f}'))
print(f'220.44 kHz inverse pole width: {abs(zero_width_khz[null_index]):.4f} -> {width_khz:.4f} kHz')
print(f'unlimited peak boost {max(db(qmirror)):.2f} dB; limited boost {max(db(qwide)):.2f} dB at {freq_hz[db(qwide).argmax()]/1e3:.3f} kHz')
points = []
for f in [207920,209750,213060,219440,220440,220625,225600]:
    n=abs(freq_hz-f).argmin()
    points.append((f,abs(plant[n]),abs(background_response(freq_hz[n])),db(ideal_gain[n]),
                   db(qold[n]),db(qwide[n]),abs(plant[n]*qold[n]),abs(plant[n]*qwide[n]),np.angle(plant[n]*qwide[n],deg=True)))
df = pd.DataFrame(points,columns=['frequency_hz','fit_MHz_V','background_MHz_V','ideal_pointwise_inverse_dB',
                       '18mode_gain_dB','6mode_limited_gain_dB','18mode_compensated_MHz_V','6mode_limited_compensated_MHz_V','6mode_limited_phase_deg'])
df.to_csv(OUT/'local_gain_budget.csv',index=False)
print(df.to_string(index=False,float_format=lambda x:f'{x:.3f}'))
