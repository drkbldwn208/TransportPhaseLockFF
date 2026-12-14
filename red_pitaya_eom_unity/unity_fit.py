"""Fit parallel RP corrections to a near-unity feedback path for the FLI 9 setting.

Fit complex coefficients once on the workstation. The FPGA only evaluates
the first-order recurrences, with one constant pole shared across profiles.
"""

from pathlib import Path
import sys

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent
FS_HZ = 31.25e6

# (rotation frequency, amplitude decay rate / 2pi), both in kHz.
# These are controller basis functions, not inferred crystal eigenmodes.
MODES_KHZ = [
    (0, 4),
    (0, 24),
    (0, 110),
    (0, 480),
    (0, 1400),
    (20, 10),
    (40, 14),
    (64, 14),
    (84, 7),
    (92, 7),
    (121, 23),
    (154, 19),
    (174, 6),
    (192, 14),
    (215, 19),
    (255, 26),
    (298, 10),
    (354, 56),
    (520, 98),
]
POLES = np.array([np.exp(2 * np.pi * 1e3 * (1j * f - d) / FS_HZ) for f, d in MODES_KHZ])


def modes(weights):
    # Normalize each pole by its peak response for conditioning.
    residue = []
    i = 1
    for p in POLES:
        value = weights[i]
        i += 1
        if p.imag:
            value += 1j * weights[i]
            i += 1
        residue.append((1 - abs(p)) * value)
    assert i == len(weights)
    return weights[0] - 1, np.array(residue)


def basis(f_hz):
    # Correction relative to the latency-matched 125 MHz bypass.
    delay = np.exp(-2j * np.pi * f_hz / FS_HZ)
    box = (np.sinc(f_hz / FS_HZ) / np.sinc(f_hz / (4 * FS_HZ))) ** 2
    columns = [box]
    for p in POLES:
        a = 0.5 * (1 - abs(p)) / (1 - p * delay)
        b = 0.5 * (1 - abs(p)) / (1 - p.conjugate() * delay)
        columns.append(box * (a + b))
        if p.imag:
            columns.append(1j * box * (a - b))
    return np.array(columns).T, 1 - box


