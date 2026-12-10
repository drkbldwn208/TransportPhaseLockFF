"""Locate measured FPGA update edges and quantify mixer behavior and FALC gain."""
import csv
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt
from scipy.ndimage import maximum_filter1d
from scipy.optimize import least_squares
from scipy.signal import butter, lfilter, sosfiltfilt

out=Path(__file__).resolve().parent
source=Path('/media/levlabcukomen/USB321FD')
period_us=1e6/240000
record_numbers=(25,27,28)
def read(run,ch):
    path=source / f'ALL{run:04d}' / f'F{run:04d}CH{ch}.CSV'
    return np.loadtxt(path,delimiter=',',usecols=(3,4),unpack=True)

def save(name,rows):
    with (out/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

def grid_phase(t,u):
    # Least squares staircase with an independent constant for each hold.
    origins=np.arange(0,period_us,0.01)
    errors=[]
    for origin in origins:
        bin_n=np.floor((t-origin)/period_us).astype(int)
        bin_n-=bin_n.min()
        levels=np.bincount(bin_n,weights=u)/np.bincount(bin_n)
        errors.append(np.sum((u-levels[bin_n])**2))
    return origins[np.argmin(errors)]

def fit_shelf(t,vin,vout):
    dt=t[1]-t[0]
    alpha=np.exp(-2*np.pi*3000*dt*1e-6)
    def prediction(par):
        k,delay,initial,offset=par
        x=np.interp(t-delay,t,vin)
        low=lfilter([1-alpha],[1,-alpha],x)
        return k*(x+(37/3-1)*low)+initial*np.exp(-2*np.pi*3000*t*1e-6)+offset
    fit=least_squares(lambda p:(prediction(p)-vout)[100:-30],
                      [1.2,0.13,-0.1,0],bounds=([.2,0,-5,-5],[4.,1,5,5]),
                      loss='soft_l1',f_scale=.02)
    return fit.x,prediction(fit.x)

for ch in (1,3,4):
    assert np.array_equal(read(25,ch),read(26,ch))
fig,ax=plt.subplots(3,3,figsize=(12.3,6.3),sharex=True,sharey='row',layout='constrained')
scope_metrics=[]
quiet_rows=[]
step_rows=[]
for col,n in enumerate(record_numbers):
    ts,u=read(n,1)
    t=(ts-ts[0])*1e6
    v=read(n,3)[1]
    mon=read(n,4)[1]
    dt=t[1]-t[0]
    origin=grid_phase(t,u)
    coords=((t-origin)/period_us)%1.
    valid=(t>=.82)&(t<=t[-1]-.82)
    edge=valid & (np.minimum(coords,1-coords)<=.125)
    middle=valid & (abs(coords-.5)<=.125)
    for center_v in (0.,-.02,.02):
        for threshold_v in (.02,.04,.06):
            for window_us in (0,.8,1.6):
                count=2*round(.5*window_us/dt)+1
                quiet=maximum_filter1d(abs(v-center_v),size=count)<=threshold_v+1e-9
                quiet_rows.append(dict(record=n,center_v=center_v,threshold_v=threshold_v,
                           window_us=window_us,edge_exposure_us=edge.sum()*dt,
                           mid_exposure_us=middle.sum()*dt,
                           edge_fraction=quiet[edge].mean(),mid_fraction=quiet[middle].mean()))
    fit,pred=fit_shelf(t,v,mon)
    labels=np.arange(origin,t[-1],period_us)
    for time in labels:
        if time<t[0]+.55 or time>t[-1]-.55: continue
        def med(signal,a,b):
            return np.median(signal[(t>=time+a)&(t<time+b)])
        step=med(u,.1,.55)-med(u,-.55,-.1)
        def corners(a,b):
            if time+a<0 or time+b>t[-1]: return np.nan,np.nan
            w=(t>=time+a)&(t<time+b)
            return np.mean(abs(v[w])),np.ptp(v[w])
        pre,pre_span=corners(-2.,-.5)
        post,post_span=corners(.5,2.)
        step_rows.append(dict(record=n,time_from_record_start_us=time,step_mV=step*1e3,
                              pre_half_to_two_us_mean_abs_IF_mV=pre*1e3,
                              post_half_to_two_us_mean_abs_IF_mV=post*1e3,
                              pre_half_to_two_us_IF_span_mV=pre_span*1e3,
                              post_half_to_two_us_IF_span_mV=post_span*1e3))
    scope_metrics.append(dict(record=n,edge_origin_us=origin,sample_interval_us=dt,
                ch1_mean_V=u.mean(),ch3_mean_V=v.mean(),ch4_mean_V=mon.mean(),
                ch4_min_V=mon.min(),ch4_max_V=mon.max(),ch4_q005_V=np.quantile(mon,.005),
                ch4_q995_V=np.quantile(mon,.995),gain_shelf_hf_V_per_V=fit[0],
                shelf_fit_delay_us=fit[1],
                shelf_fit_rms_mV=np.sqrt(np.mean((pred[100:-30]-mon[100:-30])**2))*1000))
    # Display the fringe envelope under a specified 1 or 2 MHz bandwidth.
    for cutoff_mhz in (1,2):
        sos=butter(3,cutoff_mhz,fs=1/dt,output='sos')
        trace_v=sosfiltfilt(sos,v)
        good=abs(trace_v)<0.04
        boundaries=np.flatnonzero(np.diff(np.r_[False,good,False])).reshape(-1,2)
        start,stop=max(boundaries,key=lambda pair: pair[1]-pair[0])
        scope_metrics[-1][f'quiet_40mV_{cutoff_mhz}MHz_start_us']=start*dt
        scope_metrics[-1][f'quiet_40mV_{cutoff_mhz}MHz_stop_us']=stop*dt
    for row,trace in enumerate([1000*u,1000*v,mon]):
        a=ax[row,col];a.plot(t,trace,color=['#38276a','#1c7383','#835123'][row],lw=1)
        for e in labels: a.axvline(e,color='.45',alpha=.5,ls=':',lw=1)
        a.axhline(0,color='.5',alpha=.4,lw=.6)
        a.grid(axis='y',alpha=.19);a.spines[['top','right']].set_visible(False)
    ax[0,col].set_title('ALL0025 = ALL0026' if n==25 else f'ALL{n:04d}')
    ax[1,col].axhspan(-40,40,color='#83c8d3',alpha=.23)
    ax[2,col].plot(t,pred,lw=.7,color='#292a28',alpha=.65)
    ax[2,col].set_xlabel('Time from record start (µs)')
for r,label in enumerate(['FPGA error (mV)','Mixer IF (mV)','FALC MON (V)']):
    ax[r,0].set_ylabel(label)
fig.suptitle('FLI 9 on · dotted lines mark FPGA updates · shading marks ±40 mV about mixer zero')
fig.savefig(out/'fli_scope.png',dpi=160)
save('scope_metrics.csv',scope_metrics)
save('mixer_zero_by_update.csv',quiet_rows)
save('individual_steps.csv',step_rows)
for q in quiet_rows:
    if q['threshold_v']==.04 and q['center_v']==0.:
        print(q)
