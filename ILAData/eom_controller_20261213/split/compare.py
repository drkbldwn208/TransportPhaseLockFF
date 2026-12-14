"""Quantify the upper-band benefit and trade for two distinct fast electrode models."""
from explore_fast import HERE, prior, design, build_sections, EXTRA, measured_plants, response, proxy, delay_s, basis
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from validate import gain_cap

modes=build_sections(design()[0],EXTRA)[:3]
f,plant=measured_plants()['Dec 11 fitted grid']
lf=.79*plant*response(f,*modes)
psd=pd.read_csv(prior.parent/'eom_inverse_20261211/noise_optimized/measured_phase_psd.csv')
df=psd.frequency_hz.iloc[1]-psd.frequency_hz.iloc[0]
f_psd=psd.frequency_hz.to_numpy()
rows=[]
voltage=[]
fig,(ax,bx)=plt.subplots(2,1,figsize=(10.6,6.2),layout='constrained',sharex=True,height_ratios=[1,1.55])
def save(name,loop):
    for lo,hi in [(30,580),(50,300),(205,230),(250,300),(300,380),(380,580),(250,580),(300,580)]:
        sel=(f_psd>=lo*1000)&(f_psd<hi*1000)
        L=np.interp(f_psd[sel],f,loop)
        rms=[np.sqrt(np.sum(psd[key].to_numpy()[sel]*df/abs(1+L)**2)) for key in ['slow_train','slow_holdout']]
        rows.append([name,lo,hi,*rms])
    cap,k=gain_cap(f,loop,20e-9)
    print(name,'common gain cap',round(cap,3),'critical kHz',k/1000)
save('intermediate only',lf)
bx.plot(f/1e3,20*np.log10(abs(1+lf)),color='#666666',label='Intermediate only, FLI 9 at 0.79 V/V',lw=1.1)
for name,pre,col in [('Upper-band shaping','','#8b3e1f'),('Lower peaking','mild_','#18618c')]:
    c=np.loadtxt(HERE/(pre+'hypothetical_fast_weights.csv'))
    h=basis(f)@c
    ax.plot(f/1e3,abs(h),c=col,label=name)
    for tag,H,s in zip(['shared modes','flat response'],proxy(f),['-','--']):
        fast=h*.18*np.exp(-2j*np.pi*f*delay_s)*H/(1j*f)
        total=lf+fast
        save(name+' '+tag,total)
        use=(f_psd>=30e3)&(f_psd<=580e3)
        voltage_per_rad=np.interp(f_psd[use],f,.18*abs(h)/abs(1+total))
        drive_rms = [np.sqrt(np.sum(psd[key].to_numpy()[use]*voltage_per_rad**2*df))
                     for key in ['slow_train','slow_holdout']]
        voltage.append([name,tag,np.max(abs(h)),*drive_rms])
        bx.plot(f/1e3,20*np.log10(abs(1+total)),c=col,ls=s,label=name+', '+tag,lw=1.35)
        ok=(f>=205e3)&(f<=230e3); print('stopband max L',max(abs(total[ok])))
for a in [ax,bx]:
    a.axvspan(205,230,color='0.6',alpha=.2,lw=0)
    a.spines[['top','right']].set_visible(False)
    a.grid(alpha=.2)
    a.legend(loc='upper right',fontsize=8,ncol=1)
    a.set_xlim(190,580)
    a.axhline(0,c='0.3',lw=.75)
ax.set_ylabel('Fast electronics gain (V/V)')
ax.set_title('Conditional two-output design · assumes 220 ns RP delay and flat post-amplifier gain')
bx.set(xlabel='Fourier frequency (kHz)',ylabel='Predicted rejection (dB)\nPositive means quieter',ylim=(-4.9,8.5))
fig.savefig(HERE/'conditional_fast.png',dpi=165)
table=pd.DataFrame(rows,columns=['design','low_kHz','high_kHz','train_rad','holdout_rad'])
table.to_csv(HERE/'band_noise.csv',index=False)
print(table.query('low_kHz >=250').round(4).to_string(index=False))

pd.DataFrame(voltage,columns=['controller','assumption','peak_gain_V_V','train_electrode_Vrms','holdout_electrode_Vrms']).to_csv(HERE/'drive_headroom.csv',index=False)
