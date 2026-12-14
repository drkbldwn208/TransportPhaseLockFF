"""Compare software gain projections for the installed and proposed RP equalizers."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from nyquist_bandwidth import SCAN, HERE, unit_return, first_gain_at_minus_one

sys.path.insert(0, str(SCAN.parents[1]/"red_pitaya_eom_iir"))
from design import response as installed_response


def sensitivity_limit(f_hz, unit_loop, max_sensitivity=2):
    """First gain that enters the circle |1 + g L| = 1/max_sensitivity."""
    r = 1/max_sensitivity
    discriminant = unit_loop.real**2 - (1-r*r)*abs(unit_loop)**2
    gain = np.full(len(f_hz), np.inf)
    use = (unit_loop.real < 0) & (discriminant >= 0)
    gain[use] = (-unit_loop.real[use] - np.sqrt(discriminant[use])) / abs(unit_loop[use])**2
    i = gain.argmin()
    return gain[i], f_hz[i]


def fld9(f_hz):
    h = (1+1j*f_hz/42000)/(1+1j*f_hz/230000)
    return h/abs((1+1j*2e5/42000)/(1+1j*2e5/230000))


def main():
    raw = pd.read_csv(next((SCAN/"raw").glob("optical*.csv")))
    good = raw[raw.valid & raw["flags"].fillna("").eq("")].copy()
    good["f_hz"] = good.frequency_hz.round().astype(int)
    good["fm"] = good.fm_real_hz_per_v + 1j*good.fm_imag_hz_per_v
    mean = good[good.f_hz.between(50e3,580e3)].groupby("f_hz").fm.mean()
    curves = pd.read_csv(SCAN/"fit/local_fit_curves.csv")
    cluster = curves[curves.band.eq("cluster") & curves.frequency_hz.between(195e3,245e3)]
    cf = cluster.frequency_hz.to_numpy()
    cp = (cluster.fit_real_MHz_V+1j*cluster.fit_imag_MHz_V).to_numpy()*1e6
    f = mean.index.to_numpy()
    rows = []
    for name, coeff in [("installed three",None),("local six",HERE/"cluster_only_limited_sos.csv"),
                        ("proposed eighteen",SCAN/"inverse_sos.csv")]:
        for setting in ["FLI9","FLI9+FLD9"]:
            def loop(x,h):
                z=unit_return(x,h,coeff)
                if coeff is None:
                    z *= installed_response(x)
                if setting.endswith("FLD9"):
                    z *= fld9(x)
                return z
            critical, fc = first_gain_at_minus_one(cf,loop(cf,cp))
            z = loop(f,mean.to_numpy())
            limit, flimit = sensitivity_limit(f,z)
            q300 = z[f==300000].item()
            row = dict(equalizer=name, falc=setting, K_at_local_osc_V_V=critical,
                       marginal_frequency_kHz=fc/1000, K_at_6dB_peaking_V_V=limit,
                       peaking_frequency_kHz=flimit/1000, K_for_unity_at_300_V_V=1/abs(q300),
                       L300_mag_at_peaking_limit=abs(limit*q300), phase300_deg=np.angle(q300,deg=True))
            for freq in [60,100,160,300]:
                row[f"S_dB_at_{freq}k_and_peaking_limit"] = -20*np.log10(abs(1+limit*z[f==freq*1000].item()))
            rows.append(row)
    out=pd.DataFrame(rows)
    out.to_csv(HERE/"gain_headroom.csv",index=False,float_format="%.5g")
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
