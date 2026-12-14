"""Compare composite loop gains, including the actual burst drive responses.

The analog gain is normalized at 200 kHz, even though the digital controller
deliberately attenuates the command near that frequency. Phase PSD is the
slow-locked optical beat with the fast feedback open. No simulated RMS here
includes the piezo handoff, saturation, noise injected by the mixer or slips.
"""
from pathlib import Path
import sys
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'main'))
import integrator as m

flat,measured=m.plants_pair()
f,raw=measured['Dec 11 fitted grid']
summary=[]
response_table=dict(frequency_hz=f)
results={}
candidates=[
    ('Previous 8 modes, FLI 9',m.fli_dir,'FLI9','#737880'),
    ('22 modes, low-frequency priority',m.HERE/'PI_SLI5D_rms','SLI5D','#166794'),
    ('22 modes, balanced',m.HERE/'PI_SLI5D_compromise','SLI5D','#008472'),
    ('22 modes, upper-band priority',m.HERE/'PI_SLI5D_band','SLI5D','#c2551c')]
for label,folder,k,color in candidates:
    eq=m.eq_from(folder,old=k=='FLI9')
    r,L=m.assess(m.stage(k,flat,measured),eq,k,label,100.)
    gain=r['gain']
    use=(f>=300e3)&(f<380e3)
    r['median_rejection_300_380']=np.median(20*np.log10(abs(1+L[use])))
    r['peak_kHz']=f[np.argmin(abs(1+L))]/1e3
    # The nominal gain guard covers all intermediate gain values in the measured band.
    cross=np.flatnonzero(np.diff(abs(L)>1))
    r['crossings_kHz']=' '.join('%.2f'%(f[i]/1e3) for i in cross)
    summary.append(r)
    key=folder.name
    response_table[key+'_real']=L.real
    response_table[key+'_imag']=L.imag
    response_table[key+'_rejection_db']=20*np.log10(abs(1+L))
    results[label]=(color,L)
    if k!='FLI9':
        # Extrapolation for isolating risks. Assume prompt flat FM response below 30 kHz.
        sub=np.geomspace(1,3e4,1000)
        opt=abs(flat['Dec 11 fitted grid'][1][0])*3e4/(1j*sub)*np.exp(-2j*np.pi*sub*(185+219.65+77.5)*1e-9)
        Llow=opt*eq(sub)*gain*(1j*sub+5000)/(1j*sub+5000/10**1.8)/abs((2e5j+5000)/(2e5j+5000/10**1.8))
        print(key,'(extrapolated) minimum distance to -1 below 30 kHz at full gain',min(abs(1+Llow)), 'min unwrapped phase',np.min(np.unwrap(np.angle(Llow)))*180/np.pi)
        assert np.isfinite(L).all()
        # Check the calculation against the independently read out saved performance table.
        assert np.isclose(r['slow_holdout_30_300'],pd.read_csv(folder/'performance.csv').slow_holdout_30_300[0])
tab=pd.DataFrame(summary)
tab.to_csv(HERE/'comparison.csv',index=False,float_format='%.7g')
pd.DataFrame(response_table).to_csv(HERE/'loop_curves.csv',index=False,float_format='%.8g')
print(tab[['shape','gain','slow_train_30_300','slow_holdout_30_300','slow_holdout_300_380','slow_holdout_300_580','slow_holdout_30_580','median_rejection_300_380','peak_kHz','peak_dB','guarded_max_stop','burst_max_stop','crossings_kHz']].round(3).to_string(index=False))

fig,(a,b)=plt.subplots(2,1,figsize=(11,6.3),sharex=True,layout='constrained',height_ratios=[1,1.35])
for label,(color,L) in results.items():
    lw=1.5 if 'balanced' not in label else 1.8
    a.plot(f/1e3,20*np.log10(abs(L)),lw=lw,color=color,label=label)
    b.plot(f/1e3,20*np.log10(abs(1+L)),lw=lw,color=color)
for ax in (a,b):
    ax.set_xscale('log')
    xt=[30,40,50,60,75,90,110,130,150,175,215,250,300,350,400,480,580]
    ax.set_xticks(xt,labels=[str(v) for v in xt])
    ax.set_xlim(30,580)
    ax.axvspan(205,225,color='#787878',alpha=.15,lw=0)
    ax.axvspan(300,380,color='#fddabc',alpha=.36,lw=0)
    ax.axhline(0,lw=.9,color='0.18',ls='--')
    ax.grid(alpha=.17)
    ax.spines[['top','right']].set_visible(False)
a.set(ylabel='Loop gain |L| (dB)',ylim=(-39,13))
a.legend(ncol=2,fontsize=9,loc='lower left',framealpha=.95)
a.text(215,9,'205–225',fontsize=9,ha='center')
a.text(338,9,'300–380',fontsize=9,ha='center')
b.set(ylabel='Noise rejection (dB)\nPositive means quieter',ylim=(-5.5,11),xlabel='Fourier frequency (kHz)')
fig.suptitle('Intermediate electrode only    /    modeled FALC with 5 kHz SLI for the three new designs',fontsize=14)
fig.savefig(HERE/'comparison.png',dpi=140)
# The optical response briefly grows after turn-off at the destructive interference dip.
d=pd.read_csv(HERE.parent/'eom_ringdown_20261213'/'traces.csv')
d=d[d.run.str.contains('223332')&d.time_us.between(-230,1000)]
fig,axes=plt.subplots(1,2,figsize=(10.8,3.65),layout='constrained')
for i,(ax,fr) in enumerate(zip(axes,[219360,220440])):
    v=d[d.drive_hz==fr]
    t=v.time_us.to_numpy()
    amp=v.voltage_peak_v.to_numpy()
    y=amp*np.hypot(v.i_khz_v,v.q_khz_v).to_numpy()
    err=amp*v.sem_khz_v.to_numpy()
    pred=amp*np.hypot(v.pred_i_khz_v,v.pred_q_khz_v).to_numpy()
    ax.axvspan(-230,0,facecolor='#e3e4e5',alpha=.75)
    ax.axvline(0,color='.35',lw=.8)
    ax.fill_between(t,np.maximum(0,y-err),y+err,color='#1c6d93',alpha=.16,lw=0)
    ax.plot(t,y,'o-',color='#1c6d93',ms=3,lw=1.5,label='Measured, 16 shots')
    ax.plot(t,pred,'--',color='#bb5111',lw=2,label='Prior FRA model')
    if i==0:
        ax.legend(frameon=False)
        ax.set_ylabel('Optical FM amplitude (kHz peak)')
    ax.set(xlabel='Time from drive switch-off (µs)',title=f'{fr/1000:g} kHz drive',xlim=(-230,1000),ylim=(0,355 if not i else 225))
    ax.grid(alpha=.16)
    ax.spines[['top','right']].set_visible(False)
    ax.text(-115,325 if not i else 203,'ON',color='.3',ha='center',fontsize=9)
    if i:
        k=np.argmax(y)
        print('measured peak',fr,t[k],y[k],err[k])
fig.savefig(HERE/'switch_off.png',dpi=145)
