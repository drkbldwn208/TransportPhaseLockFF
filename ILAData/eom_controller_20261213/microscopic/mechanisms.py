"""Which measured optical modes create the winding? Test by removing and damping them.

Run after wide/joint.py. The fitted coordinate p=s/(2*pi) is in kHz.
Each pair contributes G*f0*B/(p**2+B*p+f0**2) in MHz per preamp volt.
All phasors omit the common electrical delay unless stated otherwise.
"""
import numpy as np
import pandas as pd
from scipy.optimize import brentq
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from local_model import here, model, f0, B, G, G0, poles, zeros, terms, parameters, gains
from local_model import held, train, f_kHz, delay_s, response

out = here/'figures'
out.mkdir(exist_ok=True)
ink, teal, rust, blue, grey = '#1C3649','#007573','#B24919','#245F9A','#5E7383'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9.5,'axes.labelsize':9.5,
    'text.color':ink,'axes.labelcolor':ink,'axes.edgecolor':'#9CADB5',
    'axes.spines.right':False,'axes.spines.top':False,'axes.grid':True,
    'xtick.color':ink,'ytick.color':ink,'xtick.labelsize':8.8,'ytick.labelsize':8.8,
    'grid.alpha':.2,'axes.axisbelow':True,'axes.titleweight':'bold','axes.titlesize':10.1,
    'pdf.fonttype':42,'legend.frameon':False,'legend.fontsize':8.8})
def save(fig,name):
    fig.savefig(out/(name+'.pdf'),bbox_inches='tight',pad_inches=.045)
    fig.savefig(out/(name+'.png'),bbox_inches='tight',pad_inches=.045,dpi=148)
    plt.close(fig)

# Pole evidence and signed, individual static contributions.
modes = np.arange(1,7)
rows=[]
for j in range(6):
    keep = np.arange(6)!=j
    h,_,_=model.mechanical_fit(f_kHz,train.values,model.SEEDS[keep],delay_s)
    remaining = model.numerator_zeros(parameters[keep],np.r_[G0,G[keep]])
    rows.append([j+1,f0[j],B[j],poles[j].real,poles[j].imag,G[j],G[j]*B[j]/f0[j]/G0,
                 f0[j]/B[j],1000/(np.pi*B[j]),model.rms(h(held.index.values)-held.values),
                 max(r.real for r in remaining)])
pd.DataFrame(rows,columns=['mode','f0_kHz','width_kHz','p_real_kHz','p_imag_kHz','G_MHz_V',
    'static_fraction_of_prompt','Q','tau_us','held_rms_without_mode_refit_MHz_V',
    'rightmost_zero_without_mode_no_refit_kHz']).to_csv(here/'poles.csv',index=False)
fields = ['prompt']+[f'P{n}' for n in modes]
rows=[]
for z_id,z in enumerate([*zeros,1j*219.36,1j*220.44,1j*220.625]):
    a = np.r_[G0,terms(z)]
    if z_id < 6:
        assert abs(a.sum()) < 1e-8
    for name,val in zip(fields+['sum'],list(a)+[a.sum()]):
        rows.append([f'Z{z_id+1}' if z_id<6 else 'sine',z.real,z.imag,name,val.real,val.imag])
pd.DataFrame(rows,columns=['evaluation','real_kHz','imag_kHz','term','I_MHz_V','Q_MHz_V']).to_csv(
    here/'cancellations.csv',index=False)
print('Prompt MHz/V, full test RMS MHz/V',G0,model.rms(response(held.index.values)-held.values))
print('Estimated static contribution of six modes / prompt',np.sum(G*B/f0)/G0)

# A uniform drive couples to end displacement difference. A narrow beam
# centered at x=0 samples a signed local strain instead of its spatial mean.
fig,axs=plt.subplots(1,3,figsize=(7.6,1.88),layout='constrained',sharey=True)
x=np.linspace(-.5,.5,601)
for j,(ax,n) in enumerate(zip(axs,[1,3,5])):
    strain=np.cos(n*np.pi*x)*np.sin(n*np.pi/2)
    ax.fill_between(x,0,strain,where=strain>0,color=teal,alpha=.22)
    ax.fill_between(x,0,strain,where=strain<0,color=rust,alpha=.25)
    ax.axvspan(-.036,.036,color=blue,alpha=.2)
    ax.plot(x,strain,color=ink,lw=1.6)
    ax.axhline(0,color=grey,lw=.7)
    ax.set(xlim=(-.5,.5),ylim=(-1.12,1.12),xticks=[-.5,0,.5],yticks=[-1,0,1],
           xlabel='Position  x / L')
    ax.set_title('n = %d    %s center'%(n,'positive' if n!=3 else 'negative'))
    if not j: ax.set_ylabel('Relative strain')
save(fig,'rod')

