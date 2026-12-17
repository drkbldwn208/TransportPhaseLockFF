"""Offline tuning for the 85/170 MHz transport PLL. No PYNQ or device writes.

Use transport_optimization.ipynb for an example experiment. The two complex
return ratios in transport_loop_sweeps.csv use L = -e_pre / e_post.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import welch


CLOCK_HZ = 245_760_000
FS_HZ = 7_680_000
# Both sweeps used Kp=-800 >> 0 and Ki=-8 >> 14. Phase P is new.
OLD = (-800, -8, 0)
# Each row is (start_s, stop_s, low_Hz, high_Hz). Times from accepted M17.
TRAP_WINDOWS = ((0, .019, 10e3, 50e3), (.019, .171, 10e3, 50e3),
                (.171, .190, 10e3, 50e3))
ATOM_KEY = "/data/PIXISCam/analysis/n_atoms_noFit"


def read_loops(path=Path(__file__).with_name("transport_loop_sweeps.csv")):
    """Log-frequency interpolation only within the measured crossover region."""
    data = pd.read_csv(path)
    f = np.geomspace(2e3, 200e3, 2001)
    if not (data.freq_hz.is_monotonic_increasing and data.freq_hz.min() <= f[0]
            and data.freq_hz.max() >= f[-1]):
        raise ValueError("Expected an increasing sweep covering 2-200 kHz")
    loops = []
    for prefix in ("L", "L_check"):
        measured = data[prefix + "_real"] + 1j * data[prefix + "_imag"]
        loops.append(np.interp(np.log(f), np.log(data.freq_hz), measured))
    return f, loops


def controller(f_hz, gains):
    """Output in equivalent signed frequency words per detector code."""
    kp, ki, phase_p = gains
    omega = 2j * np.pi * np.asarray(f_hz) / CLOCK_HZ
    difference = -np.expm1(-omega / 8)  # eight chronological samples per clock
    # Direct phase bypasses the NCO integrator and nine fabric pipeline clocks.
    return (kp + (ki / 2**14) / difference
            + phase_p * 2**10 * difference * np.exp(9 * omega))


def margins(f, loop):
    """First falling unity crossing, local phase/gain margins and peak |S|."""
    mag = np.abs(loop)
    crossings = np.flatnonzero(np.diff(mag >= 1))
    if len(crossings) != 1 or mag[-1] >= 1:
        raise ValueError("Expected a single falling unity crossing in the sweep")
    i = crossings[0]
    fc = np.interp(1, mag[i:i+2][::-1], f[i:i+2][::-1])
    pm = 180 + np.angle(np.interp(fc, f, loop), deg=True)
    pm = (pm + 180) % 360 - 180
    # Look for the negative real axis near/above crossover, avoiding noisy LF phase.
    hits = np.flatnonzero((np.diff(np.signbit(loop.imag))) & (loop[:-1].real < 0)
                          & (f[:-1] > 0.5 * fc))
    gm = np.nan
    if hits.size:
        fraction = loop.imag[hits] / (loop.imag[hits] - loop.imag[hits + 1])
        gm = -20 * np.log10(max(abs(loop[hits] + fraction * np.diff(loop)[hits])))
    return fc / 1e3, pm, gm, -20 * np.log10(np.min(abs(1 + loop)))


def settings_table(kp_words=(-480, -520, -560, -600, -640, -680, -720, -800),
                   ki_words=(-8, -64, -128, -256, -512), phase_words=(0,)):
    """Controls A/B/C isolate the source and feedforward. Tune within C."""
    rows = []
    def add(name, source, ff, gains):
        kp, ki, ph = gains
        if any(int(v) != v or not -32768 <= v <= 32767 for v in gains):
            raise ValueError("Gains must be signed 16-bit register integers")
        rows.append(dict(setting=name, reference=source, feedforward=ff,
                         kp=kp, ki=ki, phase_p=ph, kp_right=0, ki_right=14,
                         phase_left=10, gpio0_ch2=2*ff + int(ph != 0),
                         gpio14_ch1=(10 << 16) | (int(ph) & 0xffff)))
    add("A", "external", 0, OLD)
    add("B", "internal", 0, OLD)
    add("C", "internal", 1, OLD)
    for kp in kp_words:
        for ki in ki_words:
            for ph in phase_words:
                if kp >= 0 or ki >= 0 or ph > 0:
                    raise ValueError("This sweep assumes the measured negative feedback polarity")
                if (kp, ki, ph) != OLD:
                    add(f"P{-kp}_I{-ki}_Ph{-ph}", "internal", 1, (kp, ki, ph))
    return pd.DataFrame(rows).set_index("setting", verify_integrity=True)


def trial_plan(settings, names, blocks=4, seed=17, first_block=1, bracket=None):
    """Randomize tests, optionally putting an independent control at both ends."""
    if bracket is not None and (bracket not in names or len(names) < 2):
        raise ValueError("Include the bracket control and at least one test in names")
    if len(set(names)) != len(names) or blocks < 1:
        raise ValueError("Use distinct conditions and at least one block")
    rng = np.random.default_rng(seed)
    frames = []
    for block in range(first_block, first_block + blocks):
        order = rng.permutation([n for n in names if n != bracket]).tolist()
        if bracket is not None:
            order = [bracket, *order, bracket]
        frame = settings.loc[order].reset_index()
        if bracket is not None:
            frame["role"] = ["before"] + ["test"]*(len(order)-2) + ["after"]
        frame.insert(0, "block", block)
        frames.append(frame)
    return _empty_log(frames)


def _empty_log(frames):
    plan = pd.concat(frames, ignore_index=True)
    for key in ("shot_id", "n_out", "n_in", "h5", "phase_file", "lock_ok",
                "time_s", "x_center_um", "y_center_um"):
        plan[key] = ""
    return plan


def applied_settings(ol):
    """Copy this read-only function to the board worker. Call after queueing, before ARM."""
    def signed16(word):
        return ((int(word) & 65535) ^ 32768) - 32768

    mode = int(ol.axi_gpio_0.read(8)) & 3
    packed = int(ol.axi_gpio_14.read(0)) & 0x1fffff
    return dict(reference="internal" if ol.axi_gpio_7.read(8) & 1 else "external",
                gpio0_ch2=mode, feedforward=mode >> 1,
                kp=signed16(ol.axi_gpio_1.read(0)), ki=signed16(ol.axi_gpio_1.read(8)),
                kp_right=int(ol.axi_gpio_2.read(0)) & 31,
                ki_right=int(ol.axi_gpio_2.read(8)) & 31,
                gpio14_ch1=packed, phase_p=signed16(packed), phase_left=packed >> 16,
                unwrap=int(ol.axi_gpio_7.read(0)) & 1,
                loop_enabled=int(ol.axi_gpio_4.read(0)) & 1,
                integrator_reset=int(ol.axi_gpio_4.read(8)) & 1,
                actuator_center=int(ol.axi_gpio_0.read(0)) & 0xffffffff)


def phase_metrics(path, shot_id, windows=TRAP_WINDOWS, expected=None):
    """Reduce a handoff NPZ. Use Welch spectra separately in each transport section."""
    with np.load(path, allow_pickle=False) as data:
        if str(data["shot_id"]) != str(shot_id):
            raise ValueError(f"{path} belongs to a different shot")
        fs = float(data["sample_rate_hz"])
        scale = float(data["rad_per_code"])
        if fs != FS_HZ or not np.isclose(scale, 2*np.pi/2**22, atol=0):
            raise ValueError(f"Unexpected DMA5 sample rate or calibration in {path}")
        metadata = json.loads(str(data["settings_json"]))
        if expected is not None:
            for field in ("reference", "gpio0_ch2", "kp", "ki", "kp_right", "ki_right"):
                if metadata.get(field) != expected[field]:
                    raise ValueError(f"{shot_id}: missing or mismatched {field} in NPZ")
            if expected["gpio0_ch2"] & 1 and metadata.get("gpio14_ch1") != expected["gpio14_ch1"]:
                raise ValueError(f"{shot_id}: phase P word missing or mismatched")
            if metadata.get("loop_enabled") != 1 or metadata.get("integrator_reset") != 0:
                raise ValueError(f"{shot_id}: need verified closed loop with reset released")
        codes = data["phase_code"]
        if codes.ndim != 1 or codes.dtype != np.dtype("<i4"):
            raise ValueError("Expected signed int32 phase_code")
        phase = codes * scale
    nfft = int(.002 * fs)  # 2 ms Hann, 500 Hz spacing
    duration = 0.
    end = 0.
    in_band = 0.
    full = 0.
    section = []
    for start_s, stop_s, lo, hi in windows:
        i, j = round(fs * start_s), round(fs * stop_s)
        if (start_s < end or j-i < nfft or j > phase.size or not 2e3 <= lo < hi <= 200e3):
            raise ValueError(f"{shot_id}: check record length, ordered time windows and bands")
        f, psd = welch(phase[i:j], fs, window="hann", nperseg=nfft,
                       noverlap=nfft//2, detrend="linear", scaling="density")
        band = (f >= lo) & (f < hi)
        if not band.any():
            raise ValueError("Trap band contains no frequency bins")
        dt = stop_s - start_s
        df = fs/nfft
        section.append(np.sqrt(df * psd[band].sum()))
        in_band += dt * np.where(band, psd, 0.)
        full += dt * psd
        duration += dt
        end = stop_s
    in_band /= duration
    full /= duration
    def variance(low, high):
        return df * full[(f >= low) & (f < high)].sum()
    # Keep the profile for reweighting the loop model against measured controls.
    selected = (f >= 2e3) & (f <= 200e3)
    results = dict(unwrap=metadata.get("unwrap"), actuator_center=metadata.get("actuator_center"),
                   trap_var=df * in_band.sum(), bump_var=variance(100e3, 200e3),
                   upper_var=variance(200e3, 600e3), rms_rad=phase.std(),
                   profile=in_band[selected], profile_hz=f[selected])
    results.update({f"section_{k+1}_rad": value for k, value in enumerate(section)})
    return results, f, full


def _camera_record(h5_path, atom_key):
    """Time and fitted coordinates are optional. Never use ROI origin as center."""
    import h5py
    with h5py.File(h5_path, "r") as h:
        cam = h.get("/data/PIXISCam/analysis")
        timing = h.get("/data/_shot_timing")
        t = timing.attrs.get("run_start_unix", np.nan) if timing is not None else np.nan
        n = h[atom_key][()] if atom_key in h else ""
        if cam is None:
            return n, t, np.nan, np.nan, False
        status = cam.attrs.get("status", "completed")
        if status not in ("completed", b"completed"):
            raise ValueError(f"Camera analysis pending or failed in {h5_path}")
        def read_xy(field):
            return np.array([float(cam[a+field][()]) if a+field in cam else np.nan
                             for a in ("x", "y")])
        center = read_xy("_center_um")
        widths = read_xy("_sigma_um")
        valid = np.isfinite(center).all() and np.isfinite(widths).all() and np.all(widths > 0)
        pixel_um = 1e6 * cam.attrs.get("eff_pixel_size", np.nan)
        if np.isfinite(pixel_um) and "roi_position" in cam and "roi_size" in cam:
            low = cam["roi_position"][()] * pixel_um
            size = cam["roi_size"][()] * pixel_um
            valid = valid and np.all((low <= center) & (center <= low + size))
            valid = valid and not np.any(widths > size)
        return n, t, *center, bool(valid)


def read_shots(csv_path, settings, share=None, windows=TRAP_WINDOWS, atom_key=ATOM_KEY):
    """Fill one planned CSV per run. H5 paths relative to CSV, NPZ relative to share."""
    path = Path(csv_path)
    share = Path(share) if share is not None else path.parent
    table = pd.read_csv(path, dtype={"shot_id": str}, keep_default_na=False)
    used = table[table.shot_id != ""].copy()
    if used.empty or used.shot_id.duplicated().any():
        raise ValueError("Give each acquired shot a unique ID. Leave future shots blank.")
    if used.n_in.eq("").any() and used.n_in.ne("").any():
        raise ValueError("Provide initial numbers for all shots or leave all n_in blank")
    if "role" in table:
        partial = set(used.block) & set(table.loc[table.shot_id == "", "block"])
        if partial:
            raise ValueError(f"Finish bracket blocks {partial} before ranking")
    rows = []
    for _, row in used.iterrows():
        sid, name = row.shot_id, row.setting
        expected = settings.loc[name].to_dict()
        if any(row[k] != v for k, v in expected.items()):
            raise ValueError(f"{sid}: settings changed from {name}")
        n_out = row.n_out
        def optional(field):
            return float(row[field]) if row.get(field, "") != "" else np.nan
        t, x, y = (optional(k) for k in ("time_s", "x_center_um", "y_center_um"))
        fit_ok = np.isfinite([x,y]).all()
        if row.h5:
            h5_path = path.parent / row.h5
            if h5_path.stem != sid:
                raise ValueError(f"{sid}: use the entire H5 stem including repeat suffix")
            camera_n, camera_t, x, y, fit_ok = _camera_record(h5_path, atom_key)
            if n_out == "":
                n_out = camera_n
            if np.isfinite(camera_t):
                t = camera_t
        if n_out == "" or str(row.lock_ok) not in ("0", "1", "0.0", "1.0"):
            raise ValueError(f"{sid}: fill n_out or H5 and explicitly mark lock_ok 0 or 1")
        initial = float(row.n_in) if row.n_in != "" else 1.
        if (not np.isfinite(initial) or initial <= 0 or not np.isfinite(float(n_out))
                or str(row.block) == ""):
            raise ValueError(f"{sid}: check atom numbers and block ID")
        values = dict(block=row.block, setting=name, shot_id=sid, lock_ok=int(float(row.lock_ok)),
                      atoms=float(n_out)/initial, time_s=t, x_center_um=x, y_center_um=y,
                      normalized=row.n_in != "", position_ok=bool(fit_ok and float(n_out) > 0))
        if "mot_offset_khz" in table:
            values["mot_offset_khz"] = optional("mot_offset_khz")
        if "role" in table:
            values["role"] = row.role
        if row.phase_file:
            metrics, _, _ = phase_metrics(share / row.phase_file, sid, windows, expected)
            values.update(metrics)
        rows.append(values)
    result = pd.DataFrame(rows)
    for key in ("unwrap", "actuator_center"):
        if key in result and result[key].nunique() > 1:
            raise ValueError(f"Inconsistent {key} across phase records")
    return result


def prior_table(settings, shots=None, anchor="C", windows=TRAP_WINDOWS):
    """Predict in-band variance relative to the specified internal FF control."""
    if settings.loc[anchor, "feedforward"] != 1:
        raise ValueError("Choose an internal feedforward control for tuning")
    f, loops = read_loops()
    def ratio(name):
        g = settings.loc[name, ["kp", "ki", "phase_p"]]
        return controller(f, g.to_numpy(dtype=float)) / controller(f, OLD)
    ref = loops[0] * ratio(anchor)
    # Flat residual PSD is a transparent fallback until controls are recorded.
    weights = sum((b-a)*((f >= lo) & (f < hi)) for a, b, lo, hi in windows)
    weights = weights * np.gradient(f)
    weight_f = f
    if shots is not None and "profile" in shots:
        ctrl = shots[(shots.setting == anchor) & (shots.lock_ok == 1)].dropna(subset=["profile"])
        if len(ctrl):
            weight_f = ctrl.profile_hz.iloc[0]
            weights = np.mean(np.stack(ctrl.profile), axis=0)
    if not np.all(np.isfinite(weights)) or weights.sum() <= 0:
        raise ValueError("No usable control spectrum in the selected band")
    rows = []
    for name in settings.index:
        r = ratio(name)
        loop = loops[0] * r
        fc, pm, gm, peak = margins(f, loop)
        # Deliberate stress test on each sweep. These are assumptions, not measured errors.
        stress = 10**(.5/20) * np.exp(-2j*np.pi*f*50e-9)
        trials = [margins(f, old * r * stress) for old in loops]
        min_pm = min(v[1] for v in trials)
        max_peak = max(v[3] for v in trials)
        screen = (pm >= 35 and gm >= 4 and peak <= 10 and min_pm >= 30 and max_peak <= 11)
        variance_ratio = abs((1+ref)/(1+loop))**2
        predicted = 10*np.log10(np.average(np.interp(weight_f, f, variance_ratio), weights=weights))
        rows.append(dict(setting=name, fc_khz=fc, pm_deg=pm, gm_db=gm, peak_db=peak,
                         stress_pm_deg=min_pm, stress_peak_db=max_peak, screen=screen,
                         prior_db=predicted if settings.loc[name,"feedforward"] else np.nan))
    return settings.join(pd.DataFrame(rows).set_index("setting"))


def mot_scan_plan(settings, anchor="C", blocks=6, step_khz=5., seed=177):
    """Actual optical frequency offsets, relative to one fixed nominal laser frequency."""
    if not np.isfinite(step_khz) or step_khz <= 0 or blocks < 1:
        raise ValueError("Positive step and block count required")
    rng = np.random.default_rng(seed)
    rows = []
    for block in range(1, blocks+1):
        # An extra nominal trial among the intentional changes checks ordinary jitter.
        moves = rng.permutation([-2, -1, 1, 2]).tolist()
        moves.insert(int(rng.integers(1, 4)), 0)
        frame = settings.loc[[anchor]*7].reset_index()
        frame.insert(0, "block", block)
        frame.insert(1, "role", ["before"] + ["test"]*5 + ["after"])
        frame.insert(2, "mot_offset_khz", step_khz*np.array([0, *moves, 0]))
        rows.append(frame)
    return _empty_log(rows)


def _bracketed(shots, anchor, max_span_s):
    """Interpolate between controls within each block using actual shot start times."""
    if not shots.role.isin(["before", "test", "after"]).all():
        raise ValueError("Expected before, test and after roles")
    before = shots[shots.role == "before"].set_index("block", verify_integrity=True)
    after = shots[shots.role == "after"].set_index("block", verify_integrity=True)
    tests = shots[shots.role == "test"].copy()
    if (set(before.index) != set(tests.block) or set(after.index) != set(tests.block)
            or not before.setting.eq(anchor).all() or not after.setting.eq(anchor).all()):
        raise ValueError(f"Each block needs one {anchor} before and after its tests")
    if "mot_offset_khz" not in shots and (tests.setting.eq(anchor).any()
            or tests.duplicated(["block", "setting"]).any()):
        raise ValueError("One test per candidate per block. Use independent block IDs.")
    if not np.isfinite(shots.time_s).all() or shots.duplicated(["block","time_s"]).any():
        raise ValueError("Provide actual, distinct shot times in seconds or complete H5 paths")
    span = after.time_s - before.time_s
    if ((span <= 0) | (span > max_span_s)).any():
        raise ValueError(f"Check control order or span over {max_span_s:g} s. Split interrupted runs.")
    u = (tests.time_s - tests.block.map(before.time_s)) / tests.block.map(span)
    if not ((u > 0) & (u < 1)).all():
        raise ValueError("Every test time must lie between its two reference shots")
    tests["weight_after"] = u
    tests["lock_ok_ref"] = tests.block.map(before.lock_ok) & tests.block.map(after.lock_ok)
    for field in ("atoms", "trap_var", "bump_var", "upper_var", "x_center_um", "y_center_um"):
        if field in shots:
            tests[field+"_ref"] = ((1-u)*tests.block.map(before[field])
                                   + u*tests.block.map(after[field]))
    if "position_ok" in shots:
        use = (tests.position_ok & tests.block.map(before.position_ok)
               & tests.block.map(after.position_ok) & tests.lock_ok.eq(1) & tests.lock_ok_ref.eq(1))
        for axis in ("x", "y"):
            field = axis + "_center_um"
            tests["d"+axis+"_um"] = (tests[field]-tests[field+"_ref"]).where(use)
    return tests, pd.concat([before, after])


def paired_results(shots, anchor, max_span_s=240):
    """Matched contrasts. Legacy plans without role retain the single-control calculation."""
    if "role" in shots:
        pairs, controls = _bracketed(shots, anchor, max_span_s)
    else:
        if shots.duplicated(["block", "setting"]).any():
            raise ValueError("Use a new block ID for each repetition")
        controls = shots[shots.setting == anchor].set_index("block")
        if not shots.block.isin(controls.index).all():
            raise ValueError(f"Each block must contain its matched {anchor} control")
        pairs = shots.join(controls.add_suffix("_ref"), on="block")
    scale = controls.atoms.mean()
    if controls.empty or not np.isfinite(scale) or scale <= 0:
        raise ValueError(f"Need control shots with nonzero mean for {anchor}")
    # Common normalization keeps genuine zeros and background-subtracted losses.
    pairs["raw_pct"] = 100*(pairs.atoms/scale-1)
    pairs["atoms_pct"] = 100*(pairs.atoms-pairs.atoms_ref)/scale
    for band in ("trap", "bump", "upper"):
        field = band + "_var"
        if field in pairs:
            if (shots[field] <= 0).any():
                raise ValueError("Zero/no phase variance. Check phase stream and lock.")
            pairs[band + "_db"] = 10*np.log10(pairs[field] / pairs[field + "_ref"])
        else:
            pairs[band + "_db"] = np.nan
    return pairs


def _mot_slopes(data):
    """Response to a *known* laser offset. Force zero change at zero offset."""
    d = data.mot_offset_khz.to_numpy(float)
    xy = data[["dx_um", "dy_um"]].to_numpy(float)
    # Direction of cloud motion in the camera plane, in µm/kHz.
    motion = d @ xy / (d @ d)
    if motion @ motion < 1e-16:
        raise ValueError("No resolved position response to laser frequency")
    linear, curvature = np.linalg.lstsq(np.c_[d, d*d], data.atoms_pct, rcond=None)[0]
    return dict(motion=motion, linear=linear, curvature=curvature)


def _position_offset(data, model):
    # Orthogonal projection onto the measured two-dimensional displacement.
    motion = model["motion"]
    return (data[["dx_um","dy_um"]].to_numpy(float) @ motion) / (motion @ motion)


def calibrate_mot(scan, max_span_s=240):
    """Hold out whole seven-shot blocks. Report independent errors at nominal frequency."""
    if scan.setting.nunique() != 1 or not scan.lock_ok.eq(1).all():
        raise ValueError("Calibrate under one fixed, locked transport setting")
    if not scan.loc[scan.role != "test", "mot_offset_khz"].eq(0).all():
        raise ValueError("The first and last shot of each calibration block must be nominal")
    data = paired_results(scan, scan.setting.iloc[0], max_span_s)
    limit = data.mot_offset_khz.abs().max()
    expected = limit*np.linspace(-1,1,5)
    if not np.isfinite(limit) or limit <= 0 or data.block.nunique() < 3:
        raise ValueError("Use at least three complete five-frequency blocks")
    for block, group in data.groupby("block"):
        if len(group) != 5 or not np.allclose(np.sort(group.mot_offset_khz), expected):
            raise ValueError(f"Check calibration frequencies in block {block}")
    # Never silently fit a truncated curve after poor images at one end of the scan.
    if not np.isfinite(data[["dx_um","dy_um"]]).all().all():
        raise ValueError("Invalid centers. Inspect the images and repeat complete calibration blocks.")
    for block in data.block.unique():
        held = data.block == block
        fit = _mot_slopes(data[~held])
        estimate = _position_offset(data[held], fit)
        data.loc[held, "inferred_khz"] = estimate
        data.loc[held, "corrected_pct"] = data.loc[held,"atoms_pct"] - fit["linear"]*estimate
    model = _mot_slopes(data)
    model["limit_khz"] = limit
    model["normalized"] = bool(scan.normalized.iloc[0])
    model["setting"] = scan.setting.iloc[0]
    rms = lambda x: float(np.sqrt(np.mean(np.square(x))))
    nominal = data[data.mot_offset_khz == 0]
    model["offset_rmse_khz"] = rms(data.inferred_khz - data.mot_offset_khz)
    model["nominal_rms_pct"] = rms(nominal.atoms_pct)
    model["corrected_rms_pct"] = rms(nominal.corrected_pct)
    # Conservative screening assumptions. A curved operating point needs a separate study.
    model["usable"] = bool(len(nominal) >= 6 and model["offset_rmse_khz"] < limit/2
                           and model["corrected_rms_pct"] < model["nominal_rms_pct"]
                           and rms(data.corrected_pct) < rms(data.atoms_pct)
                           and 2*abs(model["curvature"]*limit) < abs(model["linear"]))
    return model, data


def position_check(pairs, model):
    """Secondary comparison only. Keep the primary time-corrected measurement intact."""
    if not (pairs.normalized == model["normalized"]).all():
        raise ValueError("Use the same atom-number normalization in calibration and tuning")
    out = pairs.copy()
    inferred = _position_offset(out, model)
    out["inferred_khz"] = inferred
    ok = np.isfinite(inferred) & (np.abs(inferred) <= model["limit_khz"])
    out["position_pct"] = (out.atoms_pct-model["linear"]*inferred).where(ok)
    return out


def tuning_shots(shots, anchor="C"):
    """Keep whole gain-test blocks, excluding the source comparison and MOT calibration."""
    if "mot_offset_khz" in shots:
        raise ValueError("Keep MOT calibration separate from the gain trials")
    if "role" in shots:
        blocks = shots.loc[(shots.role == "before") & (shots.setting == anchor), "block"]
        return shots[shots.block.isin(blocks)]
    return shots[~shots.setting.isin(["A", "B"])]


def scatter_floor_pct(shots, minimum=5.):
    """Use endpoint differences as a conservative noise scale for a test minus controls."""
    if "role" not in shots:
        return minimum
    ends = shots[shots.role != "test"].pivot(index="block", columns="role", values="atoms")
    if len(ends) < 4:
        return minimum
    # With equal independent shot noise, the endpoint difference has sqrt(2) times
    # the single-shot scatter. The midpoint contrast has sqrt(1.5) times that scatter.
    # Keep the larger estimate since the unknown drift may also contribute.
    diff = ends["after"] - ends["before"]
    return max(minimum, 100*diff.std(ddof=1)/ends.to_numpy().mean())


def summarize(pairs):
    """Noise changes are averages of matched log power ratios, in dB."""
    return pairs.groupby("setting").agg(
        blocks=("atoms", "size"), mean_yield=("atoms", "mean"),
        failures=("lock_ok", lambda x: int((x == 0).sum())),
        raw_pct=("raw_pct", "mean"), atoms_pct=("atoms_pct", "mean"), atoms_se=("atoms_pct", "sem"),
        spectra=("trap_db", "count"), trap_db=("trap_db", "mean"),
        bump_db=("bump_db", "mean"), upper_db=("upper_db", "mean"))


def _update(samples, prior, width, floor):
    """Normal shrinkage using measured block scatter with a configurable noise floor."""
    x = np.asarray(samples, float)
    x = x[np.isfinite(x)]
    if not len(x):
        return prior, width
    scatter = max(floor, x.std(ddof=1)) if len(x) > 1 else floor
    precision = len(x)/scatter**2
    var = 1/(1/width**2 + precision)
    return var * (prior/width**2 + precision*x.mean()), np.sqrt(var)


def rank_next(priors, shots, anchor="C", noise_weight=1., atom_scatter_pct=5.,
              noise_scatter_db=1., exploration=1., min_blocks=4, mot_model=None):
    """Rank next experiments. Only compare gains within internal + FF.

    One dB of trap-band noise costs noise_weight percent of mean control yield.
    Positive score is favorable. Scores are design aids, not confidence claims.
    """
    if noise_weight < 0 or min(atom_scatter_pct, noise_scatter_db) <= 0:
        raise ValueError("Use nonnegative noise cost and positive scatter floors")
    if priors.loc[anchor,"feedforward"] != 1 or abs(priors.loc[anchor,"prior_db"]) > 1e-8:
        raise ValueError("Use the same internal feedforward anchor as in prior_table")
    if not shots.setting.isin(priors.index).all():
        raise ValueError("Rebuild the settings table using the applied gains")
    selected = tuning_shots(shots, anchor)
    if selected.empty or not selected.setting.isin(priors.index[priors.feedforward == 1]).all():
        raise ValueError("Supply gain trials bracketed by the internal feedforward control")
    pairs = paired_results(selected, anchor)
    if not pairs.lock_ok_ref.all():
        raise ValueError("A control lost lock. Review the block and re-establish the control.")
    atom_scatter_pct = scatter_floor_pct(selected, atom_scatter_pct)
    if mot_model is not None:
        if "role" not in selected or not mot_model["usable"] or mot_model["setting"] != anchor:
            raise ValueError("Use bracketed trials and a validated MOT calibration at the anchor")
        pairs = position_check(pairs, mot_model)
    comparisons = summarize(pairs)
    rows = []
    for name, row in priors[priors.feedforward == 1].iterrows():
        if name == anchor:
            continue
        p = pairs[pairs.setting == name]
        # Weak prior of no yield advantage (8 percentage points) and uncertain
        # predicted noise change (3 dB). Both wash out with independent blocks.
        # Position is measured AFTER transport. Fall back to all unadjusted contrasts
        # for a setting if it appears to move the cloud or any fit is unusable.
        use_position = False
        if mot_model is not None and len(p) >= 4 and p.position_pct.notna().all():
            use_position = abs(p.inferred_khz.mean()) <= 2*p.inferred_khz.sem()
        yield_pct = p.position_pct if use_position else p.atoms_pct
        atom, aerr = _update(yield_pct, 0., 8., atom_scatter_pct)
        db, derr = _update(p.trap_db, row.prior_db, 3., noise_scatter_db)
        score = atom - noise_weight*db
        spread = np.hypot(aerr, noise_weight*derr)
        if not row.screen:
            state = "margin review"
        elif not p.lock_ok.all():
            state = "lost lock"
        elif (p[["bump_db","upper_db"]] > 3).any().any():
            state = "review peaking"
        elif len(p) and p.trap_db.isna().all():
            state = "need spectrum"
        elif len(p) >= min_blocks and p.trap_db.count() >= min_blocks:
            state = "confirm" if score > 2*spread and atom > 0 else "measured"
        else:
            state = "explore"
        safe_to_rank = state in ("explore", "measured", "confirm")
        rows.append(dict(setting=name, state=state, score=score, spread=spread,
                         position_used=use_position, score_atoms_pct=yield_pct.mean(),
                         next_score=score+exploration*spread if safe_to_rank else np.nan))
    result = pd.DataFrame(rows).set_index("setting")
    return (result.join(comparisons).join(priors[["prior_db","pm_deg","peak_db"]])
            .sort_values("next_score", ascending=False, na_position="last"))
