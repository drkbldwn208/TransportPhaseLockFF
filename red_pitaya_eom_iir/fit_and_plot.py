"""Fit the 298 kHz mode and evaluate the fixed-point filter on the measured optical plant."""
import csv
import sys
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from design import ROOT, response
sys.path.insert(0, str(ROOT.parent/'red_pitaya_eom_fra'))
from eom_fit import fit_modes

def read_pass(path, label=None):
    groups = {}
    with path.open() as src:
        for r in csv.DictReader(src):
            if label and r['scan_pass'] != label:
                continue
            if r['valid']=='True' and int(r['repeat'])>1:
                groups.setdefault(float(r['frequency_hz']), []).append(complex(
                    float(r['fm_real_hz_per_v']), float(r['fm_imag_hz_per_v'])))
    return {f:np.mean(h) for f,h in groups.items()}

def align(left,right):
    f=np.array(sorted(left.keys() & right.keys()))
    return f,np.array([left[x] for x in f]),np.array([right[x] for x in f])

def main(doublet_csv,forward_csv,backward_csv):
    f,a,b=align(read_pass(forward_csv),read_pass(backward_csv))
    band=(f>=290000-1)&(f<=310000+1)
    fit_results=[]
    for name,h in [('forward',a),('reverse',b),('mean',(a+b)/2)]:
        fit=fit_modes(f[band],h[band],[298000],[296000],1500)
        assert not fit['touches_fit_bound']
        fit_results.append(dict(scan=name,**fit['modes'][0],
                            rms_hz_per_v=np.sqrt(np.mean(abs(fit['residual_hz_per_v'])**2))))
    with (ROOT/'fit_298k.csv').open('w') as out:
        w=csv.DictWriter(out,fit_results[0]); w.writeheader(); w.writerows(fit_results)
    d,ha,hb=align(read_pass(doublet_csv,'fine_forward'),read_pass(doublet_csv,'fine_backward'))
    fig,axes=plt.subplots(2,2,figsize=(11,6),sharex='col',layout='constrained')
    for col,(hz,h) in enumerate([(d,(ha+hb)/2),(f,(a+b)/2)]):
        eq=response(hz)*np.exp(-2j*np.pi*hz*80e-9)
        for ax,fn in zip(axes[:,col],(lambda v:abs(v)/1e6,lambda v:np.angle(v,deg=True))):
            ax.plot(hz/1e3,fn(h),'.',label='Optical measurement')
            ax.plot(hz/1e3,fn(h*eq),'x',label='Predicted with IIR (80 ns core)')
            if col==1: ax.plot(f[band]/1e3,fn(fit['predicted_hz_per_v']),'--',lw=1,color='0.4',label='Plant fit')
            ax.grid(alpha=.23)
        axes[1,col].set_xlabel('Drive frequency (kHz)')
    axes[0,0].set_title('Doublet'); axes[0,1].set_title('New resonance')
    axes[0,0].set_ylabel('Optical FM gain (MHz/V)'); axes[1,0].set_ylabel('FM phase (degrees)')
    axes[0,1].legend(fontsize=8)
    fig.savefig(ROOT/'predicted_compensation.png',dpi=180)
    print(fit_results)
    for hz,h in [(d,(ha+hb)/2),(f,(a+b)/2)]:
        ix=np.argmax(abs(h)); print(hz[ix],abs(h[ix])/1e6,abs(h[ix]*response(hz[ix]))/1e6)
    grid=np.arange(1000,600001);db=20*np.log10(abs(response(grid)));print('max boost dB',db.max(),grid[db.argmax()])
if __name__=='__main__':
    main(*map(Path, sys.argv[1:]))