fig,axs=plt.subplots(1,2,figsize=(7.7,2.55),layout='constrained')
colors=[teal]*3+[rust]*3
for ax,y,lab in zip(axs,[100*G*B/(f0*G0),G/G0],['Static shift / prompt (%)','Signed resonant weight / prompt']):
    ax.bar(modes,y,color=colors,width=.63)
    ax.axhline(0,color=ink,lw=.8)
    ax.set(xticks=modes,xticklabels=['P'+str(j) for j in modes],ylabel=lab)
    ax.grid(axis='x',visible=False)
    ax.set_ylim(min(y)*1.32,max(y)*1.32)
    for x0,y0 in zip(modes,y):
        ax.annotate(f'{y0:+.2f}',(x0,y0),xytext=(0,3 if y0>0 else -4),textcoords='offset points',
                    ha='center',va='bottom' if y0>0 else 'top',fontsize=8.1)
axs[0].set_title('Extrapolated static coupling')
axs[1].set_title('Amplification by the mode Q')
save(fig,'couplings')

# Locate all six zero pairs in the complex plane. Show only positive imaginary parts.
fig,ax=plt.subplots(figsize=(7.8,2.93),layout='constrained')
ax.axhspan(0,6,color='#fdf0e6')
ax.axhline(0,color=grey,lw=.9)
ax.scatter(poles.imag,poles.real,color=blue,s=57,lw=1.6,marker='x',label='Pole')
ax.scatter(zeros.imag,zeros.real,edgecolor=[rust if z.real>0 else teal for z in zeros],
           facecolor='none',lw=1.6,s=51,label='Transmission zero')
offset_p=[(-4,-18),(4,-32),(8,-17),(-14,-20),(0,-21),(12,-20)]
offset_z=[(-2,24),(10,12),(0,8),(30,-1),(15,11),(-8,21)]
for points,offset,sym in [(poles,offset_p,'P'),(zeros,offset_z,'Z')]:
    for i,(v,xy) in enumerate(zip(points,offset),1):
        color=blue if sym=='P' else rust if v.real>0 else teal
        ax.annotate(sym+str(i),(v.imag,v.real),xytext=xy,textcoords='offset points',
                    color=color,ha='center',fontsize=8.5,arrowprops=dict(arrowstyle='-',color=color,lw=.65))
ax.text(204,4.25,'Growing input',color=rust,fontsize=9)
ax.text(204,-6.6,'Decaying input',color=grey,fontsize=9)
ax.set(xlim=(203,242),ylim=(-8.05,6.5),xlabel='Oscillation frequency  Im(s) / 2π  (kHz)',
       ylabel='Growth rate  Re(s) / 2π  (kHz)')
ax.legend(loc='upper right')
save(fig,'rootmap')

# Damping is varied at constant electromechanical numerator, not constant peak.
def modified_zeros(alpha,selection):
    par,coeff = parameters.copy(),gains.copy()
    par[selection,1] *= alpha
    coeff[np.asarray(selection)+1] /= alpha
    return np.array(model.numerator_zeros(par,coeff))

def rightmost(alpha,selection):
    return max(modified_zeros(alpha,selection).real)

fig,(ax,bx)=plt.subplots(1,2,figsize=(7.75,2.58),layout='constrained')
damping=np.linspace(1,10,181)
curves={'width_multiplier':damping}
for sel,tag,color in [([3],'P4 only',blue),([2,4],'P3 and P5',rust),(list(range(6)),'All six',teal)]:
    y=np.array([rightmost(a,sel) for a in damping])
    curves[tag.replace(' ','_')+'_max_Re_kHz']=y
    bx.plot(damping,y,color=color,label=tag,lw=1.9)
    if min(y)<0:
        root=brentq(rightmost,1,10,args=(sel,))
        print(tag,'zero crosses at damping multiplier',root)
        bx.scatter(root,0,s=23,color=color)
pd.DataFrame(curves).to_csv(here/'damping.csv',index=False)
bx.set(ylabel='Rightmost Re(s) / 2π (kHz)',xlabel='Damping multiplier',xlim=(1,10),xticks=[1,3,5,7,9])
bx.axhline(0,color=ink,ls='--',lw=.8)
bx.legend(loc='lower left',ncol=1,fontsize=7.8)
bx.set_title('B   Increase mechanical damping',loc='left')
freq=np.linspace(198,244,1001)
for sel,tag,color in [([2],'P3 alone',grey),([2,4],'P3 and P5',rust),(list(range(6)),'All six',teal)]:
    h=G0+terms(1j*freq)[:,sel].sum(axis=1)
    ax.plot(freq,np.rad2deg(np.unwrap(np.angle(h))),label=tag,color=color,lw=1.65)
ax.set(ylabel='FM phase (degrees)',xlabel='Frequency (kHz)',xlim=(198,244),yticks=[0,-90,-180,-270,-360])
ax.legend(loc='lower left',fontsize=7.8)
ax.set_title('A   Keep the prompt response',loc='left')
save(fig,'interference')

pair=[2,4]
zpair=model.numerator_zeros(parameters[pair],np.r_[G0,G[pair]])
print('P3 + P5 exact zeros',zpair)
a,d=G[pair]*B[pair]/(2*G0)*np.array([1,-1])
delta=f0[4]-f0[2]
sigma=.5*np.sqrt(4*a*d-(delta-a-d)**2)
print('a, d, b, separation, center, splitting',a,d,B[pair].mean()/2,delta,(f0[pair].sum()+a-d)/2,sigma)
