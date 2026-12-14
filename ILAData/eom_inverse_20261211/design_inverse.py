"""Fit a causal, gain-limited inverse of the measured optical FM resonances.

The correction sample rate is 31.25 MS/s. Complex pole pairs correspond to
damped oscillators; their real drive weights are fitted to the complex FRA.
The broadband optical phase lag is left in the plant. Repeat 4 is held out.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import signal
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parent
FS_HZ = 31_250_000.
MAX_GAIN = 2.65  # maximum useful sinusoidal boost, about 8.5 dB

def scan():
    rows = pd.read_csv(next((ROOT/'raw').glob('*.csv')))
    rows['hz'] = rows.frequency_hz.round().astype(int)
    rows['gain'] = (rows.fm_real_hz_per_v + 1j * rows.fm_imag_hz_per_v) / 1e6
    rows = rows[rows.valid & rows.gain.notna()]
    train = rows[rows['repeat'] < 4].groupby('hz').gain.agg(['mean','count'])
    test = rows[rows['repeat'] == 4].groupby('hz').gain.mean()
    # At least two independent training captures.
    return train[train['count'] >= 2]['mean'], test

def background(f_hz, plant):
    # Fit the observed smooth gain and propagation phase to off-resonance anchors.
    use = (f_hz % 5000 == 0) & (f_hz <= 900_000)
    for lo,hi in [(65000,100000),(150000,255000),(280000,340000),
                  (370000,415000),(515000,620000),(825000,899000)]:
        use &= ~((f_hz>=lo) & (f_hz<=hi))
    def line(x,y,scale):
        return least_squares(lambda p: (p[0]+p[1]*x[use]-y[use])/scale,
                             [np.median(y[use]),0],loss='soft_l1').x
    ga = line(np.log10(f_hz/200e3),20*np.log10(abs(plant)),1.)
    ph = line((f_hz-200e3)/1e3,np.angle(plant,deg=True),5.)
    def target(hz):
        db=ga[0]+ga[1]*np.log10(hz/200e3)
        deg=ph[0]+ph[1]*(hz-200e3)/1e3
        return 10**(db/20)*np.exp(1j*np.deg2rad(deg))
    return target, ga, ph

def modes(f_hz, centres_khz, widths_khz):
    poles = np.exp(np.pi*(-widths_khz + 2j*centres_khz)*1000/FS_HZ)
    z = np.exp(-2j*np.pi*np.asarray(f_hz)[:,None]/FS_HZ)
    # Subtract the DC value of each mode so the complete correction has DC gain 1.
    slow = 1/(1-z*poles) - 1/(1-poles)
    mirror = 1/(1-z*poles.conj()) - 1/(1-poles.conj())
    box = (np.sinc(f_hz/FS_HZ)/np.sinc(f_hz/(4*FS_HZ)))**2
    scale = (1-abs(poles))
    return np.hstack([slow+mirror,1j*(slow-mirror)]) * np.tile(scale,2)*0.5*box[:,None]

def achievable_target(khz):
    # This target retains the measured right-half-plane zero, and trades
    # response near the two deep nulls for attainable voltage headroom.
    def section(center, zero_width, pole_width):
        z, p = 0.5*zero_width, 0.5*pole_width
        return (((z+1j*khz)**2 + center**2)/((p+1j*khz)**2+center**2)
                *(center**2+p*p)/(center**2+z*z))
    return (section(219.43,-8.68,18.) * section(220.44,0.40,3.4)
            * section(167.80,1.11,2.9))

def fit_equalizer(train):
    hz = train.index.to_numpy()
    plant = train.to_numpy()
    target,_,_ = background(hz,plant)
    plant = plant / target(hz)
    # Sixteen modes follow measured optical zeros. The last two broad modes
    # give the fit freedom to trade amplitude for phase on the shoulders.
    # Broaden the narrowest inverse poles to limit voltage gain.
    centres=np.array([77.23,79.73,89.61,167.80,173.65,208.57,210.86,217.39,
                      219.43,220.44,236.86,294.08,296.18,535.52,541.15,555.73,197.,230.])
    widths=np.array([1.41,2.77,3.42,2.9,0.75,1.19,2.50,12.97,
                     18.,3.4,2.79,1.10,1.6,3.5,1.7,3.0,13.,7.])
    matrix = modes(hz,centres,widths)
    weights = np.ones(len(hz))
    for lo,hi,w in [(155,185,1.8),(185,204,2.3),(204,215,2.0),(215,230,1.2),(288,305,1.8)]:
        weights[(hz>=lo*1000)&(hz<=hi*1000)] = w
    # Each frequency bin represents an interval. Limit the disproportionate
    # weight of the 50 Hz spacing relative to the 500 Hz shoulder scans.
    weights *= np.sqrt(np.clip(np.gradient(hz)/250., 0.25, 4))
    # Work in complex gain, including the fully wound phase near 220 kHz.
    a = matrix * (weights*plant)[:,None]
    # Where the fitted plant necessarily winds, taper the requested gain. The
    # range is an engineering choice and can be varied independently of fitting.
    khz=hz/1000
    desired=achievable_target(khz)
    # Prefer phase recovery on the high-gain side (207–213 kHz). This is a
    # finite-band design weight; the stable filter achieves only part of it.
    desired*=np.exp(1j*np.deg2rad(90)*np.exp(-0.5*((khz-211.5)/7.5)**2))
    b = weights * (desired-plant)
    cluster=(khz>=195)&(khz<=247)
    cap=np.maximum(0.35,abs(desired[cluster])+0.10)
    net=matrix[cluster] * plant[cluster,None]
    # Guard between measured tones, and outside the measurement band.
    grid_hz=np.unique(np.r_[np.arange(1000,1_000_001,250),
                            np.arange(150_000,245_001,50),np.geomspace(1e6,FS_HZ/2,75)])
    guard=modes(grid_hz,centres,widths)
    # Prevent the inverse from creating its own narrow notches in otherwise
    # useful bands. The lower envelope relaxes only at measured optical peaks.
    raw_guard = abs(np.interp(grid_hz, hz, plant))
    floor = np.clip(0.60 / np.maximum(raw_guard, 0.05), 0.095, 0.63)
    # Normalize sampling of the guard grid so a deep, narrow null cannot demand
    # more DAC voltage than the experimental headroom.
    def residual(c):
        e=a@c-b
        boost=abs(1+guard@c)
        composite=plant[cluster]+net@c
        return np.r_[e.real,e.imag,4*np.maximum(0,boost-MAX_GAIN),
                     3*np.maximum(0,abs(composite)-cap),8*np.maximum(0,floor-boost),0.10*c]
    def jacobian(c):
        eq=1+guard@c
        slope=(eq.conj()[:,None]*guard).real/np.maximum(abs(eq)[:,None],1e-10)
        comp=plant[cluster]+net@c
        dcomp=(comp.conj()[:,None]*net).real/np.maximum(abs(comp)[:,None],1e-10)
        return np.vstack([a.real,a.imag,4*slope*(abs(eq)>MAX_GAIN)[:,None],
                          3*dcomp*(abs(comp)>cap)[:,None],-8*slope*(abs(eq)<floor)[:,None],0.10*np.eye(a.shape[1])])
    c0=np.linalg.lstsq(np.vstack([a.real,a.imag]), np.r_[b.real,b.imag],rcond=None)[0]
    coeff=least_squares(residual,c0,jac=jacobian,max_nfev=100).x
    return centres,widths,coeff

def to_sos(centres,widths,c):
    # Compute numerator roots from the well-conditioned parallel state matrix.
    # Expanding the high-order polynomial in z would lose precision.
    p=np.exp(np.pi*(-widths+2j*centres)*1000/FS_HZ)
    n=len(p)
    r=(1-abs(p))*(c[:n]+1j*c[n:])
    dry=1-np.sum((r/(1-p)).real)
    high=dry+np.sum(r.real)
    pp=np.r_[p,p.conj()]
    rr=np.r_[r,r.conj()]/2
    zeros=np.linalg.eigvals(np.diag(pp)-np.outer(pp*rr,np.ones(len(pp)))/high)
    # Choose positive-frequency roots and explicitly pair conjugates to real
    # coefficients (numerical eigenvalue routines may break exact conjugacy).
    pairs=zeros[zeros.imag>1e-8]
    real=zeros[abs(zeros.imag)<=1e-8].real
    return signal.zpk2sos(np.r_[pairs,pairs.conj(),real],pp,high)

def main():
    train,test=scan()
    centres,widths,c=fit_equalizer(train)
    sos=to_sos(centres,widths,c)
    pd.DataFrame(sos,columns='b0 b1 b2 a0 a1 a2'.split()).to_csv(ROOT/'inverse_sos.csv',index=False,float_format='%.17g')
    pd.DataFrame({'center_kHz':centres,'width_kHz':widths,'real_weight':c[:len(c)//2],'imag_weight':c[len(c)//2:]}).to_csv(ROOT/'design_modes.csv',index=False)
    target,ga,ph=background(train.index.to_numpy(),train.to_numpy())
    hz=test.index.to_numpy()
    eq=1+modes(hz,centres,widths)@c
    _,s=signal.sosfreqz(sos,worN=hz,fs=FS_HZ)
    box=(np.sinc(hz/FS_HZ)/np.sinc(hz/(4*FS_HZ)))**2
    assert np.max(abs(eq-(1+box*(s-1))))<1e-7
    for lo,hi in [(30,105),(155,185),(205,215),(207,214),(215,230),(200,245),(288,305),(515,570),(580,900)]:
        use=(hz>=1000*lo)&(hz<=1000*hi)
        h=test.to_numpy()[use]/target(hz[use])
        for name,v in [('before',h),('after',h*eq[use])]:
            db=20*np.log10(abs(v)); ang=np.angle(v,deg=True)
            print(lo,hi,name,'peak dB, RMS dB, RMS deg',np.round([db.max(),np.sqrt(np.mean(db**2)),np.sqrt(np.mean(ang**2))],2))
    print('background',ga,ph)
    for f in [167800,172000,174250,207600,209750,213000,215000,217000,219500,220500,225750,298000,555000]:
        i=np.argmin(abs(hz-f)); h=test.iloc[i]/target(hz[i]); print(hz[i], 'raw',np.round([20*np.log10(abs(h)),np.angle(h,deg=True)],2),'eq',np.round([20*np.log10(abs(eq[i])),np.angle(eq[i],deg=True)],2),'result',np.round([20*np.log10(abs(eq[i]*h)),np.angle(eq[i]*h,deg=True)],2))
if __name__=='__main__':
    main()
