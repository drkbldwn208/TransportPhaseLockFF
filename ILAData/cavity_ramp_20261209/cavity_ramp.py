"""Standing-wave transverse pump, single q=0 orbital of Dy-162, sudden release.

All frequencies in Hz. Both detunings are pump minus resonance. Detuning
from the atom-shifted cavity is specified for the homogeneous normal phase.
cos(m k x) cos(n k z) modes use x along cavity and z along pump. Shifts from
the time-dependent atomic density and from common laser FM are included.

Run 'python cavity_ramp.py' in a Python environment with NumPy, SciPy and
Numba. Raw inputs are the two original NPZ files located by noise_input.py.
"""
from pathlib import Path
import argparse
import numpy as np
from scipy.constants import h, atomic_mass
from scipy.linalg import eigh
from scipy.optimize import brentq
from scipy.signal import resample_poly
from numba import njit, prange, set_num_threads, get_num_threads

from noise_input import SAMPLE_RATE_HZ, capture_paths, frequency_noise_hz

OUT = Path(__file__).resolve().parent
ER_HZ = h/(2*162*atomic_mass*(741e-9)**2)
N_ATOMS = 50_000
G0_HZ = 24_000.
ATOM_HZ = -20e6
SHIFTED_CAVITY_HZ = -10e6
HWHM_HZ = 220_000.
RAMP_S = .005
HOLD_S = .001
TONE_HZ = 100_000.
N_SHOTS = 32


def cosine_basis(cutoff):
    n = np.arange(cutoff+1)
    cos_k = .5*(np.eye(n.size, k=1)+np.eye(n.size, k=-1))
    cos_k[0,1] = cos_k[1,0] = 1/np.sqrt(2)
    cos2_k = cos_k @ cos_k
    cos2_k[-1,-1] += .25  # projection of cos² includes the path through n=cutoff+1.
    return n, cos_k, cos2_k


def threshold_hz(cutoff, atom_hz=ATOM_HZ, shifted_hz=SHIFTED_CAVITY_HZ):
    """Static instability of the normal state using all retained pump bands."""
    n, cos_k, cos2_k = cosine_basis(cutoff)
    def feedback(depth_hz):
        energies, orbitals = eigh(np.diag(ER_HZ*n**2)-depth_hz*cos2_k)
        weights = abs(orbitals.T @ cos_k @ orbitals[:,0])**2
        susceptibility = np.sum(weights/(ER_HZ+energies-energies[0]))
        eta2 = depth_hz*G0_HZ**2/abs(atom_hz)
        return 2*N_ATOMS*eta2*susceptibility*abs(shifted_hz)/(shifted_hz**2+HWHM_HZ**2)-1
    return brentq(feedback, 0., 100*ER_HZ)


def momentum_operators(cutoff):
    n, cos_k, cos2_k = cosine_basis(cutoff)
    x, z = np.meshgrid(n, n, indexing='ij')
    keep = ((x+z)%2 == 0).ravel()
    x = x.ravel()[keep]
    z = z.ravel()[keep]
    recoil = (x*x+z*z).astype(float)
    ops = [np.kron(np.eye(len(n)),cos2_k), np.kron(cos2_k,np.eye(len(n))), np.kron(cos_k,cos_k)]
    matrices = np.array([a[keep][:,keep] for a in ops])
    # Sparse row list with entries of pump cos², cavity cos², and their cos*cos overlap.
    support = np.any(matrices!=0, axis=0)
    neighbors = np.full((len(x), support.sum(axis=1).max()), -1, dtype=np.int64)
    coeff = np.zeros((*neighbors.shape, 3))
    for i, mask in enumerate(support):
        j = np.flatnonzero(mask)
        neighbors[i,:len(j)] = j
        coeff[i,:len(j)] = matrices[:,i,j].T
    indices = np.array([np.flatnonzero((x==a)&(z==b))[0] for a,b in [(0,0),(1,1),(0,2)]])
    return neighbors, coeff, recoil, indices


@njit(cache=True)
def moments(psi, neighbors, coeff):
    pump = cav = theta = 0.
    for i in range(len(psi)):
        for s in range(neighbors.shape[1]):
            j = neighbors[i,s]
            if j < 0:
                break
            density = (psi[i].conjugate()*psi[j]).real
            pump += coeff[i,s,0]*density
            cav += coeff[i,s,1]*density
            theta += coeff[i,s,2]*density
    return pump, cav, theta