def fit(profile, gain, margin):
    sys.path.insert(0, str(ROOT.parent / "ILAData/eom_controller_20261213/falc_trials"))
    import trial_gain as data

    _, plants = data.m.plants_pair()
    hz, plant = data.m.shape.model_grid(plants, True)
    # Use a 200 Hz grid in the fitted model and keep every measured record.
    mask = (np.arange(len(hz)) % 8 == 0) | (np.arange(len(hz)) >= 22001)
    f = hz[mask]
    A, fixed = basis(f)
    A = A * (gain * plant[mask])[:, None]
    fixed = fixed * gain * plant[mask]
    angle_error = np.deg2rad(10) + 2 * np.pi * f * 20e-9
    stop = (f.round() >= 205e3) & (f.round() <= 225e3)

    fk = np.r_[
        np.arange(0, 155, 0.5),
        np.arange(155, 350, 0.25),
        np.arange(350, 950, 2),
        np.geomspace(950, 15625, 90),
    ]
    B, base = basis(fk * 1e3)
    anchors = [
        0,
        1,
        5,
        10,
        20,
        30,
        50,
        75,
        90,
        100,
        130,
        160,
        175,
        190,
        205,
        225,
        245,
        275,
        298,
        350,
        400,
        525,
        670,
        900,
        2000,
        15625,
    ]

    def interp(values):
        return np.interp(fk, anchors, values)

    goal = interp(
        [
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            0.95,
            0.37,
            0.65,
            0.14,
            0.14,
            0.64,
            0.9,
            0.45,
            0.92,
            0.88,
            0.72,
            0.65,
            0.6,
            0.4,
            0.1,
        ]
    )
    cap = interp(
        [
            1,
            1.02,
            1.05,
            1.1,
            1.1,
            1.15,
            1.2,
            1.2,
            1.35,
            1.38,
            1.35,
            1.2,
            0.62,
            1,
            0.24,
            0.24,
            1,
            1.2,
            0.65,
            1.2,
            1.1,
            1,
            0.85,
            0.8,
            0.7,
            0.85,
        ]
    )
    if profile == "damped":
        taper = np.interp(
            fk, [0, 175, 250, 400, 525, 670, 900, 15625], [1, 1, 0.92, 0.75, 0.52, 0.42, 0.41, 0.4]
        )
        goal *= taper
        cap *= taper
    floor = interp(
        [
            1,
            0.98,
            0.85,
            0.78,
            0.53,
            0.62,
            0.73,
            0.72,
            0.72,
            0.74,
            0.65,
            0.4,
            0,
            0,
            0,
            0,
            0.1,
            0.15,
            0.1,
            0.2,
            0.1,
            0,
            0,
            0,
            0,
            0,
        ]
    )
    weight = np.interp(
        fk,
        [0, 1, 10, 50, 100, 150, 190, 205, 225, 235, 400, 580, 900, 15625],
        [20000, 200, 9, 8, 6, 2, 1, 5, 5, 1, 1, 2, 2, 0.5],
    )
    phase_target = np.interp(fk, [0, 10, 20, 30, 50, 75, 90, 120], [0, 0, 10, 23, 12, 6, 12, 0])
    phase_weight = np.interp(
        fk,
        [0, 1, 10, 30, 75, 130, 180, 225, 250, 400, 525, 800],
        [0, 50, 6, 5, 3, 2, 0.5, 0, 1, 1, 0.2, 0],
    )
    target = goal * np.exp(1j * np.deg2rad(phase_target))

    def cost(w, k):
        H = B @ w + base
        mag = np.maximum(abs(H), 1.0e-10)
        violation = mag - np.clip(mag, floor, cap)
        val = (
            weight @ ((mag - goal) ** 2)
            + phase_weight @ (abs(H - target) ** 2)
            + 0.07 * w @ w
            + k * violation @ violation
        )
        grad = (
            (
                (weight * (mag - goal) + k * violation) * H.conj() / mag
                + phase_weight * (H - target).conj()
            )
            @ B
        ).real + 0.07 * w
        # Closest approach to -1 over the gain ramp, +2 dB and phase error.
        L = A @ w + fixed
        rot = np.exp(-1j * np.clip(np.angle(-L), -angle_error, angle_error))
        g = np.clip(-(L * rot).real / np.maximum(abs(L) ** 2, 1.0e-14), 0, 10**0.1)
        z = 1 + L * rot * g
        error = np.minimum(abs(z) - margin, 0)
        over = np.where(stop, np.maximum(abs(L) - 0.19, 0), 0)
        val += k * (error @ error + over @ over)
        grad += (
            k
            * (
                (
                    error * z.conj() * g * rot / np.maximum(abs(z), 1e-10)
                    + over * L.conj() / np.maximum(abs(L), 1e-10)
                )
                @ A
            ).real
        )
        return val, 2 * grad

    w = np.linalg.lstsq(np.r_[B.real, B.imag], np.r_[(target - base).real, target.imag], rcond=0.015)[0]
    if profile == "damped":
        w = np.loadtxt(ROOT / "coefficients/restored.txt")
    for k in (1, 60, 5000, 100000):
        result = minimize(
            cost,
            w,
            args=(k,),
            method="L-BFGS-B",
            jac=True,
            bounds=[(0.01, 1.8)] + [(-2.28, 2.28)] * (len(w) - 1),
            options={"maxiter": 460, "maxcor": 40},
        )
        w = result.x
    w /= (B[0] @ w).real
    return w


if __name__ == "__main__":
    profile = sys.argv[1]
    w = fit(profile, float(sys.argv[2]), float(sys.argv[3]))
    np.savetxt(sys.argv[4], w)
