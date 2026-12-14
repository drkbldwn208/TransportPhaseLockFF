"""Iterative loop shaping with the measured complex responses and stable parallel modes.

The same analog FLI 9 circuit, mixer, and RP latency are folded into every plant.
Guard the return away from -1 by a different supporting line at each frequency.
Fit residues in composite gain units and scale them down for the RP DAC.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, eye, hstack, vstack

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / 'eom_notch_20261213'
sys.path[:0] = [str(OLD),str(OLD/'alternate'),str(OLD/'parallel')]
import verify_extra_sections as previous
from validate import measured_plants, OPT, gain_cap
import fit_modes as bank
from make_coefficients import response, Q17, simulate_adc, header

# The previous controller used 8 modes. Keep 4 simple real poles and
# add damped pole pairs near the knees of our desired sensitivity function.
REAL_KHZ = [6, 20, 90, 580, 1800]
PAIRS_KHZ = [(42,50),(69,38),(82,14),(95,21),(118,32),(146,50),(165,20),
             (174,8),(201,25),(221,29),(248,48),(282,52),(300,15),(351,66),
             (410,133),(526,105),(725,235)]
bank.POLES = [np.exp(-2*np.pi*f*1e3/bank.FS) for f in REAL_KHZ]
bank.POLES += [np.exp(np.pi*(-w+2j*f)*1e3/bank.FS) for f,w in PAIRS_KHZ]
GAIN = 3.0
ANGLES = np.exp(2j*np.pi*np.arange(12)/12)
BASE = previous.build_sections(previous.design()[0],previous.EXTRA)[:3]

def model_grid(plants, full=False):
    # Include the scatter of all dates in robustness checks. Downsample
    # the fitted frequency curve for optimization only.
    rows=[]
    for k,(f,h) in plants.items():
        stride=1 if full else (8 if 'grid' in k else (4 if 'shifted' in k else 1))
        rows.append((f[::stride], h[::stride]))
    f,h=[np.concatenate(ary) for ary in zip(*rows)]
    if full:
        return f,h
    # Keep the most constraining measurement in each small phase and frequency cell.
    tab=pd.DataFrame(dict(f=f,h=h,mag=abs(h),fbin=np.rint(f/400.),arg=np.rint(np.angle(h,deg=True)/6)))
    sel=tab.groupby(['fbin','arg']).mag.idxmax()
    return f[sel], h[sel]

def design(plants, emphasis, nsteps=10, initial=None):
    f,h = model_grid(plants)
    f0,h0 = plants['Dec 11 fitted grid']
    # The pure feedthrough handles the difference between 125 MS/s and the
    # averaged correction. Include its small residual in the final validation.
    B = bank.basis(f)*h[:,None]
    n=B.shape[1]
    phase_error = np.deg2rad(10)+2*np.pi*f*20e-9
    stop = (f >= 204.5e3)&(f <=225.5e3)
    constraints=[]
    def limit(matrix,b):
        constraints.append((matrix.real,np.broadcast_to(b,len(matrix))))
    def cap_abs(matrix,b):
        for direction in ANGLES:
            limit(matrix*direction, .965*b)
    cap_abs(B[stop], .179)
    # Constrain mixer-to-driver gain below the first measured optical point.
    # Leave no room for an unobserved full phase turn. Maintain lead above 15 kHz.
    fl=np.arange(0,30.1e3,500)
    bl=bank.basis(fl)
    minmag=np.interp(fl,[0,5e3,15e3,30e3],[.112,.104,.084,.068])
    maxmag=np.interp(fl,[0,10e3,30e3],[.65,.72,1.35])
    angle=np.deg2rad(np.interp(fl,[0,4e3,10e3,15e3,20e3,25e3,30e3],[-12,-11,-4,1,6,12,17]))
    limit(-bl,minmag*-1)
    limit(1j*bl*np.exp(-1j*angle[:,None]),0.)
    cap_abs(bl,maxmag)
    # Constrain voltage and gain above the leg with calibrated dynamics.
    fe = np.geomspace(30e3,15.6e6,650)
    be=bank.basis(fe)
    cap_abs(be,np.interp(fe,[30e3,100e3,400e3,650e3,800e3,1.1e6,2e6,15.6e6],
                         [1.35,2.8,3.,1.45,.95,.65,.35,.25]))
    # Variables for a piecewise-linear approximation to 1/|1+L|².
    fo=np.r_[np.arange(30e3,200e3,1250),np.arange(228e3,580e3,2000)]
    Bo=bank.basis(fo)*np.interp(fo,f0,h0)[:,None]
    psd=pd.read_csv(OPT/'measured_phase_psd.csv')
    weights=np.zeros(len(fo))
    for amount,(lo,hi) in zip(emphasis,[(30,50),(50,100),(100,160),(160,200),(228,300),(300,400),(400,580)]):
        use=(fo>=lo*1e3)&(fo<hi*1e3)
        p=np.asarray([psd.slow_train[abs(psd.frequency_hz-freq)<1000].mean() for freq in fo[use]])
        p=p**.55
        weights[use]=amount*p/p.sum()
    # Initial separating planes use a plausible return phase. Subsequent
    # iterations retangent them to the current 1+L, with angle bounded
    # so zero gain also lies on the admissible side of every constraint.
    if initial is None:
        start=lambda freq: 1.059*response(freq,*BASE)
    else:
        start=lambda freq:bank.basis(freq)@initial
    L=h*start(f)
    Lo=np.interp(fo,f0,h0)*start(fo)
    static=len(constraints)
    out=[]
    for it in range(nsteps):
        del constraints[static:]
        # Tangent to the clearance circle, valid for the full gain ramp.
        angle=np.clip(np.angle(1+L),-1.005,1.005)
        for sign in [-1,0,1]:
            limit(-B*np.exp(1j*(sign*phase_error-angle))[:,None],(np.cos(angle)-.514)/1.259)
        # Distance in the current direction is a lower bound to the true distance.
        angle_o=np.angle(1+Lo)
        proj=(Bo*np.exp(-1j*angle_o[:,None])).real
        mb=np.vstack([m for m,b in constraints]); rhs=np.concatenate([b for m,b in constraints])
        A=[hstack([csr_matrix(mb),csr_matrix((len(rhs),len(fo)))])]; b=[rhs]
        for d in [.60,.73,.83,.95,1.08,1.27,1.5,1.82,2.21,2.7,3.3,4.1,5.3,7.0]:
            # y >= 3/d² - 2*x/d³
            A.append(hstack([csr_matrix(-2*proj/d**3),-eye(len(fo))]))
            b.append(2*np.cos(angle_o)/d**3-3/d**2+np.zeros(len(fo)))
        sol=linprog(np.r_[np.zeros(n),weights],A_ub=vstack(A),b_ub=np.concatenate(b),
                    bounds=[(-4.5,4.5)]*n+[(0,None)]*len(fo),method='highs-ipm',
                    options={'ipm_optimality_tolerance':1e-7})
        if not sol.success:
            print(sol.message,flush=True)
            break
        c=sol.x[:n]
        L=B@c
        Lo=Bo@c
        metric=np.sum(weights/abs(1+Lo)**2)
        print(it,round(metric,5),round(np.min(abs(1+L)),3), np.round([20*np.log10(abs(1+Lo[np.argmin(abs(fo-k*1e3))])) for k in (30,50,80,100,130,160,250,275,300,350,400)],1),flush=True)
        out.append(c)
        if len(out)>2 and abs(prev-metric)<.00005:
            break
        prev=metric
    return np.array(out)

if __name__=='__main__':
    plants=measured_plants()
    weights={'low':[.28,.30,.17,.05,.1,.07,.03], 'upper':[.10,.14,.10,.045,.24,.30,.075],
             'mid':[.17,.25,.21,.08,.16,.1,.03]}
    key=sys.argv[1]
    results=design(plants,weights[key])
    np.savetxt(HERE/(key+'.csv'),results,delimiter=',')
