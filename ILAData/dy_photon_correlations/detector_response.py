"""Nonparalyzable photon detector for a weakly fluctuating Poisson intensity.

Average over the random phase of each Fourier component, keeping terms linear
in its fractional intensity variance. The fixed comparison rate is the
observed count rate. Leading-edge jitter and afterpulsing are excluded.
"""

import numpy as np


def _triangle_cdf(x):
    """Integral of the unit-area bin-difference triangle on [-1, 1]."""
    left = np.clip(x + 1, 0, 1)
    right = np.clip(1 - x, 0, 1)
    return np.where(x < 0, 0.5 * left**2, 1 - 0.5 * right**2)


def detector_curves(frequency_hz, variance_weights, lag_bins, bin_s, dead_s,
                    rate_hz, steps_per_deadtime=64):
    """Return coherent baseline [lag] and excess [model, lag] in measured g².

    variance_weights[m,i] is the one-sided fractional intensity variance in
    frequency cell i, including its integration width. Sublinear sensitivity
    due to dead time, the recovery overshoot, and finite bins are included.
    The short-time solver assumes low detector occupancy (R * dead_s < 0.2).
    """
    f = np.asarray(frequency_hz, dtype=float)
    weights = np.atleast_2d(np.asarray(variance_weights, dtype=float))
    lag = np.abs(np.asarray(lag_bins)) * bin_s
    if f.ndim != 1 or weights.shape[1] != f.size or lag.ndim != 1:
        raise ValueError("Expected frequency cells, weights[model, cell], and lag bins.")
    if not (bin_s > 0 and dead_s > 0 and 0 < rate_hz * dead_s < 0.2):
        raise ValueError("Use positive bins and dead time, and detector occupancy below 0.2.")

    incident_hz = rate_hz / (1 - rate_hz * dead_s)
    omega = 2 * np.pi * f
    # D integrates a phasor over the preceding dead time. H maps a small
    # fractional incident-rate modulation to the detected-rate modulation.
    D = dead_s * np.sinc(f * dead_s) * np.exp(-0.5j * omega * dead_s)
    H = 1 / (1 + incident_hz * D)
    # Fractional mean incident-rate increase per unit variance needed to keep
    # the mean *detected* rate fixed when comparing different noise spectra.
    mean_adjustment = incident_hz * (D * H).real

    # At delays above 12 dead times the initial missed counts cease to
    # influence the conditional detection probability at this occupancy.
    short = lag < 12 * dead_s + bin_s
    baseline = np.ones(lag.size)
    excess = np.zeros((weights.shape[0], lag.size))
    far = np.flatnonzero(~short)
    far_weights = weights * np.abs(H)**2 * np.sinc(f * bin_s)**2
    for start in range(0, far.size, 128):
        idx = far[start:start + 128]
        excess[:, idx] = far_weights @ np.cos(omega[:, None] * lag[idx])
    if not np.any(short):
        return baseline, excess

    # q(t) is the mean rate conditional on a count at time zero, divided by
    # the observed rate. It vanishes before d. Subsequently a click occurs
    # with incident rate lambda(t) times the probability that the detector is
    # live: 1 - integral of the conditional click rate over the previous d.
    # q0, q1, q2 are the coherent, linear-phasor, and phase-averaged quadratic
    # terms in this equation. Only the last two depend on modulation frequency.
    m = int(steps_per_deadtime)
    if m < 4:
        raise ValueError("Resolve the recovery edge with at least four time steps.")
    dt_s = dead_s / m
    grid_size = int(np.ceil((lag[short].max() + bin_s) / dt_s))
    edge_s = np.arange(grid_size + 1) * dt_s
    center_s = 0.5 * (edge_s[:-1] + edge_s[1:])
    q0 = np.zeros(grid_size)
    correlation = np.zeros((weights.shape[0], grid_size))
    recent0 = 0.0
    recent1 = np.zeros(f.size, dtype=complex)
    recent2 = np.zeros(f.size)
    history1 = np.zeros((m, f.size), dtype=complex)
    history2 = np.zeros((m, f.size))
    step = incident_hz * dt_s
    denom = 1 + 0.5 * step

    for j in range(m, grid_size):
        slot = j % m
        old0, old1, old2 = q0[j - m], history1[slot], history2[slot]
        # Previous full bins, plus the two half bins at either endpoint.
        history0_term = step * (recent0 - 0.5 * old0)
        history1_term = step * (recent1 - 0.5 * old1)
        history2_term = step * (recent2 - 0.5 * old2)
        q0[j] = (incident_hz / rate_hz - history0_term) / denom
        phase = np.exp(1j * omega * center_s[j])
        q1 = (q0[j] * phase - history1_term) / denom
        integral1 = history1_term + 0.5 * step * q1
        q2 = (mean_adjustment * q0[j] - history2_term
              - (phase.conj() * integral1).real) / denom
        # A detected first event samples brighter source fluctuations more
        # often. Its stationary first-order rate phasor is H.
        pair_excess = q2 + (H.conj() * q1).real
        correlation[:, j] = np.einsum("mf,f->m", weights, pair_excess)
        recent0 += q0[j] - old0
        recent1 += q1 - old1
        recent2 += q2 - old2
        history1[slot] = q1
        history2[slot] = q2

    # Two bin times are uniform within their bins. The lag error therefore
    # has a triangular distribution. Fold negative separations about zero.
    centers = lag[short, None]
    folded_cdf = (_triangle_cdf((edge_s - centers) / bin_s)
                  + _triangle_cdf((edge_s + centers) / bin_s))
    window = np.diff(folded_cdf, axis=1)
    baseline[short] = window @ q0
    excess[:, short] = correlation @ window.T
    return baseline, excess
