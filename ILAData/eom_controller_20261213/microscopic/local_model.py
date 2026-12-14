"""Reproduce the signed EOM model in the earlier note, in kHz and MHz/V."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1]/'eom_inverse_20261211/noise_optimized'))
import test_mechanical_model as model

records = model.read_records()
records = records[records.f.between(192,251)]
train = model.averages(records[records['repeat'] <= 3])
held = model.averages(records[records['repeat'] == 4])
f_kHz = train.index.to_numpy()
delay_s = 185e-9
response, parameters, gains = model.mechanical_fit(f_kHz, train.values, model.SEEDS, delay_s)
f0, B = parameters.T
G0 = gains[0]
G = gains[1:]
poles = -B/2 + 1j*np.sqrt(f0**2 - (B/2)**2)
zeros = np.array(model.numerator_zeros(parameters, gains))

def terms(p_kHz):
    """Each complex contribution before delay at p = s/(2π), in kHz."""
    p = np.asarray(p_kHz)[...,None]
    return G*f0*B/(p**2 + p*B + f0**2)
