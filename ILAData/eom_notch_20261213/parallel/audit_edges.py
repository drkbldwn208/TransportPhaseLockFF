"""Estimate the loop edges outside the 30–800 kHz calibrated plant.

Below 30 kHz hold the *complex* optical FM gain at its measured 30 kHz value;
above 800 kHz assume FLI 9 magnitude no greater than 1.26 times the calibrated
200 kHz magnitude. These are extrapolations to guide a bench check.
"""
import numpy as np
import pandas as pd

import fit_modes as fit
from validate import balanced_coefficients


def main():
    raw = pd.read_csv(next((fit.HERE.parents[1] / "eom_inverse_20261211/raw").glob("optical*.csv")))
    raw = raw[raw.valid & raw["flags"].fillna("").eq("")].copy()
    raw["f_hz"] = raw.frequency_hz.round()
    raw["fm"] = raw.fm_real_hz_per_v + 1j*raw.fm_imag_hz_per_v
    optical = raw.groupby("f_hz").fm.mean()
    calibration = (fit.HERE.parents[1] / "hybrid_engagement_20261207/fli/closed_loop_injection"
                   / "falc_inverting_60khz/gain_step/ALL0108_electrical.csv")
    measured = pd.read_csv(calibration).set_index("frequency_hz")
    falc = measured.C_real + 1j*measured.C_imag
    falc = falc / abs(falc.loc[200000])
    table = pd.read_csv(fit.HERE / "validation_gain.csv").set_index("controller")
    new_gain = table.loc["new notch","operating_gain_V_V"]
    settings = np.loadtxt(fit.HERE / "residues.csv")
    quantized = fit.map_filter(settings, 2.5)
    _, *old = balanced_coefficients()
    low = np.arange(10000, 30001, 5000)
    # Use individual accepted optical readings to upper-bound the measured
    # high-frequency edge with light gain, independent of the FALC phase.
    high = raw[raw.f_hz > 800000]
    rows = []
    for name, gain, modes in [("balanced", 1.029299, old), ("new notch", new_gain, quantized)]:
        low_loop = (.18 * 1.036 * gain * fit.response(low,*modes) *
                    np.exp(-2j*np.pi*low*219.65e-9) * falc.loc[low].to_numpy() *
                    optical.loc[30000] / (1j*low))
        for f, loop in zip(low, low_loop):
            rows.append([name, f, abs(loop), np.angle(loop,deg=True), 20*np.log10(abs(1+loop))])
        f = high.f_hz.to_numpy()
        upper = .18*1.036*gain*abs(fit.response(f,*modes))*abs(high.fm.to_numpy())/f*1.26
        i = np.argmax(upper)
        print(name,"above 800 kHz measured optical points, |L| bound",upper[i],"at",f[i],"Hz")
    pd.DataFrame(rows,columns=["controller","frequency_Hz","return_gain","phase_deg",
                               "rejection_dB"]).to_csv(fit.HERE / "below_30kHz_extrapolation.csv", index=False)
    # Confirm the sign and the factor of two in the complex/conjugate pair
    # by comparing its analytic target with the quantized fabric response.
    f = np.arange(0,800001,50.)
    ideal = fit.basis(f) @ settings / 2.5
    ratio = fit.response(f,*quantized)/ideal
    print("max error over 0–800 kHz including box average", np.max(abs(20*np.log10(abs(ratio)))),
          "dB,", np.max(abs(np.angle(ratio,deg=True))), "deg")
    low = np.arange(0,30001,100.)
    old_electrical = 1.029299 * fit.response(low,*old)
    new_electrical = new_gain * fit.response(low,*quantized)
    ratio = new_electrical / old_electrical
    print("New/previous electronics, 0–30 kHz:",
          20*np.log10(min(abs(ratio))), 20*np.log10(max(abs(ratio))),
          "dB;", np.min(np.angle(ratio,deg=True)), np.max(np.angle(ratio,deg=True)), "degrees")


if __name__ == "__main__":
    main()
