"""Fast cavity intensity correlations on a stationary segment of a Dy SR shot.

Compare a dynamical bright electronic polarization with its static susceptibility,
holding the motional grating fixed. Frequencies are in Hz (pump minus resonance).
All spectra of fractional intensity are one-sided. The detector routine handles
the rate covariance to leading order in its variance, and the coherent baseline
at the specified observed count rate. Run: python dy_g2.py
"""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import welch
from scipy.integrate import cumulative_trapezoid

from detector_response import detector_curves

OUT = Path(__file__).resolve().parent
PRIOR = OUT.parent / 'cavity_ramp_20261209'
BIN_S = 4 / 245.76e6
DEAD_S = 22e-9
RATE_HZ = 2e6
LIVE_PER_SHOT_S = 0.004
SHOTS = 100
TEST_RMS = 0.10
TEST_CORNER_HZ = 30e6


def pump_fm_spectrum():
    """Use the same two relative-beat captures and 1 MHz low pass as the SR study."""
    saved = OUT / 'pump_fm_spectrum.npz'
    if not saved.exists():
        sys.path.insert(0, str(PRIOR))
        from noise_input import capture_paths, frequency_noise_hz, SAMPLE_RATE_HZ
        spectra = []
        for path in capture_paths():
            f_hz, psd = welch(frequency_noise_hz(path), fs=SAMPLE_RATE_HZ,
                              nperseg=32768)
            spectra.append(psd)
        np.savez_compressed(saved, frequency_hz=f_hz, fm_psd_hz2_per_hz=np.mean(spectra, axis=0))
    with np.load(saved) as data:
        return data['frequency_hz'], data['fm_psd_hz2_per_hz']


# Matrix for (cavity field a, collective bright polarization p), in da/dt = 2π M a
# notation. Only the polarization is coherently pumped, as for a transverse pump.
# Mean field normalized to a0=1. G includes the normal standing-wave overlap 1/2.
G_HZ = 24e3 * np.sqrt(50_000 * 0.5)
ATOM = -1 / (4*np.pi * 89.3e-6) - 1j*20e6
COUPLING = -1j * G_HZ
CAVITY = -220e3 + 1j*(-10e6 - (G_HZ**2 / ATOM).imag)
M = np.array([[CAVITY, COUPLING], [COUPLING, ATOM]])
MEAN_POLARIZATION = -CAVITY / COUPLING


def response(f_hz, eliminate):
    """Field response to common laser FM and to additive polarization drive.

    FM drives both detunings; an independent complex drive enters only p.
    In the eliminated case set dp/dt=0 including its drive and steady-state term.
    """
    atomic_den = -ATOM if eliminate else 1j*f_hz - ATOM
    cavity_den = 1j*f_hz - CAVITY - COUPLING**2 / atomic_den
    fm = 1j * (1 + COUPLING*MEAN_POLARIZATION/atomic_den) / cavity_den
    polarization_drive = COUPLING / (atomic_den * cavity_den)
    return fm, polarization_drive


def frequency_edges(refine=1):
    """Resolve the polariton linewidths and the measured low-frequency noise."""
    poles = np.linalg.eigvals(M)
    edges = [np.arange(0, 1e6, 1000/refine), np.arange(1e6, 40e6, 20e3/refine),
             np.arange(40e6, 160e6, 100e3/refine), [160e6]]
    for pole in poles:
        center = abs(pole.imag)
        edges.append(np.arange(center-300e3, center+300e3, 2000/refine))
    return np.unique(np.concatenate(edges))


