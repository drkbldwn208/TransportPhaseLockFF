"""Minimize the 30–300 kHz frequency-lock-only phase variance with measured return ratios."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from optimize_loop import (SCAN, SOURCES, best_scalar, complete_optical_grid, controller_transfer as original,
                           edge_rows, frequency_noise, frequency_variable, gain_limit, installed_response,
                           rms, rp_filter, sweep_rows)


def measure_noise(path):
    f, _, psd = frequency_noise(path)
    good = (f>=30000) & (f<300000)
    return f[good], psd[good]*(f[1]-f[0])


def low_return(repeats):
    fe, he = edge_rows(repeats)
    f, h = sweep_rows(next((SCAN/'raw').glob('*.csv')),repeats)
    good = fe<50000
    at50 = f==50000
    return pd.DataFrame({'f':np.r_[fe[good], f[at50]], 'h':np.r_[he[good],h[at50]]}).groupby('f').h.mean()


def optical_model(f, repeats=(1,2,3)):
    h = np.empty(len(f),complex)
    low = f<50000
    if np.any(low):
        lo = low_return(repeats)
        h[low]=np.interp(f[low],lo.index,lo)
    if np.any(~low):
        h[~low]=complete_optical_grid(f[~low])
    return h


def broad_filter(x, p):
    shape = [*p[:6],*p[6:8]]
    h = rp_filter(x,shape)
    # Additional, minimum-phase attenuation centered near either 175 or 300 kHz.
    center_khz, width_khz, depth_db = p[8:11]
    v=x/frequency_variable(1000*center_khz)
    detuning=1-v*v
    damping=1j*(width_khz/center_khz)*v
    return h*(detuning+10**(-depth_db/20)*damping)/(detuning+damping)


PARAMETERS=['notch_center_kHz','notch_damping_bandwidth_kHz','notch_depth_dB','lead_zero_kHz','lead_pole_zero_ratio','rolloff_kHz','low_recovery_pole_kHz','low_recovery_dc_ratio','aux_notch_center_kHz','aux_notch_damping_width_kHz','aux_notch_depth_dB','falc_gain_200_V_V']


def controller_transfer(f):
    p=pd.read_csv(HERE/'controller_settings.csv').iloc[0].to_numpy()
    return p[-1]*broad_filter(frequency_variable(f),p)


def main():
    from band_notch_test import notch, fld9
    raw = next((SCAN/'raw').glob('*.csv'))
    fr,hr=sweep_rows(raw,(1,2,3)); fe,he=edge_rows((1,2,3))
    display_f=np.arange(30000.,580001.,25.)
    h_display=optical_model(display_f)
    fg=np.r_[display_f,fr,fe]; lg=np.r_[h_display,hr,he]
    # Reduce the optimizer grid, retaining largest amplitudes on each local phase ray.
    # The final gain ceiling below is then recalculated with all raw repeats and 25-Hz spacing.
    fg_coarse=np.r_[display_f[::12],fr,fe]; lg_coarse=np.r_[h_display[::12],hr,he]
    coarse=pd.DataFrame({'f':fg_coarse,'l':lg_coarse,'mag':abs(lg_coarse),'fb':np.round(fg_coarse/1250),'ab':np.round(np.angle(lg_coarse,deg=True)/8)})
    ids=coarse.groupby(['fb','ab']).mag.idxmax(); gc=coarse.loc[ids]; xg=frequency_variable(gc.f); hg=gc.l.to_numpy()
    fn,w=measure_noise(SOURCES[0]); hn=optical_model(fn); xn=frequency_variable(fn)
    # Keep useful low-frequency electronic authority and limit electrical lag through each handoff.
    low_f=np.array([0,2,5,10,15,20,25,30])*1e3
    floor=np.array([.14,.14,.12,.10,.08,.06,.05,.05]); xl=frequency_variable(low_f)
    # Leave the 210 kHz notch broad; test one additional broad attenuation section.
    bounds=[(210,220),(40,130),(15,30),(3,95),(1,26),(130,2000),(1,18),(1,18),(168,355),(2,100),(0,30),(.3,1.)]
    def cost(p):
        ctrl=broad_filter(xg,p); gain=p[-1]*min(3.,gain_limit(hg*ctrl)); low=gain*broad_filter(xl,p)
        penalty=2*sum(np.maximum(0,floor-abs(low))) + .007*max(0.,-25.-min(np.angle(low,deg=True)))+2*max(0.,abs(low[0])-.43)
        return rms(hn*broad_filter(xn,p),w,gain)+penalty
    # Use independent global search starts. No validation noise enters model selection.
    candidates=[]
    for seed in (74,29,271):
        fit=differential_evolution(cost,bounds,seed=seed,maxiter=100,popsize=7,tol=.0007,polish=True)
        p=fit.x.copy()
        # Round setting values to practical precision and enforce full guard on training only.
        p[:3]=np.round(p[:3]); p[3:8]=np.round(p[3:8],1); p[8:11]=np.round(p[8:11]); ctrl=broad_filter(frequency_variable(fg),p)
        cap=gain_limit(lg*ctrl); p[-1]=np.floor(100*min(cap,best_scalar(hn*broad_filter(xn,p),w,cap)[0]))/100
        low=p[-1]*broad_filter(xl,p); loss=rms(hn*broad_filter(xn,p),w,p[-1])+2*np.maximum(0,floor-abs(low)).sum()+.007*max(0.,-25.-min(np.angle(low,deg=True)))
        candidates.append((loss,p));print('Completed seed, cost, parameters',seed,loss,p,flush=True)
        winner=min(candidates,key=lambda pair:pair[0])[1]
        pd.DataFrame([winner],columns=PARAMETERS).to_csv(HERE/'controller_settings.csv',index=False)
        make_results(winner,fg,lg,display_f,h_display,fn,hn)


def make_results(p,fg,lg,display_f,h_display,fn,hn,destination=HERE,design_name="30–300 optimized"):
    from band_notch_test import notch, fld9
    raw=next((SCAN/'raw').glob('*.csv')); fr,hr=sweep_rows(raw,(4,)); fe,he=edge_rows((4,)); fv=np.r_[fr,fe]; hv=np.r_[hr,he]
    fo,ho=sweep_rows(next((SCAN.parent/'eom_sweep_20261210').glob('optical_bypass*.csv'))); old=pd.DataFrame({'f':fo,'h':ho}).groupby('f').h.mean()
    controllers={'no fast feedback':lambda f: f*0.,'installed (previous 0.239715)':lambda f:.239715*installed_response(f),'earlier broad notch + FLD9':lambda f:.30723*notch(f,212,80,20)*fld9(f),'50–300 optimized':original,design_name:lambda f:p[-1]*broad_filter(frequency_variable(f),p)}
    rows=[]
    for name,ctrl in controllers.items():
        for path in SOURCES:
            f,w=measure_noise(path)
            # Use mean low-edge response of the training repeats in both predictions. Repeat 4
            # gives an independent plant robustness check; waveform 2 gives independent PSD weighting.
            h=hn*ctrl(f); cap=[gain_limit(v*ctrl(ff)) for ff,v in ((fg,lg),(fv,hv),(old.index.to_numpy(),old.to_numpy()))]
            for lower,upper in [(30,50),(50,100),(100,200),(200,300),(50,300),(30,300)]:
                b=(f>=lower*1e3)&(f<upper*1e3); rows.append([name,path.name,lower,upper,np.sqrt(np.sum(w[b])),rms(h[b],w[b],1.),*cap])
    cols=['controller','noise_record','low_kHz','high_kHz','open_rms_rad','predicted_rms_rad','margin_train_gain_factor','margin_repeat4_gain_factor','margin_dec10_gain_factor']
    pd.DataFrame(rows,columns=cols).to_csv(destination/'robust_metrics.csv',index=False)
    shape=broad_filter(frequency_variable(display_f),p); loop=p[-1]*shape*h_display
    pd.DataFrame({'frequency_hz':display_f,'loop_real':loop.real,'loop_imag':loop.imag,'rp_real':shape.real,'rp_imag':shape.imag,'falc_gain_200_V_V':p[-1]}).to_csv(destination/'optimized_return.csv',index=False)


if __name__=='__main__':
    main()
