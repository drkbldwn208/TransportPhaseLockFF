"""Fit a provisional complex pole/zero ratio to the 5 kHz-spaced optical survey."""
from pathlib import Path
import numpy as np
import pandas as pd
from fit_resonances import fit

folder = Path(__file__).resolve().parent
samples = pd.read_csv(folder / "optical_response.csv")
samples = samples[samples.frequency_hz.round().between(150_000, 190_000)]
f_khz = samples.frequency_hz.round().to_numpy()/1000
gain = (samples.fm_real_MHz_per_V + 1j*samples.fm_imag_MHz_per_V).to_numpy()
dense_khz = np.linspace(150, 190, 4001)
rows = []
for omit in [None, *f_khz]:
    keep = np.ones(len(gain), dtype=bool) if omit is None else f_khz != omit
    poles, zeros, rms, predict = fit(f_khz[keep], gain[keep], [173], order=0)
    pole, zero = poles[0], zeros[0]
    predicted = predict(dense_khz)
    peak = np.argmax(abs(predicted))
    rows.append(dict(
        omitted_kHz=omit, pole_kHz=pole.real, pole_full_width_kHz=2*pole.imag,
        zero_kHz=zero.real, zero_full_width_kHz=2*zero.imag,
        fit_complex_rms_MHz_per_V=rms, model_peak_kHz=dense_khz[peak],
        model_peak_MHz_per_V=abs(predicted[peak]),
        held_out_error_MHz_per_V=(abs(predict(f_khz[~keep])[0]-gain[~keep][0])
                                  if omit is not None else np.nan)))
pd.DataFrame(rows).to_csv(folder / "provisional_175k_fit.csv", index=False)
