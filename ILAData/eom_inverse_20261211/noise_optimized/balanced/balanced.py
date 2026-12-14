"""Select the wideband-search solution improving both the 30–50 and 50–300 kHz training bands."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'wideband'))
from optimize_wide import (PARAMETERS, SCAN, SOURCES, broad_filter, edge_rows, frequency_variable,
                           gain_limit, make_results, measure_noise, optical_model, original, rms, sweep_rows)


def controller_transfer(f_hz):
    p=pd.read_csv(HERE/'controller_settings.csv').iloc[0].to_numpy()
    return p[-1]*broad_filter(frequency_variable(f_hz),p)


def main():
    # Rounded search results for the independent seeds of optimize_wide.py, in seed order.
    candidates=[[217,91,16,3.5,14.1,1951.7,9.3,5.4,174,13,11,.38],
                [210,125,15,13.5,24.4,1909.3,9.8,3.2,336,78,18,1.13],
                [211,129,15,13.3,24.8,1824.7,9.4,3.3,343,99,10,1.13]]
    params=np.asarray(candidates)
    f,w=measure_noise(SOURCES[0]); h=optical_model(f)
    low=f<50000; high=~low
    max_high_rms=rms(h[high]*original(f[high]),w[high],1.)
    low_f=np.array([0,2,5,10,15,20,25,30])*1e3
    floor=np.array([.14,.14,.12,.10,.08,.06,.05,.05]); xl=frequency_variable(low_f)
    feasible=[]
    for i,p in enumerate(params):
        c=p[-1]*broad_filter(frequency_variable(f),p); b=p[-1]*broad_filter(xl,p)
        if rms(h[high]*c[high],w[high],1.)<max_high_rms and rms(h[low]*c[low],w[low],1.)<np.sqrt(w[low].sum()):
            loss=rms(h*c,w,1.)+2*np.maximum(0,floor-abs(b)).sum()+.007*max(0.,-25.-min(np.angle(b,deg=True)))
            feasible.append((loss,i))
    p=params[min(feasible)[1]]; print('Selected:',p)
    pd.DataFrame([p],columns=PARAMETERS).to_csv(HERE/'controller_settings.csv',index=False)
    raw=next((SCAN/'raw').glob('*.csv')); fr,hr=sweep_rows(raw,(1,2,3)); fe,he=edge_rows((1,2,3))
    display_f=np.arange(30000.,580001.,25.); hd=optical_model(display_f)
    fg=np.r_[display_f,fr,fe]; hg=np.r_[hd,hr,he]
    make_results(p,fg,hg,display_f,hd,f,h,destination=HERE,design_name='Balanced two-notch')


if __name__=='__main__':
    main()
