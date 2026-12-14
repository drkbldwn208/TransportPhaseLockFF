"""Test the depth of the cancellation in the archived custom amplifier sweep."""
import numpy as np
import pandas as pd
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
data=here.parents[1]
sys.path.insert(0,str(data/'eom_controller_20261213/microscopic'))
import local_model as M
from scipy.optimize import least_squares

observed=M.model.averages(M.records)
f=M.train.index.values
x=np.linspace(219.9,221.1,12001)
h=M.train.values
p,z,empirical,bkg=M.model.fit(f,h,M.model.SEEDS)
def estimate(func, title):
    pred=func(x)
    k=np.argmin(abs(pred))
    test=M.held
    small=test.loc[220:221.25]
    hold=secondary.loc[220:221.25]
    print(title,'minimum',np.round([x[k],abs(pred[k])],5),'at220.625', func(np.array([220.625]))[0].round(4),'errors full,small,Dec13',np.round([M.model.rms(y.values-func(y.index.values)) for y in (test,small,hold)],4))
def raw(path):
    d=pd.read_csv(path)
    d=d[d.valid&d['flags'].fillna('').eq('')].copy()
    d['h']=(d.fm_real_hz_per_v+1j*d.fm_imag_hz_per_v)/1e6
    d['f']=d.frequency_hz.round()/1e3
    return d
raw13=raw(next((data/'eom_electrodes_20261213/raw').glob('custom_150V*.csv')))
secondary=M.model.averages(raw13)
joint=pd.read_csv(data/'eom_controller_20261213/microscopic/wide/joint_poles.csv')
def combined(khz):
    c,b,g=joint.f0_kHz.values, joint.width_kHz.values,joint.G_MHz_V.values
    f=khz[:,None]
    return np.exp(-2j*np.pi*khz*239.61e-6)*(1.03271+np.sum(g*c*b/(c*c-f*f+1j*b*f),axis=1))
print('f   measured abs  SEM   real    imag   model   emp   Dec13')
for a,v in observed.loc[220:221.25].items():
    u=M.records[M.records.f==a].h.values
    print(a,np.round([abs(v),np.std(u,ddof=1)/2,v.real,v.imag,abs(M.response([a])[0]),abs(empirical([a])[0]),abs(secondary.get(a,np.nan))],3))
print('220.625 values',M.records[M.records.f==220.625].h.values)
print('modal sum at 220.625 kHz',M.G0,M.terms(1j*220.625))
estimate(M.response,'six real')
estimate(combined,'ten real')
estimate(empirical,'six complex')
print('dec13',secondary.loc[220:221.25].round(3))
def relax(kind):
    """For each physical hypothesis change one assumption, refitting repeats 1-3 only."""
    weights=np.sqrt(np.clip(np.gradient(f)/np.median(np.diff(f)),.25,4))
    if kind=='relative':
        weights/=np.maximum(abs(h),.3)
    def response(q,w):
        a=w[:6]; b=w[6:12]; g=w[13:19].astype(complex)
        if kind=='P4': g[3]*=np.exp(1j*w[19])
        if kind=='P5': g[4]*=np.exp(1j*w[19])
        if kind=='late': g[3:]*=np.exp(1j*w[19])
        if kind=='prompt': g*=np.exp(1j*w[19])
        if kind=='slope': g*=np.exp(1j*w[19]*(a-220)/10)
        lag=M.delay_s*1e9 if kind!='delay' else w[19]
        H=w[12]+0j
        if kind=='background': H+=w[19]*(q-220)/10
        H+=np.sum(g*a*b/(a*a-q[:,None]**2+1j*q[:,None]*b),axis=1)
        if kind=='common': H*=np.exp(1j*w[19])
        return np.exp(-2j*np.pi*q*lag*1e-6)*H
    def resid(w):
        r=weights*(response(f,w)-h)
        return np.r_[r.real,r.imag]
    w=np.r_[M.f0,M.B,M.gains]
    if kind!='relative':
        w=np.r_[w,185 if kind=='delay' else 0.]
    fit=least_squares(resid,w)
    print('added',round(fit.x[-1],4),end=' ')
    assert np.all(fit.x[6:12]>0)
    return lambda q:response(q,fit.x)
for kind in ('common','P4','P5','prompt','delay','background','late','slope','relative'):
    estimate(relax(kind),kind)

# Show the complex mean at each point. The SEM is a radius in the complex
# plane, so error bars on magnitude would be misleading near zero.
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'Liberation Sans','font.size':17,'axes.labelsize':19,
     'axes.spines.top':False,'axes.spines.right':False,'axes.axisbelow':True,'pdf.fonttype':42})
fig,ax=plt.subplots(figsize=(10.7,5.8))
fig.subplots_adjust(left=.117,right=.968,bottom=.17,top=.755)
q=np.linspace(219.87,221.53,1001)
ax.plot(q,abs(M.response(q)),lw=3,color='#be531e',label='Mechanical fit')
ax.plot(q,abs(empirical(q)),lw=3,color='#0B7291',label='Earlier empirical fit')
for label,trace,col,m in [('Dec 11',observed,'#122D45','o'),('Dec 13',secondary,'#087B61','D')]:
    visible=trace.loc[219.875:221.5]
    ax.scatter(visible.index,abs(visible),color=col,s=58,marker=m,edgecolor='white',lw=.8,zorder=4,label=label)
ax.grid(color='#E0E6EF')
ax.set(xlim=(219.93,221.35),ylim=(0,.53),xticks=[220,220.25,220.50,220.75,221,221.25],
       xlabel='Drive frequency (kHz)',ylabel='Tuning magnitude (MHz/V)')
ax.legend(loc='lower center',ncol=4,frameon=False,bbox_to_anchor=(.5,1.01),handlelength=1.5,handletextpad=.5,columnspacing=1.25)
fig.suptitle('The mechanical fit misses part of the cancellation',fontsize=23,weight='bold',color='#122D45',y=.967)
for suffix in ('.pdf','.png'):
    fig.savefig(here/('optical_minimum'+suffix),dpi=185)
fig.savefig('/tmp/meeting_sim1214/optical_minimum.png',dpi=80)
for label,trace in [('Dec 11',observed),('Dec 13',secondary)]:
    band=trace.loc[220.25:221.125]
    print(label,'band mean complex discrepancy',np.mean(M.response(band.index.values)-band.values),np.mean(empirical(band.index.values)-band.values))
print('RHP zero',z)
