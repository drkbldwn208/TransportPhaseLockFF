"""Project the optimized RP filter onto the existing parallel fixed-point datapath.

This checks the baseband fundamental and state bounds. The analog converter delay
is common to bypass and filter. ADC/DAC noise and parasitic analog responses
are excluded.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy import signal

from optimize_loop import FS_HZ, rp_filter, frequency_variable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rtl"))
from modal_design import Q9, Q17, HALF_Q25, response


def digital_plant(shape):
    """Exact bilinear factors of the notch, summed lead/LF recovery and output pole."""
    center, bandwidth, depth, zero, ratio, rolloff, low_recovery, dc_ratio = shape[:8]
    c, z, p, fast, low = frequency_variable(1000 * np.array(
        [center, zero, zero*ratio, rolloff, low_recovery]))
    damper = c * bandwidth / center
    recovery_gain = (dc_ratio-1) * z * low/p
    # (s+z)/(s+p) + recovery_gain/(s+low)
    path_zeros = np.roots([1, z+low+recovery_gain, z*low+recovery_gain*p])
    notch_zeros = np.roots([1, 10**(-depth/20)*damper, c*c])
    notch_poles = np.roots([1, damper, c*c])
    if len(shape)==11:
        center, bandwidth, depth = shape[8:]
        c = frequency_variable(1000*center)
        damper = c*bandwidth/center
        notch_zeros = np.r_[notch_zeros,np.roots([1,10**(-depth/20)*damper,c*c])]
        notch_poles = np.r_[notch_poles,np.roots([1,damper,c*c])]
    # The code uses s=(1-z^-1)/(1+z^-1); scipy's factor is 2*fs.
    return signal.bilinear_zpk(np.r_[path_zeros, notch_zeros],
                               np.r_[-p, -fast, -low, notch_poles], fast, fs=0.5)


def integer_mode(pole, residue):
    """Use the exact increments, exponents and bounds of complex_mode.v."""
    increment = pole-1
    exponent = int(np.floor(np.log2((1-1/Q17)/max(abs(increment.real), abs(increment.imag)))))
    unit = Q17*2**exponent
    pr, pi = np.rint(unit*np.array([increment.real,increment.imag])).astype(int)
    fitted_pole = 1 + complex(pr,pi)/unit
    loss = 1 - abs(fitted_pole)
    assert exponent >= 0 and loss > 0
    bound = (8192*abs(residue) + np.sqrt(2)/Q9)/loss
    state_shift = max(0, int(np.ceil(np.log2(max(1,bound/(0.95*HALF_Q25/Q9))))))
    drive = residue/2**state_shift
    shift = min(28, int(np.floor(np.log2((1-1/Q17)/max(abs(drive.real),abs(drive.imag))))))
    assert shift >= 0
    br, bi = np.rint(Q17*2**shift * np.array([drive.real,drive.imag])).astype(int)
    bound = (8192*abs(complex(br,bi)/(Q17*2**shift)) + (np.sqrt(2)+2*np.sqrt(2)/Q17)/Q9)/loss
    assert max(abs(pr),abs(pi),abs(br),abs(bi)) < Q17 and bound*Q9 < HALF_Q25-1
    return (pr,pi,br,bi,shift,state_shift,exponent,bound)


def sine_check(requested_hz, peak_codes, modes, direct, direct_frac):
    """Step the integer modal recurrence, final DAC rounding and clipping for a sine.

    The averaged and held correction and dry output are aligned at the connector.
    This baseband test removes their common pipeline delay and uses a coherent FFT.
    """
    count = 1 << 16
    n = np.arange(count)
    tone_bin = round(requested_hz*count/(4*FS_HZ))
    f_hz = tone_bin*4*FS_HZ/count
    one_period = np.rint(peak_codes*np.cos(2*np.pi*tone_bin*n/count)).astype(np.int64)
    adc = np.tile(one_period, 2)   # First period lets the 12 kHz pole settle.
    average = (adc.reshape(-1,4).sum(axis=1) << 7).tolist()
    correction = np.asarray([(v*direct)>>direct_frac for v in average], dtype=np.int64)
    for pr, pi, br, bi, ds, ss, ps, _ in modes:
        pr, pi, br, bi = map(int,(pr,pi,br,bi))
        ur = ui = remr = remi = 0
        values = []
        for v in average:
            vr = ((pr*ur-pi*ui)>>ps) + ((br*v)>>ds) + remr + Q17//2
            vi = ((pi*ur+pr*ui)>>ps) + ((bi*v)>>ds) + remi + Q17//2
            ur += vr >> 17
            ui += vi >> 17
            remr, remi = vr%Q17-Q17//2, vi%Q17-Q17//2
            values.append(ur)
        correction += np.asarray(values, dtype=np.int64) << ss
    cmd = adc*Q9 + correction.repeat(4)
    dac = np.clip((cmd+Q9//2)>>9,-8192,8191)
    actual = np.fft.rfft(dac[count:])[tone_bin]/np.fft.rfft(one_period)[tone_bin]
    predicted = response(f_hz,modes,direct,direct_frac).item()
    ratio = actual/predicted
    return (f_hz,peak_codes,20*np.log10(abs(ratio)),np.angle(ratio,deg=True),
            int(np.count_nonzero((cmd < -8192*Q9) | (cmd>8191*Q9))))


def main(folder=HERE):
    wideband = folder != HERE
    settings = pd.read_csv(folder / "controller_settings.csv").iloc[0]
    if wideband:
        from wideband.optimize_wide import broad_filter
        filter_response = broad_filter
        shape = settings.iloc[:11].to_numpy()
    else:
        filter_response = rp_filter
        shape = settings.iloc[:8].to_numpy()
    zeros, poles, gain = digital_plant(shape)
    modes, table = [], []
    for i, pole in enumerate(poles):
        if pole.imag < 0:
            continue
        # Factored residues avoid expanding nearly coincident roots. Real inputs
        # combine each conjugate pair into one real output; a real pole counts once.
        residue = gain * np.prod(pole-zeros)/(pole * np.prod(pole-np.delete(poles,i)))
        mode = integer_mode(pole, residue*(2 if pole.imag>0 else 1))
        modes.append(mode)
        realized_pole = 1 + complex(*mode[:2])/(Q17*2**mode[6])
        table.append([pole.real,pole.imag,abs(pole),abs(realized_pole),*mode])
    ideal_direct = (gain*np.prod(zeros)/np.prod(poles)).real - 1
    direct_frac = min(30, int(np.floor(np.log2((Q17-1)/abs(ideal_direct)))))
    direct_int = int(np.rint(ideal_direct*2**direct_frac))
    assert abs(direct_int) < Q17 and direct_frac >= 0
    # Worst internal sum over any sequence of ADC inputs, before the digital clipper.
    max_sum_codes = 8192*(1+abs(direct_int/2**direct_frac)) + sum(m[-1]*2**m[5] for m in modes)
    assert max_sum_codes*Q9 < 2**35-256
    coeff = pd.DataFrame(table, columns=["pole_real","pole_imag","target_radius","quantized_radius",
                         "pole_real_int","pole_imag_int","drive_real_int","drive_imag_int","drive_shift",
                         "state_shift","pole_shift","bounded_state_ADC_codes"])
    coeff.to_csv(folder/"eq_implementation_modes.csv",index=False,float_format="%.12g")
    print(coeff.to_string(index=False))
    print("Direct correction coefficient, fractional bits, bounded sum [ADC codes]:",
          direct_int, direct_frac, max_sum_codes)
    sine_hz = [30000.,shape[0]*1000,550000.]
    if wideband:
        sine_hz.append(shape[8]*1000)
    test = [sine_check(freq,level,modes,direct_int,direct_frac)
            for level in [128,2048] for freq in sine_hz]
    tone_data = pd.DataFrame(test, columns=["frequency_Hz","input_peak_ADC_codes",
                            "gain_error_vs_quantized_linear_dB","phase_error_vs_quantized_linear_deg",
                            "clip_samples"])
    tone_data.to_csv(folder/"eq_implementation_integer_sines.csv",index=False,float_format="%.10g")
    print(tone_data.to_string(index=False))
    f_hz = np.arange(30000.,800001.,25.)
    target = filter_response(frequency_variable(f_hz), shape)
    _, ideal = signal.freqz_zpk(zeros,poles,gain,worN=f_hz,fs=FS_HZ)
    np.testing.assert_allclose(ideal,target,rtol=2e-11,atol=2e-11)
    actual = response(f_hz,modes,direct_int,direct_frac)
    box = (np.sinc(f_hz/FS_HZ)/np.sinc(f_hz/(4*FS_HZ)))**2
    prequant = 1+box*(target-1)
    rel = actual/target
    data = pd.DataFrame(dict(frequency_Hz=f_hz,
              target_gain_dB=20*np.log10(abs(target)), realized_gain_dB=20*np.log10(abs(actual)),
              gain_error_dB=20*np.log10(abs(rel)), phase_error_deg=np.angle(rel,deg=True),
              coefficient_error_dB=20*np.log10(abs(actual/prequant)),
              coefficient_error_deg=np.angle(actual/prequant,deg=True)))
    data[data.frequency_Hz.isin([30000,50000,100000,175000,208000,210000,217000,220000,
                                 230000,300000,400000,550000,580000,800000])].to_csv(
        folder/"eq_implementation_response.csv",index=False,float_format="%.10g")
    for high in [580000,800000]:
        sub = data[data.frequency_Hz<=high]
        for key in ["gain_error_dB","phase_error_deg","coefficient_error_dB","coefficient_error_deg"]:
            idx = sub[key].abs().idxmax()
            print(high, key, sub.loc[idx,key],sub.loc[idx,"frequency_Hz"])


if __name__ == "__main__":
    folder = HERE
    if "--wideband" in sys.argv:
        folder = HERE/"wideband"
    elif "--balanced" in sys.argv:
        folder = HERE/"balanced"
    main(folder)