def spectral_weights(refine=1):
    """Variance per frequency cell for each optical model and fluctuation drive."""
    edges = frequency_edges(refine)
    df_hz = np.diff(edges)
    f_hz = (edges[1:] + edges[:-1])/2
    fm_f_hz, fm_psd = pump_fm_spectrum()
    # Isolate fast, previously characterized technical noise from shot-scale motion.
    fm_integral = cumulative_trapezoid(fm_psd, fm_f_hz, initial=0)
    band_edges = np.clip(edges, 30e3, 1e6)
    fm_power = np.diff(np.interp(band_edges, fm_f_hz, fm_integral))
    fm_var, seeded_var = [], []
    for eliminate in (False, True):
        plus_fm, plus_seed = response(f_hz, eliminate)
        minus_fm, minus_seed = response(-f_hz, eliminate)
        # Real laser FM has conjugate sidebands. Circular complex seed has independent sidebands.
        fm_var.append(abs(plus_fm + minus_fm.conj())**2 * fm_power)
        seeded_var.append((abs(plus_seed)**2 + abs(minus_seed)**2)
                          / (1+(f_hz/TEST_CORNER_HZ)**2) * df_hz)
    # Same physical seed in both systems: set its strength only once, in the explicit model.
    seeded_var = np.array(seeded_var) * TEST_RMS**2 / np.sum(seeded_var[0])
    return f_hz, np.array([*fm_var, *seeded_var])


def binned_optical(f_hz, var, lag_bins):
    # Both times are averaged over one histogram bin, giving a triangular lag kernel.
    covariance = np.cos(2*np.pi*(lag_bins*BIN_S)[:, None]*f_hz)
    return (covariance * np.sinc(f_hz*BIN_S)**2) @ var.T


def make_plot(lag_ns, baseline, extra, ideal, peak, uncertainty):
    colors = ['#00669a', '#c65b19']
    labels = ['Dynamic electronic polarization', 'Electronic state eliminated']
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.0), layout='constrained')
    fig.suptitle('What a single photon counter could resolve in the Dy cavity', fontsize=17)
    a, b, c, d = axes.ravel()
    a.axhline(1, color='0.65', lw=1)
    a.plot(lag_ns[:9], baseline[:9], 'o-', color='0.25', ms=4,
           label='Coherent light, either optical model')
    a.fill_betweenx([0, 1.09], 0, 22, color='0.90', zorder=-2, label='22 ns dead time')
    a.set(xlabel='Lag (ns)', ylabel='Detected $g^{(2)}$', ylim=(-.035, 1.09),
          xlim=(-3, 131), title='A   Recovery with 16.28 ns bins')
    a.legend(fontsize=8, loc='lower right')

    for i in (0, 1):
        style = '-' if i == 0 else '--'
        b.plot(lag_ns/1000, 100*extra[i], style, c=colors[i], lw=2.4-i*.8, label=labels[i])
        c.plot(lag_ns/1000, 100*extra[i+2], style, c=colors[i], lw=1.7, label=labels[i])
    b.set(xlabel='Lag (µs)', ylabel='Excess above detector baseline (%)', xlim=(0, 2.0),
          title='B   Measured laser noise, 30 kHz–1 MHz')
    b.legend(fontsize=8)
    ins = b.inset_axes([.60, .16, .36, .33])
    ins.plot(lag_ns/1000, 1e6*(extra[0]-extra[1]), color='#582278')
    ins.set(xlim=(0, 1.5), title='Difference (ppm)')
    ins.title.set_fontsize(8)
    ins.tick_params(labelsize=7)
    ins.axhline(0, c='0.7', lw=.6)
    c.set(xlabel='Lag (µs)', ylabel='Excess above detector baseline (%)', xlim=(0, 1.2),
          title='C   Hypothetical broadband polarization noise')
    c.plot(lag_ns/1000, 100*ideal[:,2], ':', lw=.9, color='0.5',
           label='Dynamic, bins only (ideal detector)')
    c.legend(fontsize=8, loc='lower right')
    c.text(.99,.95,'10% optical intensity RMS in dynamic model', transform=c.transAxes,
           fontsize=8, ha='right', va='top')
    nshots = np.geomspace(10, 1e5, 220)
    sigma = 1/np.sqrt(nshots*LIVE_PER_SHOT_S*BIN_S*RATE_HZ**2)
    d.loglog(nshots, 100*sigma, color='#252525', label='Counting error per lag (1σ)')
    d.axhline(100*peak[1], color='#6c4b85', lw=1.6, label='Broadband test: model separation')
    d.axhline(100*peak[0], color='#27805c', lw=1.6, label='Laser noise: model separation')
    d.plot(SHOTS,100*uncertainty,'o',color='0.2')
    d.annotate(f'{SHOTS} shots: {100*uncertainty:.2f}%',(SHOTS,100*uncertainty),
               xytext=(6,7),textcoords='offset points',fontsize=8)
    d.set(xlabel='Number of 4 ms shots at 2 Mcps', ylabel='Per-lag contrast (%)',
          title='D   Counting precision and peak model separation')
    d.legend(fontsize=8, loc='center right')
    for ax in (b,c):
        ax.axhline(0, c='0.7', lw=.7)
    for ax in axes.ravel():
        ax.grid(alpha=.22)
        ax.spines[['top','right']].set_visible(False)
    fig.savefig(OUT/'dy_g2_comparison.png', dpi=175)
    plt.close(fig)


