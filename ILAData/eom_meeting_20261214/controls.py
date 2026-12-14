"""Show the actual 195–245 kHz sweep and mechanism in the complex plane.
Every ray angle is the lag or lead of optical frequency relative to voltage.
"""
from meeting import here, plt, save, blue, orange, ink, Line2D
import numpy as np
import pandas as pd

fig,axes=plt.subplots(1,2,figsize=(13,6.75),sharey=True)
fig.subplots_adjust(left=.123,right=.973,bottom=.16,top=.79,wspace=.07)
modes=pd.read_csv(here/'models.csv').query('model=="signed"')
f=np.linspace(195,245,5001)
for ax,factor,title in zip(axes,[1,.35],['Fitted couplings','Weaker couplings']):
    h=modes.prompt_MHz_V.iloc[0]+0j
    for r in modes.itertuples():
        c,b=r.f0_kHz,r.width_kHz
        h+=factor*r.G_MHz_V*c*b/(c*c-f*f+1j*b*f)
    h*=np.exp(-2j*np.pi*1e3*f*modes.delay_s.iloc[0])
    ax.set_aspect('equal',adjustable='box')
    ax.axhline(0,lw=1.15,color='#97A6B5')
    ax.axvline(0,lw=1.15,color='#97A6B5')
    ax.plot(h.real,h.imag,lw=2.4,color=blue)
    for freq in [206.1,213.9,222.8,226.65]:
        k=np.searchsorted(f,freq)
        xy=np.array([h[k].real,h[k].imag])
        v=h[k+1]-h[k-1]
        u=.12*np.array([v.real,v.imag])/abs(v)
        ax.annotate('',xy+u,xy-u,arrowprops=dict(arrowstyle='-|>',lw=2,mutation_scale=20,color=blue,shrinkA=0,shrinkB=0))
    ax.plot(0,0,marker='o',ms=12,mec='white',mew=1.7,color=orange,zorder=4)
    ax.set(xlim=(-3.75,4.25),ylim=(-4.08,3.92),xticks=[-3,0,3],yticks=[-3,0,3],
           xlabel='In-phase response (MHz/V)')
    ax.set_title(title)
axes[0].set_ylabel('Quadrature response (MHz/V)')
fig.suptitle('How the response turns around zero',fontsize=26,weight='bold',y=.973)
save(fig,'complex_plane')
