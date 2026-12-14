"""Prepare projected figures directly from the recorded complex optical beat and sweep."""
from pathlib import Path
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from scipy import signal
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import NullLocator
from matplotlib.lines import Line2D

here = Path(__file__).resolve().parent
ink, blue, orange = '#152D41','#096797','#C4511D'
plt.rcParams.update({'font.family':'Liberation Sans','font.size':19,'axes.titlesize':24,
    'axes.labelsize':23,'xtick.labelsize':20,'ytick.labelsize':20,'axes.labelpad':8,
    'text.color':ink,'axes.edgecolor':ink,'axes.labelcolor':ink,'axes.titleweight':'bold',
    'xtick.color':ink,'ytick.color':ink,'axes.spines.right':False,'axes.spines.top':False,
    'axes.grid':True,'axes.axisbelow':True,'grid.color':'#DDE4EB','grid.linewidth':.9,
    'axes.linewidth':1.15,'pdf.fonttype':42,'savefig.dpi':210,'axes.titlepad':12})

def save(fig,filename):
    preview=Path('/tmp/meeting_sim1214')
    if preview.is_dir():
        fig.savefig(preview/(filename+'.png'),dpi=74)
    fig.savefig(here/(filename+'.png'))
    fig.savefig(here/(filename+'.pdf'))
    plt.close(fig)

def beat_spectrum():
    folder = Path.home()/'Downloads/laser_iq_records'
    runs=[]
    for file in sorted(folder.glob('*_ch0_D*_2026121[34]_*.npz')):
        with np.load(file) as data:
            meta=json.loads(str(data['metadata_json']))
            start=datetime.fromisoformat(meta['capture_start_utc']).astimezone(ZoneInfo('America/Los_Angeles'))
            if str(start.date())!='2026-12-13':
                continue
            z=data['i_adc_counts'].astype(float)+1j*data['q_adc_counts']
            fraction=abs(np.mean(z))**2/np.mean(abs(z)**2)
            runs.append([start.isoformat(),file.name,fraction])
    pd.DataFrame(runs,columns=['local_start','file','coherent_fraction']).to_csv(here/'captures.csv',index=False)
    start,name,fraction=max(runs,key=lambda r:r[-1])
    print('Highest carrier fraction',fraction,start,name)
    with np.load(folder/name) as data:
        fs_hz=float(data['sample_rate_hz'])
        z=data['i_adc_counts'].astype(float)+1j*data['q_adc_counts']
    nseg=round(fs_hz*0.003)
    # Hann ENBW = 1.5 / 3 ms = 500 Hz. Keep the coherent DC phasor.
    f, p = signal.welch(z,fs_hz,nperseg=nseg,window='hann',detrend=False,return_onesided=False,scaling='spectrum')
    assert np.argmax(p)==0 and abs(p.sum()/1.5/np.mean(abs(z)**2)-1)<.01
    offset_kHz=np.fft.fftshift(f)/1e3
    power_dBc=10*np.log10(np.fft.fftshift(p)/abs(z.mean())**2)
    ix=abs(offset_kHz)<=750
    pd.DataFrame(dict(offset_kHz=offset_kHz[ix],power_dBc_in_500Hz=power_dBc[ix])).to_csv(here/'spectrum.csv',index=False)
    fig,ax=plt.subplots(figsize=(11.8,6.4))
    fig.subplots_adjust(left=.12,right=.966,top=.88,bottom=.17)
    ax.plot(offset_kHz[ix],power_dBc[ix],lw=1.5,color=blue)
    ax.set(xlim=(-750,750),ylim=(-52,3),xticks=np.arange(-600,601,200),yticks=np.arange(-50,1,10),
           xlabel='Offset from carrier (kHz)',ylabel='Beat power (dBc)',title='Phase-locked beat spectrum')
    rbw_hz=1.5*fs_hz/nseg
    ax.text(.965, .902, f'RBW  {rbw_hz:.0f} Hz', ha='right', va='center',
            transform=ax.transAxes, fontsize=20, weight='bold', color=ink,
            bbox=dict(boxstyle='round,pad=.34',fc='#E4F2FA',ec='none'))
    save(fig,'beat_spectrum')

