"""Intrinsic optical pair correlation of one weakly driven collective Dy dipole.

Atoms are pinned, have identical effective coupling g0/sqrt(2), and are driven
in the single bright polarization mode. This is a weak-drive Tavis–Cummings
benchmark. It excludes atomic recoil, multilevel Raman pathways and other
motional modes. The drive scale cancels from the normalized pair probability.
"""
import numpy as np
import matplotlib.pyplot as plt
from dy_g2 import OUT, M, G_HZ, BIN_S, DEAD_S, RATE_HZ, frequency_edges, binned_optical
from detector_response import detector_curves


def pair_modes(atom_number):
    """Weak-drive conditional cavity amplitude after detection of one cavity photon."""
    h1 = 1j*M  # rotating-frame H/h in Hz, with field and optical-coherence loss
    cavity_hz, atom_hz = np.diag(h1)
    spin_factor = np.sqrt(2*(1 - 1/atom_number))
    h2 = np.array([[2*cavity_hz, np.sqrt(2)*G_HZ, 0],
                   [np.sqrt(2)*G_HZ, cavity_hz+atom_hz, spin_factor*G_HZ],
                   [0, spin_factor*G_HZ, 2*atom_hz]])
    one = -np.linalg.solve(h1, [0, 1.0])
    two = -np.linalg.solve(h2, [0, one[0], spin_factor*one[1]])
    # Annihilate a cavity photon in the steady two-excitation wavefunction.
    post_click = np.array([np.sqrt(2)*two[0], two[1]]) / one[0]
    eigen_hz, basis = np.linalg.eig(h1)
    amplitudes = basis[0] * np.linalg.solve(basis, (post_click - one) / one[0])
    # Retain the same static two-photon response in the eliminated model.
    # Slaving p to a after the click leaves one exponential for field relaxation.
    effective_hz = cavity_hz - G_HZ**2 / atom_hz
    return [(eigen_hz, amplitudes),
            (np.array([effective_hz]), np.array([post_click[0] / one[0] - 1]))]


def pair_excess(lag_s, modes):
    freq_hz, amp = modes
    recovery = np.exp(-2j*np.pi*abs(lag_s[...,None])*freq_hz) @ amp
    return 2*recovery.real + abs(recovery)**2


def main():
    modes = pair_modes(50_000)
    lag_bins = np.arange(124)
    lag_s = lag_bins * BIN_S
    # Leading-order pair cumulant: g²−1 = 2 Re sum(c exp(−i 2π ν |τ|)).
    # Its one-sided cosine spectrum is allowed to be signed for quantum light.
    # The weak pair correction to the detector renewal solution assumes connected
    # factorial cumulants of order >=3 negligible. Coherent recovery is unchanged.
    # Integrate each frequency cell analytically; do not approximate narrow poles.
    edges = frequency_edges()
    f_centers = (edges[1:] + edges[:-1])/2
    # Spectrum above 160 MHz contributes negligibly to bins after the dead time.
    optical, weights = [], []
    offsets = (np.arange(256)+0.5)/256 * 2 - 1
    bin_weights = 1-abs(offsets)
    for freq_hz, amp in modes:
        optical.append(np.average(pair_excess(lag_s[:,None]+offsets*BIN_S, (freq_hz,amp)),
                                  axis=1, weights=bin_weights))
        pole = -2j*np.pi*freq_hz
        # Integral of 4 * cosine transform of the pair excess. Unwrap the
        # complex logarithms to integrate continuously across resonances.
        def log_on_grid(z):
            return np.log(abs(z))+1j*np.unwrap(np.angle(z),axis=0)
        plus = log_on_grid(pole[None,:]+2j*np.pi*edges[:,None])
        minus = log_on_grid(pole[None,:]-2j*np.pi*edges[:,None])
        weights.append(np.real(np.diff(plus-minus,axis=0) @ (-4*amp/(2j*np.pi))))
    base, det = detector_curves(f_centers, weights, lag_bins, BIN_S, DEAD_S, RATE_HZ)
    # Compare independent time and frequency calculations of the optical curve.
    spec = binned_optical(f_centers,np.array(weights),lag_bins)
    assert np.max(abs(spec[3:]-np.array(optical).T[3:])) < 1e-7
    assert max(abs(pair_modes(np.inf)[0][1])) < 1e-12
    print('Raw zero-lag g2-1:', pair_excess(np.array(0.),modes[0]))
    print('Peak bin-averaged intrinsic contrast for lag >=48.8 ns:', max(abs(optical[0][3:])))
    print('Peak detected signal :: peak dynamic-static difference (lag >=48.8 ns):',
          max(abs(det[0,3:])), max(abs((det[0]-det[1])[3:])))
    fig,ax = plt.subplots(figsize=(8.9,3.75),layout='constrained')
    styles = [('#00669a','-','Dynamic collective dipole'),
              ('#c65b19','--','Static electronic susceptibility, including saturation')]
    for i,(color,style,label) in enumerate(styles):
        ax.plot(lag_s*1e6, 1e6*det[i], style, lw=1.6, color=color,label=label)
    ax.axhline(0,c='.55',lw=.8)
    ax.set(xlim=(0,1.4),xlabel='Lag (µs)',ylabel='Excess over coherent detector baseline (ppm)',
           title='Intrinsic electronic saturation in a weakly driven 50,000-atom bright mode')
    ax.grid(alpha=.22)
    ax.legend(frameon=False,fontsize=9)
    fig.savefig(OUT/'intrinsic_pair.png',dpi=175)
    np.savetxt(OUT/'intrinsic_pair.csv', np.column_stack([lag_s*1e9,base,*optical,*det]),
               delimiter=',',fmt='%.10g',comments='',
               header='lag_ns,coherent_detected,full_optical_excess,static_optical_excess,full_detected_excess,static_detected_excess')


if __name__ == '__main__':
    main()
