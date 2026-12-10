"""Axial excitation from a deterministic ±10% depth modulation in a 10 Er lattice.

Run with Python, NumPy, SciPy and Matplotlib. A single 162Dy atom starts in
the 741 nm lattice ground band at q=0. The scalar optical potential is
V(x,t)=10 Er [1+0.1 w(t) sin(2 pi f t)] sin(k x)^2. Ignore interactions,
technical noise, shaking, spontaneous emission and dissipation. Populations
refer to bands of the unmodulated lattice. Turn-off leaves the static lattice on.
"""
from pathlib import Path
import sys

import numpy as np
from scipy.linalg import eigh, schur

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyze_lattice_heating import RECOIL_HZ

DEPTH_ER = 10.0
MODULATION = 0.10
EDGE_S = 100e-6
HOLD_S = 100e-6
PULSES_S = (0.5e-3, 1e-3, 2e-3)


def static_bands(n_bands):
    """At q=0, depth modulation couples only even cosine states."""
    n = np.arange(30)
    sin2 = .5*np.eye(len(n)) - .25*(np.eye(len(n), k=1) + np.eye(len(n), k=-1))
    sin2[0, 1] = sin2[1, 0] = -np.sqrt(2)/4
    energy_er, states = eigh(np.diag(4*n**2) + DEPTH_ER*sin2)
    states = states[:, :n_bands]
    gaps_hz = (energy_er[:n_bands] - energy_er[0])*RECOIL_HZ
    return gaps_hz, states.T @ sin2 @ states


def simulate(sample_rate_hz, n_bands):
    # Batch all scenarios, with a shared time grid and independent quantum states.
    gaps_hz, sin2 = static_bands(n_bands)
    frequencies_hz = (gaps_hz[1], gaps_hz[3], 100e3)
    cases = [(freq, pulse, edge) for freq in frequencies_hz for pulse in PULSES_S
             for edge in (0., EDGE_S)]
    dt_s = 1/sample_rate_hz
    t_s = np.arange(round((max(PULSES_S)+HOLD_S)*sample_rate_hz)+1)*dt_s
    midpoint_s = t_s[:-1]+dt_s/2
    drive = np.zeros((len(midpoint_s), len(cases)))
    for col, (freq, pulse, edge) in enumerate(cases):
        if edge == 0:
            envelope = (midpoint_s < pulse).astype(float)
        else:
            edge_fraction = np.clip(np.minimum(midpoint_s, pulse-midpoint_s)/edge, 0, 1)
            envelope = .5*(1 - np.cos(np.pi*edge_fraction))
        drive[:, col] = MODULATION * envelope * np.sin(2*np.pi*freq*midpoint_s)

    # Symmetric split-step evolution with an exact exponential of the depth
    # operator at each midpoint. Only time discretization and band truncation
    # approximate the dynamics within the model.
    eigenvalues, rotation = eigh(sin2)
    free_half = np.exp(-1j*np.pi*gaps_hz*dt_s)
    drive_angle = -2j*np.pi*DEPTH_ER*RECOIL_HZ*dt_s*eigenvalues
    state = np.zeros((len(cases), n_bands), dtype=complex)
    state[:, 0] = 1
    excited = np.zeros((len(t_s), len(cases)))
    for step, fractional_modulation in enumerate(drive, start=1):
        depth_basis = (state*free_half) @ rotation
        depth_basis *= np.exp(fractional_modulation[:, None]*drive_angle)
        state = (depth_basis @ rotation.T)*free_half
        excited[step] = np.sum(abs(state[:, 1:])**2, axis=1)
    np.testing.assert_allclose(np.sum(abs(state)**2, axis=1), 1, atol=2e-9, rtol=0)
    for j, (_, duration_s, _) in enumerate(cases):
        np.testing.assert_allclose(excited[round(duration_s*sample_rate_hz),j],
                                   excited[-1,j], atol=2e-9, rtol=0)
    return t_s, cases, excited


def report(cases, excited):
    gaps, sin2 = static_bands(12)
    for j in (1, 2, 3):
        rabi_hz = MODULATION*DEPTH_ER*RECOIL_HZ*abs(sin2[j, 0])
        print(f'{gaps[j]/1e3:.3f} kHz weak-drive Rabi frequency {rabi_hz:.3f} Hz; '
              f'ground-to-band pi pulse {500/rabi_hz:.3f} ms')
    print('drive_kHz  duration_ms  edge_us  peak_Pexc  final_Pexc')
    for j, (freq, duration_s, edge_s) in enumerate(cases):
        print(f'{freq/1e3:9.3f}  {duration_s*1e3:11.1f}  {edge_s*1e6:7.0f}  '
              f'{excited[:, j].max():.8g}  {excited[-1, j]:.8g}')


def periodic_drive_bound(steps_per_cycle, n_bands):
    """Bound excitation after an integer number of identical 100 kHz cycles.

    The atom starts in static band zero. A sudden gate starts the sine at its
    ascending zero crossing. There are no phase resets or envelope ramps.
    """
    dt_s = 1/(100e3*steps_per_cycle)
    gaps_hz, sin2 = static_bands(n_bands)
    depth_eigenvalues, rotation = eigh(sin2)
    free_half = np.exp(-1j*np.pi*gaps_hz*dt_s)
    # Each column tracks a distinct initial basis state through one full cycle.
    cycle = np.eye(n_bands, dtype=complex)
    for k in range(steps_per_cycle):
        fraction = MODULATION*np.sin(2*np.pi*(k+.5)/steps_per_cycle)
        kick = np.exp(-2j*np.pi*dt_s*DEPTH_ER*RECOIL_HZ*fraction*depth_eigenvalues)
        depth_basis = rotation.T @ (free_half[:, None]*cycle)
        cycle = free_half[:, None] * (rotation @ (kick[:, None]*depth_basis))
    np.testing.assert_allclose(cycle.conj().T @ cycle, np.eye(n_bands), atol=3e-11)
    # A unitary matrix has diagonal complex Schur form and orthonormal modes.
    diagonal, modes = schur(cycle, output='complex')
    eigenvalues = np.diag(diagonal)
    np.testing.assert_allclose(diagonal, np.diag(eigenvalues), atol=3e-11)
    weights = abs(modes[0, :])**2
    # Ground-state return amplitude after N cycles is sum_j w_j exp(i N a_j).
    # The largest phasor can lose at most the sum of all the others to cancellation.
    largest_weight = weights.max()
    upper_bound = 1 - max(0., 2*largest_weight - 1)**2
    excited_after_100 = 1 - abs(np.sum(weights*eigenvalues**100))**2
    return largest_weight, upper_bound, excited_after_100