def main():
    f_hz, var = spectral_weights()
    lag_bins = np.arange(128)
    lag_ns = lag_bins * BIN_S * 1e9
    assert np.allclose(response(0, False), response(0, True), rtol=1e-12, atol=0)
    assert max(np.linalg.eigvals(M).real) < 0
    ideal = binned_optical(f_hz, var, lag_bins)
    fine_f, fine_var = spectral_weights(refine=2)
    fine = binned_optical(fine_f, fine_var, lag_bins)
    # Compare the scientific observable as well as each model's excess.
    assert np.max(abs(fine-ideal)) < 5e-6
    assert np.max(abs((fine[:,0]-fine[:,1])-(ideal[:,0]-ideal[:,1]))) < 2e-8
    baseline, extra = detector_curves(f_hz, var, lag_bins, BIN_S, DEAD_S, RATE_HZ)
    trusted = (lag_bins >= 3) & (lag_ns < 2000)
    delta = np.stack([extra[0]-extra[1], extra[2]-extra[3]])
    indices = np.flatnonzero(trusted)[np.argmax(abs(delta[:, trusted]), axis=1)]
    peak = abs(delta[np.arange(2), indices])
    uncertainty = 1/np.sqrt(SHOTS*LIVE_PER_SHOT_S*RATE_HZ**2*BIN_S)
    make_plot(lag_ns, baseline, extra, ideal, peak, uncertainty)
    np.savetxt(OUT/'dy_g2_curves.csv', np.column_stack([lag_ns, baseline,
               (baseline + extra).T, ideal+1]), delimiter=',', fmt='%.10g', comments='',
               header='lag_ns,coherent_detected,fm_full_detected,fm_elim_detected,'
               'seed_full_detected,seed_elim_detected,fm_full_optical_binned,'
               'fm_elim_optical_binned,seed_full_optical_binned,seed_elim_optical_binned')
    print('Modes (MHz), field HWHM (kHz):', [(abs(v.imag)/1e6,-v.real/1e3) for v in np.linalg.eigvals(M)])
    print('Optical fractional intensity RMS (FM full, FM elim, test full, test elim)', np.sqrt(var.sum(axis=1)))
    print('At lag 3 in ns:', lag_ns[3], 'baseline:', baseline[3], 'excesses:', extra[:,3])
    print('Peak detectable differences, magnitude; lags in ns:', peak, lag_ns[indices])
    print('1-sigma counting benchmark', uncertainty, 'nominal single-bin 3-sigma shots', (3*uncertainty/peak)**2*SHOTS)
    print('Detection threshold for seeded full-model RMS (3 sigma, one optimal lag):',
          TEST_RMS*np.sqrt(3*uncertainty/peak[1]))
    print('Detector baseline, first five bins:', baseline[:5])
    print('Max spectral grid refinement error:', abs(fine-ideal).max())


if __name__ == '__main__':
    main()
