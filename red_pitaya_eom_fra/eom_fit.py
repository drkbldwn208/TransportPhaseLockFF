"""Fit conjugate pole/zero pairs to complex optical FM response over a local band."""
import numpy as np
from scipy.optimize import least_squares


def fit_modes(frequency_hz, response_hz_per_v, pole_hz, zero_hz, width_hz=600.0,
              delay_s=0.0, sigma_hz_per_v=None):
    """Fit H(j2πf) using complex residuals and a constant complex background.

    Supply one starting frequency for each pole pair and each zero pair.
    Width is the initial f0/Q in Hz; the signed zero damping is unconstrained
    across zero, so an optical antiresonance can be nonminimum phase. A known
    cable/background delay may be supplied. Fitted widths describe factors of
    the model; the optical gain's observed half-power widths can differ.
    """
    f = np.asarray(frequency_hz, dtype=float)
    h = np.asarray(response_hz_per_v, dtype=complex)
    p0 = np.atleast_1d(np.asarray(pole_hz, dtype=float))
    z0 = np.atleast_1d(np.asarray(zero_hz, dtype=float))
    if f.ndim != 1 or h.shape != f.shape or not np.all(np.isfinite(f) & np.isfinite(h)):
        raise ValueError("Pass equal-length arrays of valid frequency and complex response.")
    if np.any(f <= 0) or np.unique(f).size < 4 * len(p0) + 3:
        raise ValueError("More distinct positive frequency points are needed for this fit.")
    if len(p0) == 0 or p0.shape != z0.shape or width_hz <= 0 or not np.isfinite(delay_s):
        raise ValueError("Provide matched pole/zero starting frequencies and a positive linewidth.")
    fc = (f.max()+f.min())/2
    span = np.ptp(f)
    sigma = np.ones_like(f) if sigma_hz_per_v is None else np.asarray(sigma_hz_per_v, dtype=float)
    if sigma.shape != f.shape or not np.all(np.isfinite(sigma) & (sigma > 0)):
        raise ValueError("Point uncertainties must be finite, positive and match the frequencies.")
    weights = np.median(sigma) / sigma
    delay = np.exp(-2j*np.pi*(f-fc)*delay_s)
    scale = np.median(abs(h))
    if scale <= 0:
        raise ValueError("Response amplitude must be resolved.")

    def model(parameters):
        shape = delay.copy()
        for pf, pw, zf, zw in parameters.reshape(-1, 4):
            fp, fz = fc + pf*span, fc + zf*span
            # Evaluate (f0²-f²) in factored form, preserving small detunings.
            shape *= ((fz-f)*(fz+f) + 1j*zw*span*f) / ((fp-f)*(fp+f) + 1j*pw*span*f)
        x = weights * shape
        gain = np.vdot(x, weights*h) / np.vdot(x, x)
        return gain * shape, gain

    def residual(parameters):
        err = weights * (model(parameters)[0] - h) / scale
        return np.r_[err.real, err.imag]

    seed = np.column_stack(((p0-fc)/span, np.full(len(p0), width_hz/span),
                            (z0-fc)/span, np.full(len(p0), width_hz/span)))
    if not np.all(np.isfinite(seed)) or np.any(abs(seed[:, [0, 2]]) >= 0.5) or width_hz >= 2*span:
        raise ValueError("Place seeds inside the fit band, with initial widths smaller than twice its span.")
    lower = np.tile([-0.5, 1e-8, -0.5, -2], len(p0))
    upper = np.tile([0.5, 2, 0.5, 2], len(p0))
    solution = least_squares(residual, seed.ravel(), bounds=(lower, upper), max_nfev=3000)
    if not solution.success:
        raise RuntimeError(solution.message)
    predicted, gain = model(solution.x)
    modes = []
    for pf, pw, zf, zw in solution.x.reshape(-1, 4):
        modes.append(dict(pole_hz=fc+pf*span, pole_width_hz=pw*span,
                          zero_hz=fc+zf*span, signed_zero_width_hz=zw*span))
    return dict(modes=modes, predicted_hz_per_v=predicted, residual_hz_per_v=h-predicted,
                background_gain_hz_per_v=gain, delay_s=delay_s,
                touches_fit_bound=bool(np.any(solution.active_mask)))
