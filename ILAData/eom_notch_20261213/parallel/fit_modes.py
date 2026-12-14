"""Select residues of fixed, damped RP modes to improve the in-phase return on both shoulders.

All circuit frequencies are Hz. Positive real return gives disturbance rejection.
Inequalities on complex arcs guard gain and phase errors from the zero-gain state.
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, hstack, vstack, eye

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from validate import measured_plants, balanced_coefficients
from make_coefficients import integer_mode, response, Q17, header, simulate_adc

FS = 31.25e6
# Real pole corner frequencies and (oscillation kHz, damping FWHM kHz).
POLES = [np.exp(-2*np.pi*f*1e3/FS) for f in [12,32,53,620,1900]]
POLES += [np.exp(np.pi*(-bw+2j*fc)*1e3/FS) for fc,bw in
          [(40,48),(78,68),(105,75),(152,62),(175,20),(210,44),(236,47),(299,32),(367,100),(570,92)]]

def basis(f):
    z = np.exp(-2j*np.pi*f/FS)
    cols = [np.ones(len(f))]
    for p in POLES:
        h = (1-abs(p))/(1-p*z)
        if np.isreal(p):
            cols.append(h)
        else:
            hc = (1-abs(p))/(1-np.conj(p)*z)
            cols.extend([.5*(h+hc), .5j*(h-hc)])
    return np.column_stack(cols)

def design():
    plants = measured_plants()
    f0, u0 = plants['Dec 11 fitted grid']
    # Thin the grid for the solve. Keep all raw points for final independent checking.
    f, u = f0[::15],u0[::15]
    train = {k:v for k,v in plants.items() if k.startswith('Dec 11 rep') and not k.endswith('4')}
    for fi,ui in train.values():
        f,u = np.r_[f,fi],np.r_[u,ui]
    t=pd.DataFrame({'f':f,'u':u,'amp':abs(u),'fb':np.round(f/600.),'pb':np.round(np.angle(u,deg=True)/12.)})
    t=t.loc[t.groupby(['fb','pb']).amp.idxmax()]
    f,u=t.f.to_numpy(),t.u.to_numpy()
    plant_basis = u[:,None]*basis(f)
    n=plant_basis.shape[1]
    A,B=[],[]
    def limit(m,b):
        A.append(np.asarray(m).reshape(-1,n).real); B.append(np.broadcast_to(b,(len(A[-1]),)))
    # Half plane Re(L) >= -0.38 in sector guarantees distance > 0.5
    # for up to +2 dB gain error. Add angular samples to cover the arc.
    for sign in [-1,0,1]:
        angle = sign*(np.deg2rad(10.)+2*np.pi*f*20e-9)
        limit(-plant_basis*np.exp(1j*angle[:,None]), .385)
    # Keep residual response in the winding below 0.19 nominal with .5 kHz drift.
    mask=(f>=204500)&(f<=225500)
    for phase in np.arange(12)*np.pi/6:
        limit(plant_basis[mask]*np.exp(1j*phase), .177)
    fe=np.r_[np.arange(0,31e3,500),np.geomspace(31e3,FS/2,500)]
    b=basis(fe)
    for phase in np.arange(12)*np.pi/6:
        limit(b*np.exp(1j*phase),np.interp(fe,[0,25000,60000,190e3,300e3,600e3,800e3,1.3e6,FS/2],[.36,.65,1.8,3,3,1.2,.7,.18,.12]))
    # Below the measured plant, preserve the earlier controller's complex gain.
    # Without this, a solver can hide a full phase winding below 30 kHz.
    lf = fe <= 15e3
    _, *previous = balanced_coefficients()
    previous_low = 1.0293*response(fe[lf],*previous)
    for phase in np.arange(16)*np.pi/8:
        rot = np.exp(1j*phase)
        limit(b[lf]*rot, np.real(previous_low*rot)+.15*abs(previous_low))
    # Through the unmeasured handoff allow lead and restrict lag against the existing setting.
    transition = (fe > 15e3) & (fe <= 30e3)
    href=1.0293*response(fe[transition],*previous)
    relative=b[transition]/href[:,None]
    limit(-relative, -.7)
    limit(relative, 2.6)
    limit(1j*relative-np.tan(np.deg2rad(8))*relative, 0.)  # no more than 8 degrees lag
    limit(-1j*relative-np.tan(np.deg2rad(52))*relative, 0.)
    # Weighted hinge loss: reward positive in-phase loop gain up to target.
    fo=np.r_[np.arange(30e3,204e3,1500),np.arange(226e3,580e3,2250)]
    bo=basis(fo)*np.interp(fo,f0,u0)[:,None]
    target=np.interp(fo,[30e3,50e3,130e3,175e3,204e3,226e3,300e3,550e3],[1.7,1.3,.85,.65,.18,.18,.65,.2])
    w=np.interp(fo,[30e3,55e3,100e3,180e3,200e3,225e3,300e3,570e3],[1,2.5,1.5,.8,.5,.8,1.2,.1])
    base=csr_matrix(np.row_stack(A)); targets=csr_matrix(-bo.real)
    matrix=vstack([hstack([base,csr_matrix((base.shape[0],len(fo)))]),hstack([targets,-eye(len(fo))])])
    sol=linprog(np.r_[np.zeros(n),w],A_ub=matrix,b_ub=np.r_[np.concatenate(B),-target],
                bounds=[(-3.2,3.2)]*n+[(0,None)]*len(fo),method='highs')
    assert sol.success, sol.message
    return sol.x[:n]

def map_filter(solution, calibration):
    # Split common gain between the RP and the FALC for DAC headroom.
    c=solution/calibration
    modes=[]; j=1
    for p in POLES:
        coeff=c[j];j+=1
        if p.imag:
            coeff=complex(coeff,c[j]);j+=1
        if coeff!=0:
            modes.append(integer_mode(p,coeff*(1-abs(p))))
    direct=c[0]-1
    frac=min(30,int(np.floor(np.log2((Q17-1)/abs(direct)))))
    di=round(direct*2**frac)
    assert (8192*(1+abs(di/2**frac))+sum(m[-1]*2**m[5] for m in modes))*512<2**35-256
    return modes,di,frac

if __name__=='__main__':
    c=np.loadtxt(HERE/'residues.csv') if '--reuse' in sys.argv else design()
    gain=2.5
    modes,di,frac=map_filter(c,gain)
    f=np.arange(3e4,800001.,25)
    h=response(f,modes,di,frac)
    pd.DataFrame(dict(frequency_hz=f,rp_real=h.real,rp_imag=h.imag)).to_csv(HERE/'candidate_response.csv',index=False)
    np.savetxt(HERE/'residues.csv',c,header='electrical V/V basis weights (multiply by 1/FALC nominal gain for the RP); basis in fit_modes.py')
    (HERE/'controller_modes.svh').write_text('// Generated by fit_modes.py for the custom actuator stopband.\n'+header(modes,di,frac).split('\n',1)[1])
    if '--rtl' in sys.argv:
        simulate_adc(modes, di, frac, HERE)
    import validate
    validate.HERE=HERE
    print(validate.compare({'new notch':lambda f:response(f,modes,di,frac)},measured_plants()).to_string(index=False))
    print(pd.read_csv(HERE/'validation_noise.csv').query('low_kHz==50 and high_kHz==300'))
