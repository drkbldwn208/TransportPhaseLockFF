"""Shape the existing balanced intermediate-electrode controller with three more biquads.
The frequencies and widths are kHz. Peak gain is the center gain in dB. All
sections return to unity at DC and high frequency. Use the unchanged parallel
mode RTL so extra poles do not require another sample of pipeline delay.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy import signal

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import make_coefficients as existing
import validate
from coefficients import design, digital_plant, frequency_variable, header, integer_mode, Q17, response


EXTRA = np.array([
    [217.5143, 43.7964, -10.3479],
    [173.6898, 7.1981, -9.5615],
    [99.3100, 16.6958, 7.2264],
])


def build_sections(shape, extra):
    zeros, poles, gain = digital_plant(shape)
    for center_khz, width_khz, gain_db in extra:
        center = frequency_variable(1000 * center_khz)
        damping = center * width_khz / center_khz
        section_zeros, section_poles, section_gain = signal.bilinear_zpk(
            np.roots([1, damping * 10**(gain_db/20), center**2]),
            np.roots([1, damping, center**2]), 1, fs=.5)
        zeros = np.r_[zeros, section_zeros]
        poles = np.r_[poles, section_poles]
        gain *= section_gain
    modes = []
    for index, pole in enumerate(poles):
        if pole.imag < 0:
            continue
        residue = gain * np.prod(pole - zeros) / (pole * np.prod(pole - np.delete(poles, index)))
        modes.append(integer_mode(pole, residue * (2 if pole.imag > 0 else 1)))
    direct = (gain*np.prod(zeros)/np.prod(poles)).real - 1
    frac = min(30, int(np.floor(np.log2((Q17 - 1)/abs(direct)))))
    direct_int = round(direct * 2**frac)
    max_command_q9 = 512*(8192*(1 + abs(direct_int/2**frac)) +
                          sum(mode[-1]*2**mode[5] for mode in modes))
    assert max_command_q9 < 2**35 - 256
    sos = signal.zpk2sos(zeros, poles, gain)
    return modes, direct_int, frac, sos


if __name__ == '__main__':
    shape, balanced, direct0, frac0 = design()
    modes, direct, frac, sos = build_sections(shape, EXTRA)
    generated_header = header(modes, direct, frac).split('\n', 1)[1]
    (HERE/'controller_modes.svh').write_text('// Balanced filter plus three additional equalizer sections.\n'+generated_header)
    pd.DataFrame(sos, columns=['b0','b1','b2','a0','a1','a2']).to_csv(HERE/'sos_31p25_MHz.csv', index=False)
    f_hz = np.arange(30e3, 800001, 25.)
    _, hz_theory = signal.sosfreqz(sos, worN=f_hz, fs=31.25e6)
    hz_real = response(f_hz,modes,direct,frac)
    ratio = hz_real/hz_theory
    print('Modes, max error dB/deg',len(modes), max(abs(20*np.log10(abs(ratio)))),max(abs(np.angle(ratio,deg=True))),flush=True)
    validate.HERE = HERE
    print(validate.compare({'balanced': lambda f: response(f,balanced,direct0,frac0),
                            'new notch': lambda f: response(f,modes,direct,frac)},
                           validate.measured_plants()).to_string(index=False),flush=True)
    if '--rtl' in sys.argv:
        existing.simulate_adc(modes, direct, frac, folder=HERE)
