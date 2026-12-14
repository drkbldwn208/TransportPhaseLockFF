"""Compare the installed and proposed mixer filters at equal fractional distance from oscillation."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.interpolate import CubicSpline

from gain_headroom import SCAN, HERE, installed_response
from nyquist_bandwidth import unit_return, first_gain_at_minus_one

GAIN_FRACTION = 0.90
F_MIN_HZ, F_MAX_HZ = 50_000, 580_000


def optical_plant(f_hz):
    # Use validated local fits on resonance and complex interpolation of the measured
    # mean elsewhere. Blend the outer 1 kHz of each window to avoid seams.
    raw = pd.read_csv(next((SCAN/"raw").glob("optical*.csv")))
    raw = raw[raw.valid & raw["flags"].fillna("").eq("") & (raw["repeat"] <= 3)].copy()
    raw["f_hz"] = raw.frequency_hz.round().astype(int)
    raw["gain_hz_per_v"] = raw.fm_real_hz_per_v + 1j*raw.fm_imag_hz_per_v
    mean = raw.groupby("f_hz").gain_hz_per_v.mean()
    fm = np.interp(f_hz,mean.index,mean.to_numpy())
    local = pd.read_csv(SCAN/"fit/local_fit_curves.csv")
    for band in ["50","low","175","cluster","298","325","400","550_detail"]:
        fit = local[local.band.eq(band)]
        grid = fit.frequency_hz.to_numpy()
        curve = (fit.fit_real_MHz_V + 1j*fit.fit_imag_MHz_V).to_numpy()*1e6
        mix = np.clip(np.minimum(f_hz-grid.min(),grid.max()-f_hz)/1000.,0,1)
        use = mix > 0
        # Interpolate the smooth saved rational curve without artificial corners
        # that could produce spurious crossings where a peak grazes 0 dB.
        fitted = CubicSpline(grid, curve)(f_hz[use])
        fm[use] += mix[use]*(fitted-fm[use])
    return fm


def unity_crossings(f_hz,loop):
    gain_db = 20*np.log10(abs(loop))
    crossings=[]
    for i in np.flatnonzero(gain_db[1:]*gain_db[:-1] < 0):
        t = -gain_db[i]/(gain_db[i+1]-gain_db[i])
        crossings.append((f_hz[i]+t*(f_hz[i+1]-f_hz[i]), "down" if gain_db[i]>0 else "up"))
    return crossings


def window(ax, zoom):
    if zoom:
        ax.set_xlim(200,232)
        ax.set_xticks([200,204,208,212,216,220,224,228,232])
        ax.axvline(213,color="0.55",ls=":",lw=1)
    else:
        ax.set_xscale("log")
        ticks=[50,70,100,150,200,300,400,580]
        ax.set_xlim(50,580)
        ax.set_xticks(ticks, labels=[str(t) for t in ticks])
        ax.axvspan(200,232,color="#868fa3",alpha=.095,linewidth=0)
    ax.grid(color="#dee2e8",lw=.65)
    ax.spines[["right","top"]].set_visible(False)


def main():
    f_hz = np.arange(F_MIN_HZ,F_MAX_HZ+10.,10.)
    hz_per_v = optical_plant(f_hz)
    results, crossings = [], []
    bode,axes=plt.subplots(2,2,figsize=(12.5,6.9),sharex="col",width_ratios=[1.4,1],layout="constrained")
    noise,na=plt.subplots(1,2,figsize=(12.5,3.95),width_ratios=[1.4,1],layout="constrained")
    for name,coeff,col in [("Installed · 3 modes",None,"#7d4b21"),("Proposed · 18 modes",SCAN/"inverse_sos.csv","#006fa5")]:
        unit=unit_return(f_hz,hz_per_v,coeff)
        if coeff is None:
            unit*=installed_response(f_hz)
        kc, marginal_hz=first_gain_at_minus_one(f_hz,unit)
        g=GAIN_FRACTION*kc
        L=g*unit
        gain_db=20*np.log10(abs(L))
        phase=np.rad2deg(np.unwrap(np.angle(L)))
        rejection_db=20*np.log10(abs(1+L))
        label=f"{name}, {g:.3f} V/V"
        crosses=unity_crossings(f_hz,L)
        for ff,direction in crosses:
            crossings.append(dict(equalizer=name,gain_at_200k_V_per_V=g,frequency_kHz=ff/1000,direction=direction))
        results.append(pd.DataFrame(dict(equalizer=name,gain_at_200k_V_per_V=g,marginal_gain_V_per_V=kc,
            marginal_frequency_hz=marginal_hz,frequency_hz=f_hz,return_gain_dB=gain_db,
            return_phase_deg=phase,disturbance_suppression_dB=rejection_db)))
        print(name,'gain',g,'marginal kHz',marginal_hz/1000,'peak kHz, dB',f_hz[np.argmin(rejection_db)]/1000, -min(rejection_db))
        print([(round(ff/1000,3),d) for ff,d in crosses])
        print({str(k):round(rejection_db[np.argmin(abs(f_hz-k*1000))],1) for k in [60,100,160,213,300]})
        for j in (0,1):
            axes[0,j].plot(f_hz/1000,gain_db,lw=1.45,color=col,label=label)
            axes[0,j].scatter([ff/1000 for ff,_ in crosses],np.zeros(len(crosses)),
                              color=col,s=15,zorder=4)
            axes[1,j].plot(f_hz/1000,phase,lw=1.45,color=col)
            na[j].plot(f_hz/1000,rejection_db,lw=1.5,color=col,label=label)
    bode.suptitle("FLI 9 only  |  Modeled return around the optical phase loop",fontsize=15,weight="bold")
    noise.suptitle("Predicted suppression of relative laser noise  |  Positive dB means quieter",fontsize=14,weight="bold")
    for j in (0,1):
        for ax in (axes[0,j],axes[1,j],na[j]):
            window(ax,j==1)
        axes[0,j].axhline(0,color=".28",lw=.95,ls="--")
        for deg in (-180,-540):
            axes[1,j].axhline(deg,color=".4",ls="--",lw=.8)
        axes[1,j].set_yticks([-90,-180,-270,-360,-450,-540,-630])
        na[j].axhline(0,color=".3",ls="--",lw=.95)
        na[j].set_ylim(-24,16)
        axes[1,j].set_xlabel("Frequency (kHz)")
        na[j].set_xlabel("Frequency (kHz)")
    axes[0,0].set_title("Measured band · dots mark unity crossings")
    axes[0,1].set_title("Resonance detail · dotted line at 213 kHz")
    axes[0,0].set_ylabel("Return gain |L| (dB)")
    axes[1,0].set_ylabel("Unwrapped phase of L (degrees)")
    na[0].set_ylabel("Disturbance suppression (dB)")
    na[0].set_title("50–580 kHz")
    na[1].set_title("200–232 kHz")
    for ax in (axes[0,0],na[0]):
        ax.legend(loc="lower left",fontsize=8.7)
    bode.savefig(HERE/"fli9_near_threshold_bode.png",dpi=160)
    noise.savefig(HERE/"fli9_near_threshold_suppression.png",dpi=160)
    plt.close("all")
    all_rows=pd.concat(results)
    # Retain a 50 Hz grid in the export; crossings use the original 10 Hz grid.
    all_rows[all_rows.frequency_hz%50==0].to_csv(HERE/"fli9_near_threshold_response.csv",index=False,float_format="%.7g")
    pd.DataFrame(crossings).to_csv(HERE/"fli9_near_threshold_crossings.csv",index=False,float_format="%.7g")


if __name__ == "__main__":
    main()
