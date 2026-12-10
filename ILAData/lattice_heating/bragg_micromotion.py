"""How a 100 kHz, ±10% depth drive affects Bragg signals of a 10 Er lattice.

One 162Dy atom in the q=0 ground state of an ideal 741 nm standing wave. Elastic
light Bragg intensity at 2k is proportional to |<exp(2ikx)>|^2. After sudden
release, a long ballistic time of flight maps plane-wave populations to peaks.
The two observables use different measurements. Neglect interactions, site
inhomogeneity, finite detection bandwidth, and recoil from the probe.
"""
from pathlib import Path

import numpy as np
from scipy.linalg import eigh, schur

from ten_percent_drive import DEPTH_ER, MODULATION, RECOIL_HZ


def observables(states, sin2):
    """One row per sample; column n>0 is the even combination of ±2n ħk."""
    prob_even = abs(states)**2
    density_2k = 1 - 2*np.einsum('ti,ij,tj->t', states.conj(), sin2, states).real
    # At q=0 the density is even, so <exp(2ikx)> is real.
    return np.column_stack((density_2k**2, prob_even[:, 0], prob_even[:, 1]/2,
                            prob_even[:, 2]/2, np.angle(states[:, 1]*states[:, 0].conj())))


def results(steps=160, n_states=12):
    # Even plane waves in a lattice V/E_r = s sin²(kx).
    n = np.arange(n_states)
    sin2 = .5*np.eye(n_states) - .25*(np.eye(n_states,k=1)+np.eye(n_states,k=-1))
    sin2[0, 1] = sin2[1, 0] = -np.sqrt(2)/4
    energies, bands = eigh(np.diag(4*n**2) + DEPTH_ER*sin2)
    ground = bands[:, 0]
    dt_s = 1/(100e3*steps)
    half = (bands*np.exp(-1j*np.pi*dt_s*(energies-energies[0])*RECOIL_HZ)) @ bands.T
    depth_eigenvalues, rotation = eigh(sin2)
    from_depth = half @ rotation
    to_depth = rotation.T @ half
    drive_phase = -2j*np.pi*dt_s*DEPTH_ER*RECOIL_HZ*MODULATION*depth_eigenvalues

    def step(wavefunction, oscillator):
        return (from_depth*np.exp(drive_phase*oscillator)) @ (to_depth @ wavefunction)

    sine = np.sin(2*np.pi*(np.arange(steps)+.5)/steps)
    evolution = [np.eye(n_states)]
    for value in sine:
        evolution.append(step(evolution[-1], value))
    cycle = evolution[-1]
    np.testing.assert_allclose(cycle.conj().T @ cycle, np.eye(n_states), atol=1e-11)
    _, modes = schur(cycle, output='complex')
    # Floquet mode adiabatically connected to the ground band at zero drive.
    driven = modes[:, np.argmax(abs(ground @ modes)**2)]
    periodic = np.asarray(evolution[:-1]) @ driven

    # A physical preparation includes a small coherent ringing from the ramp.
    # Start at t=0 with a rising sine and a 100 µs raised-cosine turn-on.
    ramp_steps = steps*10
    state = ground.copy()
    for j in range(ramp_steps):
        envelope = .5*(1-np.cos(np.pi*(j+.5)/ramp_steps))
        state = step(state, envelope*sine[j % steps])
    # Forty undamped plateau cycles beginning immediately after the ramp.
    plateau = []
    for _ in range(40):
        plateau.append(np.asarray(evolution[:-1]) @ state)
        state = cycle @ state
    ramped = np.concatenate(plateau)

    # Interference of the zero and +2 ħk momentum orders for unknown release phase.
    mutual = abs(np.mean(periodic[:, 0].conj()*periodic[:, 1]))
    normalized_coherence = mutual/np.sqrt((abs(periodic[:, 0])**2).mean()*
                                          (abs(periodic[:, 1])**2).mean())
    return (observables(ground[None,:], sin2)[0], observables(periodic, sin2),
            observables(ramped, sin2), normalized_coherence)


def harmonic_amplitude(trace):
    n = len(trace)
    return 2*abs(np.exp(-2j*np.pi*np.arange(n)/n) @ trace)/n


def plot(static, periodic):
    import matplotlib.pyplot as plt
    fig, (a,b) = plt.subplots(1,2,figsize=(10,4.1), layout='constrained')
    fig.suptitle('Coherent micromotion during a 100 kHz lattice-depth drive',
                 fontsize=14, weight='semibold')
    # Repeat a period to display the phase relation at ordinary time in µs.
    traces = np.vstack((periodic, periodic, periodic[:1]))
    time_us = 10*np.arange(len(traces))/len(periodic)
    for col, color, name in [(0,'#ac541f','Elastic Bragg intensity at 2k'),
                             (2,'#14637c','Atoms in each ±2 ħk peak'),
                             (1,'#6a7a67','Atoms in zero momentum')]:
        a.plot(time_us, 100*(traces[:,col]/static[col]-1), color=color,
               lw=1.9, label=name)
    a.set(ylabel='Change relative to static value (%)', title='Bragg intensity and release populations')
    a.legend(loc='upper center', ncol=1, fontsize=8, frameon=False, bbox_to_anchor=(.50,-.20))
    b.plot(time_us, 1000*(traces[:,4]-static[4]), lw=2, color='#14637c')
    b.set(ylabel='Relative phase (mrad)', title='Phase of first momentum order relative to zero')
    for ax in (a,b):
        ax.set(xlabel='Time within steady drive (µs)', xlim=(0,20))
        ax.axhline(0,color='#3e4d51',lw=.7,alpha=.5)
        ax.spines[['top','right']].set_visible(False)
        ax.grid(alpha=.2)
    fig.supxlabel('¹⁶²Dy at 741 nm    •    ±10% of 10 Eᵣ    •    uniform one-dimensional lattice, q = 0',
                  fontsize=10, color='#495966')
    fig.savefig(Path(__file__).with_suffix('.png'),dpi=175)
    plt.close(fig)


if __name__ == '__main__':
    static, periodic, ramped, coherence = results()
    _, finer, _, _ = results(steps=320, n_states=16)
    names = ['Elastic Bragg intensity factor at 2k', 'P0', 'P(+2 ħk)',
             'P(+4 ħk)', 'phase of first order vs zero (rad)']
    np.testing.assert_allclose(harmonic_amplitude(periodic),harmonic_amplitude(finer),
                               rtol=1e-4, atol=1e-9)
    for j, name in enumerate(names):
        print(f'{name}: static {static[j]:.10g}, periodic min/max '
              f'{periodic[:,j].min():.10g}/{periodic[:,j].max():.10g}, '
              f'100 kHz peak {harmonic_amplitude(periodic[:,j]):.8g}, '
              f'100 µs ramp + plateau min/max {ramped[:,j].min():.10g}/{ramped[:,j].max():.10g}')
    print(f'Random release phase, normalized momentum-order coherence {coherence:.9f}')
    plot(static, periodic)