@njit(cache=True)
def atom_step(psi, dt, neighbors, coeff, recoil, pump, cavity, interference):
    # Fourth-order exponential polynomial for H held at the midpoint (Hz).
    term = psi.copy()
    result = psi.copy()
    work = np.empty_like(psi)
    for power in range(1,5):
        for i in range(len(psi)):
            acc = recoil[i]*ER_HZ*term[i]
            for s in range(neighbors.shape[1]):
                j = neighbors[i,s]
                if j < 0:
                    break
                potential = pump*coeff[i,s,0]+cavity*coeff[i,s,1]+interference*coeff[i,s,2]
                acc += potential*term[j]
            work[i] = (-2j*np.pi*dt/power)*acc
        term, work = work, term
        result += term
    return result


@njit(cache=True)
def field_step(alpha, delta_hz, start_ss, end_ss, dt):
    # Exact damped cavity response for linearly changing stationary field and
    # constant midpoint detuning. This resolves phase lag without Euler instability.
    pdt = 2*np.pi*dt*(1j*delta_hz-HWHM_HZ)
    return end_ss + np.exp(pdt)*(alpha-start_ss) - (end_ss-start_ss)*np.expm1(pdt)/pdt


@njit(cache=True)
def propagate(fm_hz, vacuum_draws, seed, fs_hz, record_stride, depth_final, ramp_s, neighbors, coeff, recoil, indices, atom_hz=ATOM_HZ, shifted_hz=SHIFTED_CAVITY_HZ):
    bare_hz = shifted_hz + N_ATOMS*G0_HZ**2/(2*atom_hz)
    dt = 1/fs_hz
    nsteps = len(fm_hz)-1
    history = np.zeros((1+nsteps//record_stride, 8))
    photons = np.zeros(nsteps+1)
    psi = np.zeros(len(recoil), dtype=np.complex128)
    i00, i11, i02 = indices
    psi[i11] = seed
    psi[i00] = np.sqrt(1-abs(seed)**2)
    alpha = 0j
    bz, bx, theta = moments(psi, neighbors, coeff)
    ss0 = 0j
    h0 = bare_hz + fm_hz[0] - N_ATOMS*(G0_HZ**2/(atom_hz+fm_hz[0]))*bx
    for k in range(nsteps+1):
        if k%record_stride == 0:
            fields = history[k//record_stride]
            fields[0] = abs(alpha)**2
            fields[1] = theta
            fields[2] = abs(psi[i11])**2
            fields[3] = abs(psi[i02])**2
            fields[4] = np.dot(recoil, np.abs(psi)**2)
            fields[5] = abs(psi[i00])**2
            fields[6] = bx
            fields[7] = bz
        photons[k] = abs(alpha)**2
        if k==nsteps:
            break
        fm1 = fm_hz[k+1]
        fm_mid = .5*(fm_hz[k]+fm1)
        da_mid = atom_hz+fm_mid
        omega1 = np.sqrt(abs(atom_hz)*depth_final*min((k+1)*dt/ramp_s,1.))
        omega_mid = np.sqrt(abs(atom_hz)*depth_final*min((k+.5)*dt/ramp_s,1.))
        eta1 = G0_HZ*omega1/(atom_hz+fm1)
        # Predict density at the end for the field midpoint. Real lattice
        # potentials commute with position, so only kinetic phases change the
        # two density moments at first order. No extra self-consistency loop.
        psi_free = psi*np.exp((-2j*np.pi*dt*ER_HZ)*recoil)
        _, bx1, theta1 = moments(psi_free, neighbors, coeff)
        h1 = bare_hz+fm1 - N_ATOMS*(G0_HZ**2/(atom_hz+fm1))*bx1
        ss1 = N_ATOMS*eta1*theta1/(h1+1j*HWHM_HZ)
        a_mid = field_step(alpha, .75*h0+.25*h1, ss0, .5*(ss0+ss1), dt/2)
        interference = 2*omega_mid*G0_HZ/da_mid*a_mid.real
        if vacuum_draws.size:
            # Optional low-frequency radiation-force diffusion. The whole cloud
            # sees the same cavity vacuum quadrature. sigma*dW is an angle in rad.
            # Only the leading pump-cavity interference force is included.
            eta_rad_s = 2*np.pi*omega_mid*G0_HZ/da_mid
            sigma = eta_rad_s*np.sqrt(4*np.pi*HWHM_HZ)/(2*np.pi*np.hypot(.5*(h0+h1),HWHM_HZ))
            interference += sigma*vacuum_draws[k]/(2*np.pi*np.sqrt(dt))
        psi = atom_step(psi, dt, neighbors, coeff, recoil, omega_mid**2/da_mid,
                        G0_HZ**2/da_mid*abs(a_mid)**2, interference)
        bz, bx, theta = moments(psi, neighbors, coeff)
        h1 = bare_hz+fm1 - N_ATOMS*(G0_HZ**2/(atom_hz+fm1))*bx
        ss1 = N_ATOMS*eta1*theta/(h1+1j*HWHM_HZ)
        alpha = field_step(alpha, .5*(h0+h1), ss0, ss1, dt)
        h0, ss0 = h1, ss1
    return history, photons, abs(np.vdot(psi,psi).real-1)


@njit(cache=True, parallel=True)
def batch(noise, vacuum_draws, seeds, fs_hz, stride, depth, ramp_s, neighbors, coeff, recoil, indices, atom_hz=ATOM_HZ, shifted_hz=SHIFTED_CAVITY_HZ):
    traces = np.empty((len(seeds),1+(noise.shape[1]-1)//stride,8))
    photons = np.empty(noise.shape)
    norm_error = np.empty(len(seeds))
    for shot in prange(len(seeds)):
        traces[shot], photons[shot], norm_error[shot] = propagate(
            noise[shot], vacuum_draws[shot], seeds[shot], fs_hz, stride, depth, ramp_s, neighbors, coeff, recoil, indices, atom_hz, shifted_hz)
    return traces, photons, norm_error


def main(include_vacuum=False):
    set_num_threads(min(8,get_num_threads()))
    rng = np.random.default_rng(122609)
    fs = SAMPLE_RATE_HZ
    t = np.arange(round((RAMP_S+HOLD_S)*fs)+1)/fs
    stride = 8
    records = [frequency_noise_hz(path) for path in capture_paths()]
    # Disjoint shots sampled across both captures, with identical initial seed
    # in each trio. Noise is centered only once per complete capture.
    starts = np.linspace(0,min(map(len,records))-len(t),N_SHOTS//2,dtype=int)
    inputs = np.array([r[s:s+len(t)] for r in records for s in starts])
    rms_hz = np.sqrt(np.mean(inputs**2))
    seed = (rng.normal(size=N_SHOTS)+1j*rng.normal(size=N_SHOTS))/(2*np.sqrt(N_ATOMS))
    phases = rng.uniform(0,2*np.pi,N_SHOTS)
    depth = 1.1*threshold_hz(6)
    ops = momentum_operators(6)
    # Identical stochastic force for each matched trio. Omit it in the
    # baseline; --vacuum tests sensitivity of ordering to this ongoing seed.
    vacuum = rng.normal(size=(N_SHOTS,len(t)-1)) if include_vacuum else np.empty((N_SHOTS,0))
    drives = [np.zeros_like(inputs), inputs,
              np.sqrt(2)*rms_hz*np.sin(2*np.pi*TONE_HZ*t[None,:]+phases[:,None])]
    obs, photon_records = [], []
    for drive in drives:
        history, photons, errors = batch(drive, vacuum, seed, fs, stride, depth, RAMP_S, *ops)
        assert np.max(errors)<2e-5, np.max(errors)
        obs.append(history)
        photon_records.append(photons)
    filename = 'vacuum_results.npz' if include_vacuum else 'results.npz'
    np.savez_compressed(OUT/filename, obs=obs, t_s=t[::stride],
                        full_photon=np.asarray(photon_records,dtype='f4'),
                        sample_rate_hz=fs, noise_rms_hz=rms_hz, seed=seed, tone_phase=phases,
                        threshold_hz=depth/1.1, start_indices=starts)
    if include_vacuum:
        return
    # Compare clean and noisy releases on larger bases and halved timestep.
    for case in (0,1,2):
        test = drives[case][0]
        if case==1:
            padded = np.pad(test,128,mode='reflect')
            fine = resample_poly(padded,2,1)[256:256+2*(len(t)-1)+1]
        elif case==2:
            fine = np.sqrt(2)*rms_hz*np.sin(2*np.pi*TONE_HZ*np.arange(2*len(t)-1)/(2*fs)+phases[0])
        else:
            fine = np.zeros(2*len(t)-1)
        for method,fm,freq,cut in [('momentum',test,fs,8),('timestep',fine,2*fs,6)]:
            tr, _, err = propagate(fm,np.empty(0),seed[0],freq,stride*(2 if freq>fs else 1),depth,RAMP_S,*momentum_operators(cut))
            np.testing.assert_allclose(tr[-1,[0,2,4]], obs[case][0,-1,[0,2,4]], rtol=.01, atol=2e-5)
            assert err<2e-5
            print(case,method,'release n, P11, E/Er',tr[-1,[0,2,4]],
                  'change vs nominal',tr[-1,[0,2,4]]-obs[case][0,-1,[0,2,4]],'norm drift',err,flush=True)
    print('threshold and final pump depth in Er',depth/(1.1*ER_HZ),depth/ER_HZ,'FM rms Hz',rms_hz)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vacuum', action='store_true', help='Run the shared cavity-vacuum force sensitivity check')
    main(parser.parse_args().vacuum)
