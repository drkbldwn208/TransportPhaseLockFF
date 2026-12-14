"""Reproduce the detuned-burst, forward-sweep, and sign tests in the EOM note."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

base = Path(__file__).resolve().parent
data = base.parents[1]
out = base / 'figures'
out.mkdir(exist_ok=True)
fra = data / 'eom_inverse_20261211'
electrodes = data / 'eom_electrodes_20261213'
ring = data / 'eom_ringdown_20261213'
modes_path = fra / 'noise_optimized'
sys.path.insert(0, str(modes_path))
import test_mechanical_model as physical

ink, blue, orange, green, gray = '#1C3649','#226492','#B74B14','#006F71','#6D7185'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9.5,'axes.labelsize':9.5,
                     'text.color':ink,'axes.labelcolor':ink,'axes.edgecolor':'#A0AEB7',
                     'axes.spines.right':False,'axes.spines.top':False,
                     'xtick.color':ink,'ytick.color':ink,'xtick.labelsize':9,
                     'ytick.labelsize':9,'axes.grid':True,'grid.alpha':.18,'axes.axisbelow':True,
                     'axes.titleweight':'bold','axes.titlesize':10.5,'pdf.fonttype':42,
                     'legend.frameon':False,'legend.fontsize':8.6,'legend.loc':'upper right'})
def save(fig, key):
    fig.savefig(out/(key+'.pdf'),bbox_inches='tight',pad_inches=.04)
    plt.close(fig)

# Positive drive cosine is the phase origin. Use the same late-time reference
# for the optical FM phasors in the driven and freely decaying segments.
traces = pd.read_csv(ring/'traces.csv')
traces = traces[traces.run.str.contains('223332')]
def burst(drive_hz, start_us, end_us):
    return traces[(traces.drive_hz==drive_hz) & traces.time_us.between(start_us,end_us)]
def field(d,tag=''):
    return (d[tag+'i_khz_v'].to_numpy()+1j*d[tag+'q_khz_v'].to_numpy())*d.voltage_peak_v.to_numpy()

fig,axs=plt.subplots(1,2,figsize=(7.45,2.72),layout='constrained')
for i,(ax,f) in enumerate(zip(axs,[219360,220440])):
    d=burst(f,-200,825)
    t=d.time_us.to_numpy()
    amp=abs(field(d))
    err=(d.sem_khz_v*d.voltage_peak_v).to_numpy()
    ax.axvspan(-200,0,color='#E8EDF1',lw=0)
    ax.axvline(0,color=ink,lw=.8)
    ax.fill_between(t,np.maximum(amp-err,0),amp+err,color=blue,alpha=.14,lw=0)
    ax.plot(t,amp,'o-',color=blue,ms=2.7,lw=1.2,label='16-shot mean')
    ax.plot(t,abs(field(d,'pred_')),ls='--',lw=1.6,c=orange,label='Sweep prediction')
    ax.set(title=f'{f/1000:.2f} kHz drive',xlim=(-200,825),xticks=[-200,0,200,400,600,800],
           ylim=(0,355 if not i else 220),xlabel='Time from switch-off (µs)')
    if i==0:
        ax.set_ylabel('Optical FM (kHz peak)')
        ax.legend(handlelength=2)
    else:
        ax.annotate('180 kHz',xy=(64,180),xytext=(265,196),fontsize=9.5,
                    color=ink,arrowprops=dict(arrowstyle='->',color=ink,lw=.8))
save(fig,'burst')

# Fit repeats 1–3 only. Report sensitivity to the assumed smooth delay.
d=physical.read_records()
d=d[d.f.between(192,251)]
train=physical.averages(d[d['repeat']<=3])
test=physical.averages(d[d['repeat']==4])
observed=physical.averages(d)
rows=[]
for ns in (145,225,185):
    H,pars,gain=physical.mechanical_fit(train.index.to_numpy(),train.values,physical.SEEDS,ns*1e-9)
    zeros=physical.numerator_zeros(pars,gain)
    z,=[z for z in zeros if z.real>0]
    e=physical.rms(H(test.index.to_numpy())-test.to_numpy())
    rows.append([ns,z.real,z.imag,e])
    print('delay ns, RHP zero (kHz), check rms MHz/V',ns,z,e)
assert len(train)==len(test)==377 and abs(z-(4.42914+219.28061j))<1e-4
pd.DataFrame(sorted(rows),columns=['assumed_delay_ns','zero_real_kHz','zero_imag_kHz','repeat4_rms_MHz_V']).to_csv(base/'delay_check.csv', index=False)
f=np.linspace(195,245,2001)
h=H(f)
s=1j*f
mirror=h*(s+z)*(s+z.conjugate())/((s-z)*(s-z.conjugate()))
assert np.max(abs(abs(mirror)-abs(h)))<1e-8
def angle(x):
    return np.unwrap(np.angle(x))*180/np.pi
fig,axs=plt.subplots(2,1,figsize=(7.4,4.1),sharex=True,layout='constrained')
o=observed[observed.index<=245]
for ax in axs:
    ax.axvspan(219.8,221.05,color='#EFEBDF',lw=0)
    ax.set_xlim(195,245)
    ax.set_xticks(np.arange(195,246,5))
axs[0].plot(o.index,abs(o),'.',ms=3.5,alpha=.76,c=blue,label='Sweep, four repeats')
axs[0].plot(f,abs(h),c=orange,lw=1.7,label='Signed model')
axs[0].set(ylabel='FM gain (MHz/V)',ylim=(0,4.65))
axs[0].legend()
axs[1].plot(o.index,angle(o),'.',ms=3.5,alpha=.76,c=blue)
axs[1].plot(f,angle(h),c=orange,lw=1.6)
offset=360*round((angle(h)[0]-angle(mirror)[0])/360)
axs[1].plot(f,angle(mirror)+offset,c=green,lw=1.2,ls='--',label='Reflected zero, same magnitude')
axs[1].set(ylabel='Unwrapped phase (deg)',xlabel='Drive frequency (kHz)',yticks=[-360,-270,-180,-90,0,90],ylim=(-440,132))
axs[1].legend(loc='lower left')
print('phase span',angle(o).min(),angle(o).max(),angle(h).min(),angle(h).max(),(angle(mirror)+offset).min(),(angle(mirror)+offset).max())
save(fig,'sweep')

def get_response(path,glob):
    d=pd.read_csv(next(path.glob(glob)))
    d=d[d.valid&d['flags'].fillna('').eq('')].copy()
    d['f']=d.frequency_hz.round()/1000
    d['h']=(d.fm_real_hz_per_v+1j*d.fm_imag_hz_per_v)/1e6
    return physical.averages(d)
custom=get_response(electrodes/'raw','custom_150V*.csv')
direct=get_response(electrodes/'raw','custom_15V*204314*.csv')
sirah=get_response(electrodes/'sirah','*213656*.csv')
fig,axs=plt.subplots(2,1,figsize=(7.4,3.6),sharex=True,layout='constrained')
for j,(s,col,label) in enumerate([(custom,ink,'Custom, ±150 V'),(direct,orange,'Direct, ±15 V'),(sirah,green,'Sirah, X-box 50.6')]):
    ratio=(s/custom).loc[205:215]
    print(label,np.median(abs(ratio)),np.median(np.angle(-ratio,deg=True)),angle(s)[-1]-angle(s)[0])
    axs[0].plot(s.index,abs(s)/np.median(abs(ratio)),'.-',lw=1.25,ms=3.3,c=col,label=label)
    ph=angle(s)
    axs[1].plot(s.index,ph-ph[0],'.-',lw=1.25,ms=3.3,c=col)
axs[0].set_ylabel('Scaled FM (MHz/V)')
axs[0].legend(ncol=1,loc='upper left',handlelength=1.2,borderaxespad=.15,labelspacing=.13,fontsize=8)
axs[1].set(ylabel='Phase change (deg)',xlabel='Drive frequency (kHz)',xlim=(195,235),yticks=[0,-90,-180,-270,-360])
save(fig,'electrodes')

# Match the two models to the same driven complex response, independently per tone.
fig,axs=plt.subplots(2,2,figsize=(7.4,3.50),sharex=True,layout='constrained')
for i,f in enumerate([219360,220440]):
    d=burst(f,-700,850)
    t=d.time_us.to_numpy()
    u=(t>=-650)&(t<=-50)
    y=field(d)
    for j,(name,part) in enumerate([('I',np.real),('Q',np.imag)]):
        ax=axs[j,i]
        ax.axvspan(-100,0,color='#E8EDF1',lw=0)
        ax.axhline(0,color='#344A55',alpha=.45,lw=.7)
        ax.axvline(0,color='#344A55',lw=.8)
        ax.plot(t,part(y),'.-',c=blue,lw=1.1,ms=3.7,label='Measured')
        for key,col,ls,label in [('pred_',orange,'-','Signed model'),('mirror_',green,'--','Reflected zero')]:
            x=field(d,key)
            x*=np.mean(y[u])/np.mean(x[u])
            ax.plot(t,part(x),color=col,lw=1.4,ls=ls,label=label)
        ax.set(xlim=(-100,805),xticks=[0,200,400,600,800])
        if j==0: ax.set_title(f'{f/1000:.2f} kHz burst')
        if j==1: ax.set_xlabel('Time from switch-off (µs)')
        if i==0: ax.set_ylabel(f'{name} (kHz peak)')
        if i==1 and j==0: ax.legend(fontsize=8,handlelength=1.7,borderaxespad=.1,labelspacing=.1)
save(fig,'quadratures')
