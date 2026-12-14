"""Compare the fields reflected by two single-mode cavities of equal loaded linewidth."""
import numpy as np
from meeting import plt, save, blue, orange, ink

# beta = input coupling rate divided by all other loss rates combined.
# Normalize field to steady incident amplitude and time to the field decay time.
def reflection(beta, detuning_halfwidths):
    return 1 - 2*beta/(1 + beta)/(1 + 1j*detuning_halfwidths)

def plot():
    angle = np.linspace(-np.pi, np.pi, 1001)
    detuning = np.tan(angle/2)
    time = np.linspace(0, 4, 401)
    fig, (a,b) = plt.subplots(1,2,figsize=(13.8,7.15),gridspec_kw={'width_ratios':[1.17,1]})
    fig.subplots_adjust(left=.102,right=.97,bottom=.16,top=.747,wspace=.245)
    fig.suptitle('Cavity reflection with identical magnitude spectra',y=.975,fontsize=26,weight='bold')
    a.axvspan(-1,0,color='#E4F2FA',lw=0,zorder=-2)
    a.axvline(0,color=ink,lw=1.3)
    a.plot([-1,0],[1/3,1/3],color=ink,lw=3)
    a.text(.18,1.396,'Drive off',fontsize=16,weight='bold')
    b.axhline(0,lw=1.15,color='#8095A6')
    b.axvline(0,lw=1.15,color='#8095A6')
    for beta, color, name in [(.5,blue,'Undercoupled   β = 0.5'), (2,orange,'Overcoupled   β = 2')]:
        h = reflection(beta, detuning)
        # Only the stored leakage field survives immediately after fast switch-off.
        emitted = 2*beta/(1 + beta)
        a.plot(time,emitted*np.exp(-time),lw=3.4,color=color,label=name)
        a.plot([0,0],[1/3,emitted],lw=1.7,ls=':',color=color)
        a.scatter(0,emitted,s=95,fc=color,ec='white',zorder=4)
        b.plot(h.real,h.imag,color=color,lw=3.1)
        b.scatter(1-emitted,0,s=95,fc=color,ec='white',zorder=4)
        j=695
        b.annotate('',(h[j+10].real,h[j+10].imag),(h[j-10].real,h[j-10].imag),
                   arrowprops=dict(arrowstyle='-|>',mutation_scale=21,color=color,lw=2))
        winding = int(round(np.sum(np.angle(h[1:]/h[:-1]))/(2*np.pi)))
        assert winding == (-1 if beta > 1 else 0)
    np.testing.assert_allclose(abs(reflection(.5,detuning)),abs(reflection(2,detuning)))
    a.set(title='Switch off on resonance',xlim=(-1,4),ylim=(0,1.5),xticks=[-1,0,1,2,3,4],
          xlabel='Time in field lifetimes',ylabel='Reflected field magnitude')
    a.set_yticks(np.arange(5)/3,['0','1/3','2/3','1','4/3'])
    b.set(title='Sweep across resonance',xlim=(-.5,1.12),ylim=(-.82,.82),
          xlabel='Real reflection coefficient',ylabel='Imaginary part',xticks=[-.4,0,.4,.8],yticks=[-.8,-.4,0,.4,.8])
    b.set_aspect('equal',adjustable='box')
    b.scatter(0,0,marker='x',s=115,lw=3,color=ink,zorder=5)
    b.text(.048,-.13,'Origin',fontsize=17,color=ink,ha='left')
    fig.legend(*a.get_legend_handles_labels(),loc='upper center',bbox_to_anchor=(.5,.914),
               ncol=2,frameon=False,fontsize=19)
    save(fig,'cavity_analogy')

if __name__=='__main__':
    plot()
