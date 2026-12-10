"""Fit the complex optical FM gain (MHz/V) near the narrow EOM resonances.

The stable positive-frequency poles are f0 + i*FWHM/2 with an exp(+iwt)
time convention. This is a local model of a real system; the negative-
frequency partners and smooth circuit response are absorbed in the background.
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from numpy.polynomial import Polynomial
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent

def fit(f_khz, h, seeds, order=1):
    # For trial pole positions the complex residues and background are linear.
    center = (min(f_khz) + max(f_khz))/2
    def basis(freq, poles):
        x = freq-center
        return np.column_stack([x**j for j in range(order+1)] +
                               [1/(x-p) for p in poles])
    def evaluate(params):
        poles = params[::2]-center + 0.5j*params[1::2]
        design = basis(f_khz,poles)
        coeff = np.linalg.lstsq(design,h,rcond=None)[0]
        return design @ coeff-h, poles, coeff
    def error(params):
        diff = evaluate(params)[0]
        return np.r_[diff.real,diff.imag]
    initial = np.column_stack([seeds,np.full(len(seeds),1.5)]).ravel()
    bounds = (np.tile([min(f_khz),0.05],len(seeds)),
              np.tile([max(f_khz),25],len(seeds)))
    result = least_squares(error, initial, bounds=bounds)
    diff,poles,coeff = evaluate(result.x)
    den = Polynomial.fromroots(poles)
    num = Polynomial(coeff[:order+1])*den
    for i, pole in enumerate(poles):
        num += coeff[order+1+i]*divmod(den,Polynomial([-pole,1]))[0]
    def predict(freq):
        return basis(np.asarray(freq),poles) @ coeff
    return np.sort_complex(poles+center),np.sort_complex(num.roots()+center),np.mean(abs(diff)**2)**0.5,predict

def best_fit(f,h,n,band,order=1):
    if band == 'cluster':
        seeds = {2:[[207.6,209.5],[207.7,213.1],[209.5,213.1]],
                 3:[[207.7,209.6,213.1]],
                 4:[[206.8,207.7,209.6,213.1],[207.7,209.6,213.1,215.9]]}[n]
    else:
        seeds = {1:[[297.9]],2:[[max(min(f)+0.1,294.4),297.9],[297.9,min(max(f)-.1,301.6)]]}[n]
    return min((fit(f,h,s,order) for s in seeds),key=lambda q:q[2])

def rms(h):
    return np.sqrt(np.mean(abs(h)**2))

def main(source):
    raw = pd.read_csv(source)
    raw = raw[raw.valid.astype(str).str.lower()=='true'].copy()
    raw['f'] = raw.frequency_hz.round()/1000
    raw['h'] = (raw.fm_real_hz_per_v+1j*raw.fm_imag_hz_per_v)/1e6
    model_rows,root_rows = [],[]
    fig,axes = plt.subplots(2,2,sharex='col',figsize=(11,6.5),layout='constrained')
    cases = [('cluster',200,218,3),('high',294,302,1)]
    for col,(band,lo,hi,n_main) in enumerate(cases):
        local = raw[raw.f.between(lo,hi)]
        mean = local.groupby('f').h.mean()
        f,h = mean.index.to_numpy(),mean.to_numpy()
        # Test whether the fit predicts a held-out half-kHz patch. Interlace 4
        # test folds so every fit sees data on both sides of each resonance.
        fold = np.floor((f-lo)/0.5+1e-6).astype(int)%4
        for n,degree in ([(2,1),(2,2),(3,1),(3,2),(4,1)] if col==0 else [(1,0),(1,1),(1,2),(2,1)]):
            _,_,err,_ = best_fit(f,h,n,band,degree)
            held = np.empty_like(h)
            for k in np.unique(fold):
                keep = fold!=k
                *_,predict = best_fit(f[keep],h[keep],n,band,degree)
                held[~keep] = predict(f[~keep])
            model_rows.append(dict(band=band,pole_count=n,background_degree=degree,
                fit_rms_MHz_per_V=err,held_out_rms_MHz_per_V=rms(held-h)))
        # Root movement under fit-window, background and repeat choices is a
        # sensitivity measure. Repeats at a single point are close in time.
        variants = [('nominal',lo,hi,1,local),('constant_background',lo,hi,0,local),
                    ('quadratic_background',lo,hi,2,local),
                    ('smaller_window',204 if col==0 else 295,216 if col==0 else 301,1,local),
                    ('odd_repeats',lo,hi,1,local[local.repeat%2==1]),
                    ('even_repeats',lo,hi,1,local[local.repeat%2==0])]
        if band == 'cluster':
            variants.append(('previous_two_mode_window',204,211,1,local))
        for tag,vlo,vhi,degree,subset in variants:
            data = subset[subset.f.between(vlo,vhi)].groupby('f').h.mean()
            n_modes = 2 if tag == 'previous_two_mode_window' else n_main
            if tag == 'previous_two_mode_window':
                poles,zeros,err,model = fit(data.index.to_numpy(),data.to_numpy(),[207.6,209.5])
            else:
                poles,zeros,err,model = best_fit(data.index.to_numpy(),data.to_numpy(),n_modes,band,degree)
            for kind,roots in [('pole',poles),('zero',zeros)]:
                for z in roots:
                    root_rows.append(dict(band=band,variant=tag,kind=kind,center_kHz=z.real,
                        signed_full_width_kHz=2*z.imag,fit_rms_MHz_per_V=err))
            if tag=='nominal':
                model_f=np.linspace(lo,hi,1201)
                model_h=model(model_f)
                # Use the model's continuous phase to select the measured 360° branch.
                phase_fit=np.unwrap(np.angle(model_h))
                phase_data=np.angle(h*np.exp(-1j*np.interp(f,model_f,phase_fit)))+np.interp(f,model_f,phase_fit)
                ax0,ax1=axes[:,col]
                for ax,y,ym in [(ax0,abs(h),abs(model_h)),
                    (ax1,np.rad2deg(phase_data),np.rad2deg(phase_fit))]:
                    ax.plot(f,y,'.',ms=3,color='#326a91',label='Complex repeat mean')
                    ax.plot(model_f,ym,lw=1.7,color='#bd542d',label='Plant fit')
                    for z in poles:
                        ax.axvline(z.real,ls=':',color='0.45',lw=.8)
                    ax.grid(alpha=.22)
                ax0.legend(fontsize=8)
                ax0.set_title('207–213 kHz resonance cluster' if col==0 else '298 kHz resonance')
                ax1.set_xlabel('Drive frequency (kHz)')
    axes[0,0].set_ylabel('Optical FM gain (MHz/V)')
    axes[1,0].set_ylabel('Optical FM phase (deg)')
    fig.savefig(OUT/'resonance_fits.png',dpi=175)
    pd.DataFrame(root_rows).to_csv(OUT/'resonance_roots.csv',index=False)
    pd.DataFrame(model_rows).to_csv(OUT/'resonance_model_checks.csv',index=False)

if __name__=='__main__':
    main(sys.argv[1])