def bode(detail_only=False):
    path=here.parent/'eom_inverse_20261211/qc/frequency_quality.csv'
    raw=pd.read_csv(path)
    d=raw[(raw.n_valid>=3)&(raw.frequency_hz<=600000)]
    f=d.frequency_hz.values/1e3
    h=d.real_MHz_per_V.values+1j*d.imag_MHz_per_V.values
    good=abs(h)>2*d.sem_MHz_per_V.values
    # Omit phase where the mean response is comparable with its complex uncertainty.
    p=np.full(len(f),np.nan)
    p[good]=np.rad2deg(np.unwrap(np.angle(h[good])))
    dense=np.arange(195,245.001,.01)
    modes=pd.read_csv(here/'models.csv').query("model=='signed'")
    model=modes.prompt_MHz_V.iloc[0]+0j
    for row in modes.itertuples():
        c,b=row.f0_kHz,row.width_kHz
        model+=row.G_MHz_V*c*b/(c**2-dense**2+1j*b*dense)
    model*=np.exp(-2j*np.pi*dense*1e3*modes.delay_s.iloc[0])
    if detail_only:
        fig,axis=plt.subplots(2,1,figsize=(12,7.5),sharex=True,squeeze=False)
        fig.subplots_adjust(left=.14,right=.964,top=.84,bottom=.136,hspace=.11)
    else:
        fig,axis=plt.subplots(2,2,figsize=(14,8.0),sharex='col',sharey='row')
        fig.subplots_adjust(left=.12,right=.965,top=.84,bottom=.13,hspace=.11,wspace=.07)
        for a,y in zip(axis[:,0],[abs(h),p]):
            a.axvspan(195,245,color='#E4F2FA',lw=0)
            a.plot(f,y,color=blue,lw=1.6)
            a.set(xlim=(30,600),xticks=np.arange(100,601,100))
    axis[0,0].set_ylabel('Tuning (MHz/V)')
    axis[1,0].set_ylabel('Unwrapped phase (°)')
    for a in axis[0,:]:
        a.set_yscale('log')
        a.set_yticks([.1,.3,1,3,6],labels=['0.1','0.3','1','3','6'])
        a.yaxis.set_minor_locator(NullLocator())
        a.set_ylim(.038,8)
    for a in axis[1,:]:
        a.set(ylim=(-478,165),yticks=[-360,-180,0])
        a.set_xlabel('Drive frequency (kHz)')
        a.axhline(-360,lw=1.1,color='#869BA9',ls='--')
    if detail_only:
        axis[1,0].set(ylim=(-425,35),yticks=[-360,-270,-180,-90,0])
    for a,y,fit in zip(axis[:,-1], [abs(h),p], [abs(model),np.rad2deg(np.unwrap(np.angle(model)))]):
        a.plot(f,y,'.',color=blue,ms=7.0 if detail_only else 6.1,alpha=.80,mew=0)
        a.plot(dense,fit,color=orange,lw=2.2)
        a.set(xlim=(195,245),xticks=np.arange(200,241,10))
    fig.suptitle('EOM and custom amplifier',fontsize=27,weight='bold',y=.972)
    handles=[Line2D([],[],color=blue,marker='o',ms=8,linestyle='none',label='Measured'),
             Line2D([],[],color=orange,lw=2.7,label='Mechanical model')]
    fig.legend(handles=handles,ncol=2,loc='upper center',bbox_to_anchor=(.5,.93),
               frameon=False,fontsize=18,handlelength=1.8,handletextpad=.5,columnspacing=1.6,borderaxespad=.25)
    save(fig,'eom_detail' if detail_only else 'eom_bode')

if __name__=='__main__':
    beat_spectrum()
    bode()
    bode(True)
