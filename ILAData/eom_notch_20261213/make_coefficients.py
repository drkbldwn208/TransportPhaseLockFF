"""Map the proposed optical-loop EQ into the existing parallel Red Pitaya datapath.

Run after fitting controller_settings.csv. With --rtl, test the generated header
in the unmodified controller RTL inside a temporary directory using XSim.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd
from scipy import signal

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
CONTROLLER = PROJECT / 'red_pitaya_eom_controller'
DESIGN = HERE.parent / 'eom_inverse_20261211/noise_optimized'
sys.path[:0] = [str(DESIGN), str(CONTROLLER), str(CONTROLLER / 'tests')]
from coefficients import digital_plant, integer_mode, header, Q17, response, broad_filter, frequency_variable
sys.path.insert(0, str(CONTROLLER / 'tests'))
from check_rtl import correction_codes_q9


def mode_parameters(shape):
    zeros, poles, gain = digital_plant(shape)
    modes = []
    for i, pole in enumerate(poles):
        if pole.imag < 0:
            continue
        # Retain the factored form to avoid subtracting nearly coincident roots.
        residue = gain * np.prod(pole - zeros) / (pole * np.prod(pole - np.delete(poles, i)))
        residue *= 2 if pole.imag > 0 else 1
        # Use a state exponent also when the numerator exceeds a unit multiplier.
        extra_shift = max(0, int(np.ceil(np.log2(max(abs(residue.real), abs(residue.imag)) / (1-1/Q17)))))
        pr, pi, br, bi, ds, ss, ps, bound = integer_mode(pole, residue / 2**extra_shift)
        modes.append((pr, pi, br, bi, ds, ss+extra_shift, ps, bound))
    direct = (gain * np.prod(zeros) / np.prod(poles)).real - 1
    frac = min(30, int(np.floor(np.log2((Q17 - 1) / abs(direct)))))
    direct_int = int(np.rint(direct * 2**frac))
    q9_sum_bound = 512 * (8192 * (1 + abs(direct_int / 2**frac)) +
                          sum(mode[-1] * 2**mode[5] for mode in modes))
    assert 0 <= frac and abs(direct_int) < Q17 and q9_sum_bound < 2**35 - 256
    return modes, direct_int, frac


def simulate_adc(modes, direct_int, frac, folder=HERE):
    """Compare a coherent multi-tone ADC input, sample by sample, against the RTL."""
    sample_rate_hz = 125e6
    frequencies_hz = np.unique(np.r_[np.arange(30e3, 801e3, 5e3),
                                      np.arange(200e3, 230.5e3, 500)])
    n_samples = 250000  # 500 Hz spectral bins
    bins = np.rint(frequencies_hz / sample_rate_hz * n_samples).astype(int)
    spectrum = np.zeros(n_samples // 2 + 1, dtype=complex)
    spectrum[bins] = np.exp(2j * np.pi * np.random.default_rng(221).random(len(bins)))
    wave = np.fft.irfft(spectrum, n_samples)
    wave = np.rint(4700 * wave / max(abs(wave))).astype(np.int64)
    settle = 150000  # 1.2 ms with repeated input before the spectral record
    samples = np.r_[wave[-settle:], wave]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        rtl = CONTROLLER / 'rtl'
        fra = PROJECT / 'red_pitaya_eom_fra/rtl'
        for item in ['complex_mode.v', 'eom_falc_controller.v', 'falc_equalizer.sv']:
            shutil.copy(rtl / item, work)
        shutil.copy(folder / 'controller_modes.svh', work)
        shutil.copy(fra / 'eom_sine_q13.mem', work)
        ((2 << 16) | (samples & 16383)).astype('>u4').tofile(work / 'input.bin')
        vivado_bin = Path.home() / 'tools/Vivado/2024.1/bin'
        for name, args in [
            ('xvlog', ['-sv', '-i', '.', 'complex_mode.v', 'falc_equalizer.sv',
                       str(fra / 'eom_fra_core.v'), 'eom_falc_controller.v',
                       str(CONTROLLER / 'tests/test_controller.sv')]),
            ('xelab', ['-timescale', '1ns/1ps', 'tb', '-s', 'test_eq']),
            ('xsim', ['test_eq', '-runall']),
        ]:
            run = subprocess.run([str(vivado_bin / name), *args], cwd=work,
                                 text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if run.returncode or 'Fatal:' in run.stdout:
                raise RuntimeError(run.stdout)
        packed = np.fromfile(work / 'output.bin', dtype='<u2')
    y = ((packed & 16383).astype(np.int32) ^ 8192) - 8192
    expected_q9 = samples*512 + correction_codes_q9(samples, modes, direct_int, frac)
    expected = np.r_[np.zeros(10), np.clip((expected_q9[:-10]+256)>>9,-8192,8191)]
    np.testing.assert_array_equal(y, expected)
    assert not np.any(packed >> 14)
    # Compare the RTL transfer to filter/bypass, removing the 10 shared clocks.
    measured = np.fft.rfft(y[-n_samples:])[bins] / np.fft.rfft(wave)[bins]
    measured *= np.exp(2j*np.pi*frequencies_hz*10/sample_rate_hz)
    predicted = response(frequencies_hz, modes, direct_int, frac)
    ratio = measured / predicted
    pd.DataFrame(dict(frequency_hz=frequencies_hz, measured_linear_gain=abs(measured),
                      rtl_phase_deg=np.angle(measured, deg=True),
                      deviation_db=20*np.log10(abs(ratio)),
                      deviation_deg=np.angle(ratio, deg=True))).to_csv(folder/'rtl_test.csv',index=False)
    print(len(y), 'sample-exact and unclipped.', len(bins), 'tones. Max difference (dB, deg)',
          max(abs(20*np.log10(abs(ratio)))), max(abs(np.angle(ratio, deg=True))))


if __name__ == '__main__':
    shape = pd.read_csv(HERE/'controller_settings.csv').iloc[0, :11].to_numpy(dtype=float)
    modes, direct_int, frac = mode_parameters(shape)
    text = header(modes, direct_int, frac)
    (HERE/'controller_modes.svh').write_text('// Generated by make_coefficients.py for the December 13 custom-path notch.\n' +
                                             text.split('\n',1)[1])
    zeros, poles, gain = digital_plant(shape)
    sos = signal.zpk2sos(zeros, poles, gain)
    pd.DataFrame(sos, columns=['b0','b1','b2','a0','a1','a2']).to_csv(HERE/'sos_31p25_MHz.csv',index=False)
    f_hz = np.arange(30000., 800001., 25.)
    realized = response(f_hz, modes, direct_int, frac)
    ideal = broad_filter(frequency_variable(f_hz), shape)
    _, check = signal.sosfreqz(sos, worN=f_hz, fs=31.25e6)
    np.testing.assert_allclose(check,ideal,rtol=1e-7,atol=1e-8)
    print('Parallel modes',len(modes),'max pole radius',
          max(abs(1+complex(*m[:2])/(Q17*2**m[6])) for m in modes))
    print('Digital shape error 30-800 kHz (dB, deg):',
          max(abs(20*np.log10(abs(realized/ideal)))),max(abs(np.angle(realized/ideal,deg=True))))
    if '--rtl' in sys.argv:
        simulate_adc(modes, direct_int, frac)
