"""Fit the complex EOM frequency-actuation response on repeats 1–3; test on repeat 4.

Positive-frequency local model H(f) = smooth complex background + sum r_j/(f-p_j).
With exp(+i2πft), Im(p)>0 is causal/stable, and Im(z)>0 is minimum phase.
Negative-frequency partners are analytic across each fit window. An affine
background accounts for their local slope and distant modes. A far-away root
introduced by that affine term is not an additional resolved mechanical mode.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.polynomial import Polynomial
from scipy.optimize import least_squares

OUT = Path(__file__).resolve().parent
RAW = next((OUT.parent / 'raw').glob('*.csv'))

# Nominal fit window, trimmed window, local pole seeds in kHz.
BANDS = {
    '50': ((30,67), (32,65), [54.]),
    'low': ((67,99), (69,97), [76.8,82.9,89.9]),
    '175': ((151,191), (155,185), [172.1,174.3]),
    'cluster': ((192,251), (197,246), [207.65,209.70,213.0,219.1,225.7,240.5]),
    '298': ((280,313), (286,307), [294.5,298.0]),
    '325': ((309,349), (312,337), [324.0]),
    '400': ((355,450), (360,440), [378.,407.,435.]),
    '550': ((503,582), (517,573), [526.,554.5]),
    '550_detail': ((503,582), (517,575), [528.,532.,535.,541.,548.,555.,569.]),
    '850': ((805,910), (808,905), [854.,882.]),
}

def read_records():
    d = pd.read_csv(RAW)
    mask = (d.valid.astype(str).str.lower() == 'true') & d['flags'].fillna('').eq('')
    d = d.loc[mask].copy()
    d['f'] = d.frequency_hz.round()/1000
    d['h'] = (d.fm_real_hz_per_v + 1j*d.fm_imag_hz_per_v) / 1e6
    return d[np.isfinite(d.h)]

def averages(d):
    return d.groupby('f').h.mean().sort_index()

def fit(f, h, seeds, degree=1, widths=None, frequency_weight=None):
    mid = (f.min()+f.max())/2
    span = f.max()-f.min()
    # Hz spacing varies from band to band. Prevent sparse shoulder points from
    # dominating individual narrow, densely measured features or vice versa.
    if frequency_weight is None:
        frequency_weight = np.sqrt(np.clip(np.gradient(f) / np.median(np.diff(f)), .25, 4))
    starts = np.asarray(seeds)
    widths = np.full(len(seeds),2.) if widths is None else np.asarray(widths)
    def matrix(fq,poles):
        xc = (fq-mid)/span
        pieces = [xc**k for k in range(degree+1)]
        return np.column_stack(pieces + [1/(fq-p) for p in poles])
    def coeffs(pars):
        p = pars[::2] + .5j*pars[1::2]
        a = matrix(f,p)
        coef = np.linalg.lstsq(a*frequency_weight[:,None], h*frequency_weight, rcond=None)[0]
        return a@coef-h,p,coef
    def residual(pars):
        e,p,c = coeffs(pars)
        e = frequency_weight*e
        return np.r_[e.real,e.imag]
    lo = np.tile([f.min(), .035],len(seeds))
    hi = np.tile([f.max(), span],len(seeds))
    x0 = np.column_stack([np.clip(starts,lo[::2]+.001,hi[::2]-.001), widths]).ravel()
    sol = least_squares(residual,x0,bounds=(lo,hi),max_nfev=350)
    delta,p,c = coeffs(sol.x)
    # Evaluate the numerator roots in centered/scaled coordinates.
    d = Polynomial.fromroots((p-mid)/span)
    num = Polynomial(c[:degree+1]) * d
    for i,pole in enumerate(p):
        fac = Polynomial([-(pole-mid)/span,1])
        num += (c[i+degree+1]/span)*divmod(d,fac)[0]
    z = mid + span*num.roots()
    def predict(fq):
        return matrix(np.asarray(fq),p) @ c
    def background(fq):
        return Polynomial(c[:degree+1])((np.asarray(fq)-mid)/span)
    return np.sort_complex(p),np.sort_complex(z),predict,background

def rms(x):
    return np.sqrt(np.mean(abs(x)**2))

def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    d=read_records()
    roots=[];checks=[];curves=[]
    figures = []
    plots = {}
    groups = [('local_plant_fits', ['175','cluster','298']),
              ('other_plant_fits', ['50','low','550_detail','850']),
              ('weak_and_reduced_fits', ['325','400','550'])]
    for filename, bands in groups:
        fig, axes = plt.subplots(2,len(bands),figsize=(4.4*len(bands),6.2),layout='constrained')
        axes[0,0].set_ylabel('FM gain (dB re 1 MHz/V)')
        axes[1,0].set_ylabel('FM phase (degrees)')
        for j,name in enumerate(bands):
            plots[name]=axes[:,j]
        figures.append((filename,fig,axes))
    for name,(full,trim,seeds) in BANDS.items():
        ax0,ax1=plots[name]
        for tag,bounds,degree,reps in [
            ('nominal',full,1,[1,2,3]),('constant',full,0,[1,2,3]),
            ('trim',trim,1,[1,2,3]),('rep1',full,1,[1]),('rep2',full,1,[2]),('rep3',full,1,[3]),
            ('frequency_holes',full,1,[1,2,3]),
        ]:
            area = d[d.f.between(*bounds)]
            train = averages(area[area['repeat'].isin(reps)])
            valid = averages(area[area['repeat']==4])
            if tag=='frequency_holes':
                # Hold out every fourth sampled frequency *and* all of repeat 4.
                test = train.index[2::4]
                train = train.drop(test)
                valid = valid[valid.index.isin(test)]
            f,h = train.index.to_numpy(),train.to_numpy()
            poles,zeros,pred,bg = fit(f,h,seeds,degree)
            err = valid.to_numpy()-pred(valid.index.to_numpy())
            trend = np.polyfit((f-f.mean())/np.ptp(f),h,1)
            baseline=np.polyval(trend,(valid.index-f.mean())/np.ptp(f))
            checks.append(dict(band=name,variant=tag,n_train_f=len(f),n_test_f=len(valid),train_rms_MHz_V=rms(h-pred(f)),test_rms_MHz_V=rms(err),baseline_test_rms_MHz_V=rms(valid.to_numpy()-baseline),replicate_rms_MHz_V=rms((valid-train).dropna().to_numpy()) if tag!='frequency_holes' else np.nan))
            for kind,rows in [('pole',poles),('zero',zeros)]:
                for k in rows:
                    roots.append(dict(band=name,variant=tag,kind=kind,center_kHz=k.real,signed_full_width_kHz=2*k.imag))
            if tag=='nominal':
                freq = np.linspace(*bounds,1001)
                y = pred(freq); b = bg(freq)
                for k,v,t in zip(freq,y,b):
                    curves.append(dict(band=name,frequency_hz=k*1000,fit_real_MHz_V=v.real, fit_imag_MHz_V=v.imag, background_real_MHz_V=t.real,background_imag_MHz_V=t.imag))
                fit_angle = np.unwrap(np.angle(y))
                for ax,transform in zip((ax0,ax1),('db','phase')):
                    def values(x,v):
                        if transform=='db':
                            return 20*np.log10(abs(v))
                        guide=np.interp(x,freq,fit_angle)
                        return np.rad2deg(guide + np.angle(v*np.exp(-1j*guide)))
                    ax.plot(valid.index,values(valid.index,valid.to_numpy()),'.',alpha=.38,ms=2.5,color='.35',label='Held out, repeat 4')
                    ax.plot(f,values(f,h),'.',color='#2565a5',ms=2.5,label='Repeats 1–3')
                    ax.plot(freq,values(freq,y),'-',color='#ac3928',lw=1.25,label='Complex fit')
                    ax.grid(alpha=.23)
                titles={'50':'30–67 kHz broad structure','low':'67–99 kHz structure',
                        'cluster':'192–251 kHz cluster','550_detail':'503–582 kHz, seven poles',
                        '550':'503–582 kHz, two-pole approximation','850':'805–910 kHz coarse scout'}
                ax0.set_title(titles.get(name,name+' kHz'))
                ax1.set_xlabel('Drive frequency (kHz)')
        print(name, 'nominal', [q for q in checks if q['band']==name][0],flush=True)
    for filename,fig,axes in figures:
        axes[0,0].legend(fontsize=8,frameon=False)
        fig.savefig(OUT/(filename+'.png'),dpi=155)
        plt.close(fig)
    pd.DataFrame(roots).to_csv(OUT/'resonance_roots.csv',index=False)
    pd.DataFrame(checks).to_csv(OUT/'validation.csv',index=False)
    pd.DataFrame(curves).to_csv(OUT/'local_fit_curves.csv',index=False)

if __name__=='__main__':
    main()