def plot(t_s, cases, excited):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import LogLocator, NullFormatter

    fig, (on_res, off_res, compare) = plt.subplots(
        1, 3, figsize=(13.0, 4.4), layout='constrained',
        gridspec_kw={'width_ratios': [1.05, 1.1, 1.1]})
    fig.suptitle('Atomic response to a ±10% sinusoidal modulation of lattice depth',
                 fontsize=15, weight='semibold')
    teal, orange = '#126078', '#b55423'
    gaps_hz, _ = static_bands(12)
    show = t_s <= 1.1e-3
    t_ms = t_s[show] * 1e3
    for edge, col, label in [(0., teal, 'Sudden gating'), (EDGE_S, orange, '100 µs edges')]:
        j = cases.index((gaps_hz[1], 1e-3, edge))
        on_res.plot(t_ms, 100*excited[show, j], label=label, c=col, lw=1.8)
        j = cases.index((100e3, 1e-3, edge))
        p_ppm = 1e6*excited[show, j]
        # At 100 kHz the fast oscillations obscure one another on a full-pulse
        # plot. Display the full excursion in successive 10 µs windows.
        nwin = round(10e-6/(t_s[1]-t_s[0]))
        n = len(t_ms)//nwin*nwin
        times = t_ms[:n].reshape(-1,nwin).mean(1)
        windows = p_ppm[:n].reshape(-1,nwin)
        off_res.fill_between(times, windows.min(1), windows.max(1), color=col, alpha=.23, lw=0)
        off_res.plot(times, windows.max(1), color=col, lw=1.1)
        ix = [cases.index((f, 1e-3, edge)) for f in (gaps_hz[1], gaps_hz[3], 100e3)]
        xpos = np.arange(3) + (-.09 if edge == 0 else .09)
        compare.scatter(xpos, 100*excited[-1,ix], color=col, s=46, label=label, zorder=3)
    for ax in (on_res, off_res):
        ax.axvspan(1,1.1,color='#7e8b95',alpha=.14,lw=0)
        ax.axvline(1,color='#616e79',lw=.8,ls=':')
        ax.set_xlim(0,1.1)
        ax.set_xlabel('Time (ms)')
        ax.set_xticks([0,.25,.5,.75,1])
    on_res.set(title='17.42 kHz resonant drive', ylabel='Excited population (%)', ylim=(-3,103))
    off_res.set(title='100 kHz off-resonant drive', ylabel='Excited population (ppm)', ylim=(-3,103))
    off_res.annotate('Drive off', xy=(1.02,90), xytext=(.68,98), fontsize=9,
                     color='#4a5966', arrowprops=dict(arrowstyle='->',color='#4a5966',lw=.9))
    on_res.legend(frameon=False, fontsize=9, loc='upper left')
    compare.set(yscale='log', ylabel='Excited population (%)', title='After a 1 ms pulse',
                xlabel='Drive frequency (kHz)', ylim=(1e-8,2.5e2), xlim=(-.44,2.44))
    compare.set_xticks(range(3),labels=['17.42','85.78','100'])
    compare.yaxis.set_major_locator(LogLocator(base=10, numticks=7))
    compare.yaxis.set_minor_formatter(NullFormatter())
    for ax in (on_res, off_res, compare):
        ax.spines[['top','right']].set_visible(False)
        ax.grid(alpha=.18)
    fig.supxlabel('¹⁶²Dy at 741 nm    •    10 Eᵣ mean depth    •    q = 0 ground state    •    populations projected onto the static lattice bands',
                  fontsize=10, color='#4a5966')
    fig.savefig(Path(__file__).with_suffix('.png'), dpi=175)
    plt.close(fig)


if __name__ == '__main__':
    t, cases, population = simulate(8e6, 12)
    report(cases, population)
    # Test both timestep and the number of propagated even bands. The smallest
    # final population (~3e-10) remains resolvable at either timestep.
    for fs_hz, n_bands in [(16e6, 12), (8e6, 8)]:
        _, _, check = simulate(fs_hz, n_bands)
        np.testing.assert_allclose(population[-1],check[-1],atol=0,rtol=5e-4)
    weight, bound, _ = periodic_drive_bound(320, 12)
    j = cases.index((100e3, .001, 0.))
    for steps, bands in [(80, 12), (160, 12), (320, 8), (320, 18)]:
        _, other_bound, p100 = periodic_drive_bound(steps, bands)
        np.testing.assert_allclose(other_bound, bound, rtol=5e-4, atol=0)
        np.testing.assert_allclose(p100, population[-1, j], rtol=5e-4, atol=0)
    print(f'100 kHz periodic drive: dominant Floquet weight {weight:.8f}, '
          f'excited fraction at any integer number of cycles ≤ {bound*1e6:.2f} ppm')
    plot(t, cases, population)
