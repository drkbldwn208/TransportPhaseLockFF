"""Plot the driven suppression and coherent optical FM that survives gate-off."""
import numpy as np
import pandas as pd
from meeting import here, plt, save, ink, blue, orange, Line2D
from matplotlib.ticker import PercentFormatter

data=pd.read_csv(here/'ringdown.csv')
def trace(hz):
    return data[data.drive_hz==hz].sort_values('time_us').reset_index(drop=True)

def style_gate(ax,left):
    ax.axvspan(left,0,color='#E4F2FA',lw=0,zorder=-2)
    ax.axvline(0,lw=1.7,color=ink,zorder=1)
    ax.spines[['bottom','left']].set_color('#8095A6')

def plot_optical(ax,d,mirror=False):
    t=d.time_us.to_numpy()
    y=d.optical_kHz.to_numpy()
    sem=d.complex_sem_kHz.to_numpy()
    band=ax.fill_between(t,np.maximum(0,y-sem),y+sem,color=blue,alpha=.13,lw=0)
    if mirror:
        alt,=ax.plot(t,d.reflected_kHz,color='#746183',ls=(0,(4,2)),lw=2.55,
                     label='Same gain, no winding')
    mod,=ax.plot(t,d.ten_mode_kHz,color=orange,lw=2.8,label='Sweep prediction',zorder=3)
    points,=ax.plot(t,y,ls='none',marker='o',mec='white',mew=.8,ms=8.6,
                    color=blue,label='Measured',zorder=4)
    return [points,mod,alt] if mirror else [points,mod]

def main_plot():
    d=trace(220440)
    on=d[d.time_us.between(-650,-50)]
    driven=abs(np.mean(on.I_kHz+1j*on.Q_kHz))
    peak=d[d.time_us.between(0,600)].sort_values('optical_kHz').iloc[-1]
    d=d[d.time_us.between(-235,645)]
    assert (d.n==16).all()
    fig,(a,b)=plt.subplots(2,1,figsize=(12.2,7.35),sharex=True,height_ratios=[1,4.1])
    fig.subplots_adjust(left=.133,right=.965,top=.856,bottom=.142,hspace=.085)
    fig.suptitle('EOM ringdown at 220.44 kHz',fontsize=27,weight='bold',y=.974)
    for ax in (a,b):
        style_gate(ax,-210)
    a.plot(d.time_us,d.relative_drive,drawstyle='steps-mid',color=ink,lw=2.6)
    a.set(ylim=(-.16,1.22),yticks=[0,1],ylabel='Drive')
    a.yaxis.set_major_formatter(PercentFormatter(xmax=1,decimals=0))
    a.tick_params(bottom=False,labelsize=17)
    a.spines['bottom'].set_visible(False)
    a.text(18,.73,'Drive off',va='center',weight='bold',fontsize=19)
    handles=plot_optical(b,d)
    b.set(xlim=(-210,610),ylim=(0,215),xticks=np.arange(-200,601,100),
          yticks=[0,50,100,150,200],ylabel='Optical FM (kHz peak)',
          xlabel='Time from switch-off (µs)')
    b.legend(handles=handles,loc='upper right',frameon=False,fontsize=19,
             handlelength=1.6,handletextpad=.45,borderaxespad=.42)
    b.hlines(driven,-210,-3,color=blue,lw=1.5,linestyle='--')
    b.text(-106,78,f'{driven:.0f} kHz',color=ink,fontsize=20,weight='bold',ha='center')
    b.text(-106,59,'driven mean',fontsize=16,ha='center')
    b.annotate(f'{peak.optical_kHz:.0f} kHz at {peak.time_us:.0f} µs',
               xy=(peak.time_us,peak.optical_kHz),xytext=(181,184),
               fontsize=19.5,weight='bold',va='center',
               arrowprops=dict(arrowstyle='->',lw=1.8,color=ink,shrinkB=6))
    save(fig,'eom_ringdown')

def comparison():
    fig,axes=plt.subplots(1,2,figsize=(14.5,6.8),sharex=True)
    fig.subplots_adjust(left=.105,right=.973,top=.73,bottom=.165,wspace=.19)
    for a,f,top in zip(axes,(219360,220440),(385,253)):
        d=trace(f)
        d=d[d.time_us.between(-148,675)]
        style_gate(a,-125)
        handles=plot_optical(a,d,True)
        a.set(xlim=(-125,650),ylim=(0,top),xticks=[0,200,400,600],
              xlabel='Time from switch-off (µs)',title=f'{f/1000:.2f} kHz drive')
    axes[0].set_ylabel('Optical FM (kHz peak)')
    fig.suptitle('Which phase response predicts the ringdown?',y=.975,fontsize=26,weight='bold')
    fig.legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,.913),
               ncol=3,handlelength=1.6,handletextpad=.45,columnspacing=1.6,
               frameon=False,fontsize=18)
    save(fig,'ringdown_phase_test')

if __name__=='__main__':
    main_plot()
    comparison()
