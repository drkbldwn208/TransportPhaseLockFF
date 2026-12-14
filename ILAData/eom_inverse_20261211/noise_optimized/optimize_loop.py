"""Minimize residual phase variance using a band notch and a lead, with measured plant uncertainty."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution, minimize_scalar

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "interpretation"))
from band_notch_test import SCAN, fld9, frequency_noise, installed_response, optical_plant, unit_return

FS_HZ = 31.25e6
GAIN_ERROR = 10**(2/20)
PHASE_ERROR_RAD = np.deg2rad(10.)
MAX_S = 2.
SOURCES = sorted((Path.home() / "Downloads").glob("FreqLockOnly_ch0_D5_20261206_*.npz"))


def sweep_rows(path, repeats=()):
    raw = pd.read_csv(path)
    raw = raw[raw.valid & raw["flags"].fillna("").eq("") & raw.frequency_hz.between(49999.9,580000.1)].copy()
    if repeats:
        raw = raw[raw["repeat"].isin(repeats)]
    f = raw.frequency_hz.round().to_numpy()
    optical = (raw.fm_real_hz_per_v+1j*raw.fm_imag_hz_per_v).to_numpy()
    return f, unit_return(f,optical,None)


def frequency_variable(f_hz):
    # Bilinear frequency variable. Frequencies in parameter lists are prewarped.
    return np.tan(np.pi*np.array(f_hz)/FS_HZ)


def rp_filter(x, shape):
    """Single notch and lead shelf; optional extra real pole. Unity passband gain ceiling."""
    center_khz, bandwidth_khz, depth_db, zero_khz, pole_ratio, rolloff_khz = shape[:6]
    center, zero, pole, rolloff = frequency_variable(1000*np.array([center_khz,zero_khz,
                                                                   zero_khz*pole_ratio,rolloff_khz]))
    v = x/center
    detuning = 1-v*v
    damping = (1j*bandwidth_khz/center_khz)*v
    notch = (detuning + 10**(-depth_db/20)*damping) / (detuning + damping)
    lead = (zero+1j*x)/(pole+1j*x)
    # A parallel first-order low-pass restores DC authority independently of the
    # fast lead. Both terms pass through the same broad notch and output pole.
    if len(shape) == 8:
        low_pole, dc_ratio = shape[6:]
        lead = lead + (dc_ratio-1)*(zero/pole)/(1+1j*x/frequency_variable(low_pole*1000))
    return notch * lead / (1+1j*x/rolloff)


def gain_limit(loop, phase_error_rad=PHASE_ERROR_RAD, gain_error=GAIN_ERROR):
    # At each frequency rotate toward the critical point as far as allowed.
    # The lower quadratic root is the first gain that reaches the |S|=2 circle.
    mag2 = np.abs(loop)**2
    real, imag = loop.real, abs(loop.imag)
    worst_real = np.where((real<0)&(imag<=-real*np.tan(phase_error_rad)), -np.sqrt(mag2),
                          real*np.cos(phase_error_rad)-imag*np.sin(phase_error_rad))
    disc = worst_real*worst_real - (1-MAX_S**-2)*mag2
    use = (worst_real<0) & (disc>=0) & (mag2>0)
    if not np.any(use):
        return float("inf")
    first_gain = (1-MAX_S**-2) / (-worst_real[use] + np.sqrt(disc[use]))
    return np.min(first_gain)/gain_error


def spectrum(path):
    f, _, psd = frequency_noise(path)
    use = (f>=50000) & (f<300000)
    return f[use], np.asarray(psd[use],float)*(f[1]-f[0])


def rms(loop, weights, gain):
    return np.sqrt(np.sum(weights/np.abs(1+gain*loop)**2))


def complete_optical_grid(f_hz):
    return unit_return(f_hz, optical_plant(f_hz), None)


def best_scalar(loop, weights, cap):
    # Search g=0 as well: the largest permitted knob setting need not minimize noise.
    gs = np.linspace(0.,cap,41)
    rr = [rms(loop,weights,g) for g in gs]
    k = int(np.argmin(rr))
    fit = minimize_scalar(lambda g:rms(loop,weights,g),bounds=(gs[max(0,k-1)],gs[min(40,k+1)]),
                          method="bounded", options={"xatol":1e-7})
    return min([(gs[k],rr[k]),(fit.x,fit.fun)],key=lambda p:p[1])


def controller_transfer(f_hz):
    """RP shape times frozen FALC scalar, excluding the common FLI 9 shape and RP delay."""
    row = pd.read_csv(HERE / "controller_settings.csv").iloc[0]
    return row.falc_gain_200_V_V * rp_filter(frequency_variable(f_hz), row.iloc[:8].to_numpy())


def edge_rows(repeats):
    # For extra guard points extend the archived FLI 9 MON/error calibration
    # outside its previously fitted 50–580 kHz range, using the same median rule.
    from nyquist_bandwidth import MIXER_V_PER_RAD, RP_BYPASS_V_PER_V, RP_DELAY_S
    cal = pd.read_csv(SCAN.parent/"hybrid_engagement_20261207/fli/closed_loop_injection/falc_inverting_60khz/gain_step/ALL0108_electrical.csv")
    centers_hz = np.r_[np.arange(30,51,5),200.,np.arange(580,801,5)]*1000
    mag_db,phase = [],[]
    for f in centers_hz:
        near = cal[abs(cal.frequency_hz-f)<=10000]
        reliable = near[near.coherence>=0.6]
        selected = reliable if len(reliable) else near
        mag_db.append(selected.gain_db.median())
        phase.append(selected.phase_deg.median())
    relative = 10**((np.asarray(mag_db)-mag_db[list(centers_hz).index(200000.)])/20)*np.exp(1j*np.deg2rad(phase))
    raw = pd.read_csv(next((SCAN/"raw").glob("*.csv")))
    raw = raw[raw.valid & raw["repeat"].isin(repeats) & raw["flags"].fillna("").eq("")]
    f = raw.frequency_hz.round().to_numpy()
    select = ((f>=30000)&(f<50000))|((f>580000)&(f<=800000))
    f = f[select]
    h = (raw.fm_real_hz_per_v+1j*raw.fm_imag_hz_per_v).to_numpy()[select]
    return f, MIXER_V_PER_RAD*RP_BYPASS_V_PER_V*np.exp(-2j*np.pi*f*RP_DELAY_S)*np.interp(f,centers_hz,relative)*h/(1j*f)


def main():
    from band_notch_test import notch
    assert len(SOURCES)==2
    noise_f, train_weight = spectrum(SOURCES[0])
    _, test_weight = spectrum(SOURCES[1])
    base_noise = complete_optical_grid(noise_f)
    raw = next((SCAN/"raw").glob("*.csv"))
    f123,l123 = sweep_rows(raw,(1,2,3))
    fe,le = edge_rows((1,2,3))
    fit_f = np.arange(50000.,580001.,200.)
    guard_f = np.r_[fit_f,f123,fe]
    guard = np.r_[complete_optical_grid(fit_f),l123,le]
    xg,xn = frequency_variable(guard_f),frequency_variable(noise_f)
    low_f = np.array([0,2,5,10,15,20,25,30])*1e3
    # Inaccessible optical data at low frequencies: guard the electronics only.
    # The low gains are relative to a unit-gain-at-200k FLI9 response.
    low_floor = np.array([.14,.14,.12,.10,.08,.06,.05,.05])
    bounds = [(212,219),(50,130),(16,30),(10,130),(1,15),(.5,25),(1,25),(.05,1.)]
    shapes = []
    for use_fld in (False,True):
        fg = fld9(guard_f) if use_fld else 1.
        fn = fld9(noise_f) if use_fld else 1.
        fl = fld9(low_f) if use_fld else 1.
        def objective(p):
            shape = [*p[:5],1500,*p[5:7]]
            gain = p[-1]*min(10.,gain_limit(guard*fg*rp_filter(xg,shape)))
            low = gain*fl*rp_filter(frequency_variable(low_f),shape)
            # Penalize excessive low-frequency lag or loss of drive.
            penalty = sum(np.maximum(0,low_floor-abs(low)))
            penalty += .003*max(0.,-25.-min(np.angle(low,deg=True))) + max(0.,abs(low[0])-.43)
            return rms(base_noise*fn*rp_filter(xn,shape), train_weight, gain) + penalty
        fit = differential_evolution(objective,bounds,seed=74,popsize=9,maxiter=100,tol=.0008,polish=True)
        p=fit.x
        shapes.append([round(p[0]),round(p[1]),round(p[2]),round(p[3]),round(p[4],1),1500,round(p[5],1),round(p[6],1)])
    fine_f = np.arange(50000.,580001.,25.)
    fine_loop = complete_optical_grid(fine_f)
    guard_f = np.r_[fine_f,f123,fe]
    guard = np.r_[fine_loop,l123,le]
    f4,l4=sweep_rows(raw,(4,))
    fe4,le4=edge_rows((4,))
    f4,l4=np.r_[f4,fe4], np.r_[l4,le4]
    fo,lo=sweep_rows(next((SCAN.parent/"eom_sweep_20261210").glob("optical_bypass*.csv")))
    old=pd.DataFrame({"f":fo,"h":lo}).groupby("f").h.mean()
    fo,lo=old.index.to_numpy(),old.to_numpy()
    rows=[]
    for name in ["Installed FLI9","Previous notch with FLD9","Optimized notch + lead","Optimized with FLD9"]:
        use_fld = "FLD9" in name
        shape = shapes[int(use_fld)]
        def rp(f):
            if name=="Installed FLI9": return installed_response(f)
            if name=="Previous notch with FLD9": return notch(f,212,80,20)
            return rp_filter(frequency_variable(f),shape)
        def ctrl(f):
            return rp(f)*(fld9(f) if use_fld else 1.)
        lnoise=base_noise*ctrl(noise_f)
        cap=min(10.,gain_limit(guard*ctrl(guard_f)))
        k_train=best_scalar(lnoise,train_weight,cap)[0]
        validation_cap=min(gain_limit(l4*ctrl(f4)),gain_limit(lo*ctrl(fo)))
        k=min(k_train,validation_cap)
        if name.startswith("Optimized"):
            # Avoid setting a knob on an artificial floating-point tolerance.
            k=np.floor(k*100.)/100.
        cases=[("train-only",k_train),("robust",k),("robust active cap",min(cap, validation_cap))]
        if name=="Installed FLI9": cases.append(("previous operating gain",.239715))
        print(name,shape if name.startswith("Optimized") else "", "caps train, validation",cap,validation_cap,
              "used",k,"rms",[rms(lnoise,w,k) for w in (train_weight,test_weight)],flush=True)
        for case,gain in cases:
            for path,w in zip(SOURCES,[train_weight,test_weight]):
                for lower,upper in [(50,100),(100,200),(200,300),(50,300)]:
                    use = (noise_f>=lower*1000)&(noise_f<upper*1000)
                    peak=[np.max(1/abs(1+gain*v*ctrl(f))) for f,v in ((fine_f,fine_loop),(f4,l4),(fo,lo))]
                    rows.append([name,case,gain,path.name,lower,upper,np.sqrt(w[use].sum()),
                                 rms(lnoise[use],w[use],gain), *peak])
        if name=="Optimized notch + lead":
            loop=k*fine_loop*ctrl(fine_f)
            h=rp(fine_f)
            pd.DataFrame({"frequency_hz":fine_f,"loop_real":loop.real,"loop_imag":loop.imag,
                          "rp_real":h.real,"rp_imag":h.imag,"falc_gain_200_V_V":k}).to_csv(HERE/"optimized_return.csv",index=False)
            pd.DataFrame([[*shape,k,k_train]],columns=["notch_center_kHz","notch_damping_bandwidth_kHz","notch_center_depth_dB","lead_zero_kHz","lead_pole_zero_ratio","rolloff_pole_kHz","low_recovery_pole_kHz","low_recovery_dc_ratio","falc_gain_200_V_V","training_gain_V_V"]).to_csv(HERE/"controller_settings.csv",index=False)
    pd.DataFrame(rows,columns=["controller","gain_rule","gain_parameter_V_V","noise_record","low_kHz","high_kHz",
                               "open_rms_rad","predicted_rms_rad","peak_S_fit","peak_S_repeat4","peak_S_dec10mean"]).to_csv(HERE/"robust_metrics.csv",index=False)


if __name__=="__main__":
    main()
