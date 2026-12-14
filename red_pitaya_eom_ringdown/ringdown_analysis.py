"""Find coherent optical FM after the electrical drive switches off."""
import numpy as np
from scipy import optimize, signal


def _lockin(values, fs_hz, drive_hz, bin_samples, starts, off_sample, sample_offset=0.0):
    # Regress local DC and drift, in addition to signed cos/sin amplitudes.
    u = (np.arange(bin_samples) + .5) / bin_samples - .5
    phase = 2*np.pi*drive_hz*u*bin_samples/fs_hz
    basis = np.column_stack([np.ones(bin_samples), u, np.cos(phase), np.sin(phase)])
    chunks = values[starts[0]:starts[-1]+bin_samples].reshape(-1, bin_samples)
    coefficients = chunks @ np.linalg.pinv(basis).T
    centers_s = (starts + (bin_samples-1)/2 + sample_offset - off_sample) / fs_hz
    phasors = (coefficients[:, 2] - 1j*coefficients[:, 3]) * np.exp(-2j*np.pi*drive_hz*centers_s)
    return phasors, centers_s


def demodulate(pairs, meta, *, if_hz=2e6, beat_above_lo=True, adc_ranges_v=(1., 1.), cycles_per_bin=4):
    """Return complex peak FM in Hz/V at the drive pickoff and its normalized voltage.

    Phasor convention x(t) = Re[A(t) exp(+2πi f_drive t)], t=0 at digital gate-off.
    Each run is rotated/scaled by its *measured* late-burst electrical phasor.
    The unknown initial phase of the ~2 MHz IF drops out of the phase differences.
    A fixed differential analog delay remains physical. NaN FM bins indicate a
    local IF fade or an IF too close to the demodulator passband edge. Columns
    and ranges always follow physical IN1, IN2. Earlier records used IN1 for
    the mixer. Set meta["mixer_input"] to 2 for OUT2 → IN1 → OUT1 optical FRA wiring.
    """
    fs = float(meta["sample_rate_hz"])
    f = float(meta["frequency_hz"])
    n_pre, n_on = int(meta["pre_samples"]), int(meta["burst_samples"])
    off = n_pre + n_on
    ranges = np.asarray(adc_ranges_v, dtype=float)
    if ranges.shape != (2,) or not np.all(np.isfinite(ranges) & (ranges > 0)):
        raise ValueError("Set the physical IN1, IN2 jumper peak ranges in volts.")
    pairs = np.asarray(pairs)
    if pairs.shape != (meta["samples"], 2) or not np.isfinite(pairs).all():
        raise ValueError("Incomplete ADC pair record.")
    mixer_input = meta.get("mixer_input", 1)
    if mixer_input not in (1, 2):
        raise ValueError("Set mixer_input to physical input 1 or 2.")
    mixer_col = mixer_input - 1
    drive_col = 1 - mixer_col
    if not isinstance(beat_above_lo, (bool, np.bool_)):
        raise ValueError("Specify the sign of the beat relative to the mixer LO.")
    if int(cycles_per_bin) != cycles_per_bin or cycles_per_bin < 2:
        raise ValueError("Use at least two whole drive cycles per demodulation bin.")
    stop_hz = min(if_hz, fs/2-if_hz)
    if not np.isfinite(stop_hz) or 2*f >= .8*stop_hz:
        raise ValueError("The IF must leave room for separated modulation sidebands.")
    # Linear-phase FIR. Data within half a FIR of each end are excluded. This
    # bandwidth covers a drifting IF without admitting its negative image.
    pass_hz = .8*stop_hz
    taps, beta = signal.kaiserord(70, (stop_hz-pass_hz)/(fs/2))
    taps |= 1
    filt = signal.firwin(taps, (pass_hz + stop_hz)/2, fs=fs, window=("kaiser", beta))
    mixer_v = pairs[:, mixer_col] * (ranges[mixer_col]/8192)
    drive_v = pairs[:, drive_col] * (ranges[drive_col]/8192)
    sample = np.arange(len(pairs))
    z = signal.fftconvolve(2*mixer_v*np.exp(-2j*np.pi*if_hz/fs*sample), filt, mode="same")
    fm = np.angle(z[1:] * z[:-1].conj()) * fs / (2*np.pi*np.sinc(f/fs))
    if not beat_above_lo:
        fm *= -1
    m = round(cycles_per_bin*fs/f)
    # Align windows to the optical drive-off event. Ignore an FIR length at
    # record edges. The first post bin contains only post-gate samples.
    starts = np.arange(int(np.ceil((taps-off)/m)), (len(fm)-taps-off)//m) * m + off
    if len(starts) < 4:
        raise ValueError("Too few samples for the selected drive and bin length.")
    fm_hz, t_s = _lockin(fm, fs, f, m, starts, off, .5)
    elec_v, _ = _lockin(drive_v, fs, f, m, starts, off)
    # A long known on-window gives a clean, stable phase reference. Exclude
    # switching edges, including pipeline delay and analog settling.
    on = (t_s > -.7*n_on/fs) & (t_s < -.1*n_on/fs)
    if on.sum() < 2 or not np.any(t_s < -n_on/fs) or not np.any(t_s > 0):
        raise ValueError("Use longer pre, burst and post windows or fewer cycles per bin.")
    drive_phasor = np.mean(elec_v[on])
    level_v = np.abs(z)
    level_median = np.median(level_v[taps:-taps])
    flags = [name for name in ("adc1_rail", "adc2_rail") if meta.get(name, False)]
    if abs(drive_phasor) < 4*ranges[drive_col]/8192:
        flags.append("weak_drive")
    if level_median < 5*ranges[mixer_col]/8192:
        flags.append("weak_if")
    lower = starts[0]
    upper = starts[-1]+m
    levels = level_v[lower:upper].reshape(-1, m)
    local_fm = fm[lower:upper].reshape(-1,m)
    # Reject bins with sustained fades or IF leaving the usable passband.
    # Use both absolute and relative amplitude cuts so zero input is rejected.
    good = (np.percentile(levels, 2, axis=1) > max(.15*level_median, 3*ranges[mixer_col]/8192))
    good &= (np.percentile(abs(local_fm), 95, axis=1) + f < pass_hz)
    if not good.any():
        flags.append("no_valid_if_bins")
    optical = np.full_like(fm_hz, complex(np.nan,np.nan))
    electrical = np.full_like(elec_v, complex(np.nan,np.nan))
    if "weak_drive" not in flags and f"adc{drive_col + 1}_rail" not in flags:
        electrical[:] = elec_v/drive_phasor
        if not flags:
            optical[good] = fm_hz[good] / drive_phasor
    return dict(time_s=t_s, fm_hz_per_v=optical, drive_relative=electrical,
                drive_peak_v=abs(drive_phasor), if_peak_v=level_median, flags=flags,
                good_if_fraction=float(np.mean(np.isfinite(optical))))


def _mean_and_sem(rows):
    # SEM is the two-quadrature scatter of independent shots. Empty bins
    # remain NaN. A single shot cannot estimate repeat-to-repeat uncertainty.
    valid = np.isfinite(rows)
    n = valid.sum(axis=0)
    total = np.where(valid, rows, 0.).sum(axis=0)
    mean = np.full(rows.shape[1], complex(np.nan,np.nan))
    np.divide(total, n, out=mean, where=n>0)
    ss = np.where(valid, abs(rows-mean)**2, 0.).sum(axis=0)
    sem = np.full(len(n), np.nan)
    np.divide(ss, n*(n-1), out=sem, where=n>1)
    return mean, np.sqrt(sem), n


def coherent_average(shots):
    """Average *complex* phasors on the shared turn-off time axis before taking magnitude."""
    if not shots:
        raise ValueError("No shots to average.")
    t = shots[0]["time_s"]
    if not all(np.array_equal(t, shot["time_s"]) for shot in shots):
        raise ValueError("Average repetitions of the same drive frequency and timing.")
    fm = np.array([s["fm_hz_per_v"] for s in shots])
    drive = np.array([s["drive_relative"] for s in shots])
    mean, sem, n = _mean_and_sem(fm)
    vmean, vsem, _ = _mean_and_sem(drive)
    return dict(time_s=t, fm_hz_per_v=mean, fm_sem_hz_per_v=sem, valid_count=n,
                drive_relative=vmean, drive_sem=vsem)


def _fit_envelope(t_s, measured, drive_hz):
    # One isolated damped mode + stationary complex background. Use the
    # rotating envelope (with signed phase) rather than a straight-line fit to
    # log magnitude, which would be biased up by the magnitude noise floor.
    t = t_s-t_s[0]
    span = t[-1]
    step = np.min(np.diff(t))
    if span < 5*step:
        raise ValueError("Insufficient valid times for a decay fit.")
    max_offset_hz = .45 / step
    # FFT-like coarse correlation on observed times tolerates missing bins.
    grid = np.arange(-max_offset_hz, max_offset_hz+.01/span, .25/span)
    trial = np.exp(-2j*np.pi*np.outer(grid,t))
    f_guess = np.clip(grid[np.argmax(abs(trial@(measured-measured.mean())))],
                      -max_offset_hz, max_offset_hz)
    scale = max(np.max(abs(measured)), np.finfo(float).tiny)

    def solve(params):
        tau_s, df_hz = params
        v = np.exp(-t/tau_s+2j*np.pi*df_hz*t)
        basis = np.column_stack([v,np.ones(len(v))])
        co = np.linalg.lstsq(basis, measured, rcond=None)[0]
        return basis@co-measured, co

    def residual(p):
        err = solve(p)[0]/scale
        return np.r_[err.real,err.imag]

    par = optimize.least_squares(residual,[.2*span,f_guess],
                                 bounds=([step/2,-max_offset_hz],[5*span,max_offset_hz]),
                                 x_scale=[span,1/span])
    tau, df = par.x
    err, (amplitude, background) = solve(par.x)
    return dict(tau_s=tau, mode_hz=drive_hz+df, amplitude=amplitude, background=background,
                fit_t0_s=t_s[0], residual_rms=float(np.sqrt(np.mean(abs(err)**2))))


def fit_decay(shots, drive_hz, start_s=25e-6, stop_s=.0014):
    """Estimate a single-mode amplitude decay time and oscillation frequency.

    Parameter uncertainties come from leaving out whole independent shots.
    A weak, multi-mode or poorly constrained fit is flagged for inspection.
    """
    if len(shots) < 3 or not 0 < start_s < stop_s:
        raise ValueError("Fit at least three independent shots with 0 < start_s < stop_s.")
    # Ignore wholly rejected captures for the repeat uncertainty and fit.
    good_shots = [s for s in shots if np.any(np.isfinite(s['fm_hz_per_v'])
                                            & (s['time_s']>=start_s) & (s['time_s']<=stop_s))]
    if len(good_shots) < 3:
        raise ValueError("Fewer than three usable repeated shots in the fit interval.")
    avg = coherent_average(good_shots)
    t = avg["time_s"]
    use = ((t >= start_s) & (t <= stop_s) & (avg["valid_count"] >= max(3,len(good_shots)//2+1)))
    if use.sum() < 8:
        raise ValueError("Too few valid time bins for a single-mode fit.")
    result = _fit_envelope(t[use],avg["fm_hz_per_v"][use],drive_hz)
    leave_out = []
    for i in range(len(good_shots)):
        m = coherent_average(good_shots[:i]+good_shots[i+1:])["fm_hz_per_v"][use]
        sub = _fit_envelope(t[use],m,drive_hz)
        leave_out.append([sub["tau_s"],sub["mode_hz"]])
    trials = np.asarray(leave_out)
    n = len(trials)
    errors = np.sqrt((n-1)/n*np.sum((trials-trials.mean(axis=0))**2,axis=0))
    result.update(tau_sem_s=errors[0],mode_sem_hz=errors[1],n_shots=n)
    flags=[]
    floor = np.nanmedian(avg["fm_sem_hz_per_v"][use])
    if abs(result["amplitude"]) < 4*floor:
        flags.append("weak_coherent_tail")
    span = np.ptp(t[use])
    dt = np.median(np.diff(t))
    if not 1.5*dt < result["tau_s"] < span or errors[0] > .5*result["tau_s"]:
        flags.append("unresolved_lifetime")
    if result["residual_rms"] > max(2*floor,.15*abs(result["amplitude"])):
        flags.append("single_mode_poor_fit")
    result["flags"] = flags
    return result
