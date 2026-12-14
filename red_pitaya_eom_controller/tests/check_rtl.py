"""Check the clocked controller and hardware wrapper against its fixed-point recurrence and optical-loop design."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from coefficients import broad_filter, design, frequency_variable, header, response

ADC_HZ = 125e6
FRA = ROOT.parent / "red_pitaya_eom_fra/rtl"


def correction_codes_q9(samples, modes, direct, frac):
    # One block is four ADC clocks. Use Python integers for the feedback products.
    avg = (samples.astype(np.int64).reshape(-1, 4).sum(axis=1) << 7).tolist()
    corr = np.array([(x*direct) >> frac for x in avg], dtype=np.int64)
    for pr, pi, br, bi, ds, ss, ps, bound in modes:
        pr, pi, br, bi = map(int, (pr, pi, br, bi))
        ur = ui = rr = ri = 0
        values = []
        for v in avg:
            re = ((pr*ur-pi*ui) >> ps) + ((br*v) >> ds) + rr
            im = ((pi*ur+pr*ui) >> ps) + ((bi*v) >> ds) + ri
            dr, di = (re+65536) >> 17, (im+65536) >> 17
            ur += dr
            ui += di
            rr, ri = re-(dr << 17), im-(di << 17)
            values.append(ur)
        assert max(abs(np.asarray(values))) <= bound*512
        corr += np.asarray(values, dtype=np.int64) << ss
    return np.repeat(corr, 4)


def main(vivado_bin):
    shape, modes, direct, frac = design()
    assert (ROOT/"rtl/controller_modes.svh").read_text() == header(modes, direct, frac)
    rng = np.random.default_rng(24711)
    n = 250000  # Coherent 500 Hz frequency bins.
    frequencies = np.unique(np.r_[1000., 9500., 13500., np.arange(30000, 801000, 5000),
                                   np.arange(203000, 225500, 500), 336000., 1e6])
    bins = np.rint(frequencies * (n/ADC_HZ)).astype(int)
    spectrum = np.zeros(n//2+1, complex)
    spectrum[bins] = np.exp(2j*np.pi*rng.random(len(bins)))
    wave = np.fft.irfft(spectrum, n)
    wave = np.rint(wave*4700/max(abs(wave))).astype(np.int64)
    settle = 50000
    wet = np.r_[wave[-settle:], wave]
    transitions = np.r_[np.full(12000, 8191), np.full(12000, -8192),
                        np.full(12000, 8191), np.zeros(60000)].astype(np.int64)
    signals = [rng.integers(-8192,8192,2048), np.zeros(settle), wet, transitions,
               np.zeros(128), np.full(256,2000), np.full(256,-3072), np.zeros(16)]
    samples = np.concatenate(signals).astype(np.int64)
    modes_hw = np.repeat([1,0,2,2,0,3,1,0], [len(s) for s in signals])
    packed = ((modes_hw << 16) | (samples & 16383)).astype('>u4')

    with tempfile.TemporaryDirectory(prefix='falc-rtl-') as tmp:
        work = Path(tmp)
        shutil.copy(FRA/'eom_sine_q13.mem', work)
        packed.tofile(work/'input.bin')
        for name,args in [
            ('xvlog',['-sv','-i',str(ROOT/'rtl'),str(ROOT/'rtl/complex_mode.v'),
                      str(ROOT/'rtl/falc_equalizer.sv'),str(FRA/'eom_fra_core.v'),
                      str(ROOT/'rtl/eom_falc_controller.v'), str(ROOT/'tests/test_controller.sv')]),
            ('xelab',['-timescale','1ns/1ps','tb','-s','controller_tb']),
            ('xsim',['controller_tb','-runall'])]:
            proc = subprocess.run([str(vivado_bin/name), *args], cwd=work, text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if proc.returncode or 'Fatal:' in proc.stdout:
                raise RuntimeError(proc.stdout)
        result = np.fromfile(work/'output.bin', dtype='<u2')
    assert len(result) == len(samples)
    y = ((result & 16383).astype(np.int32) ^ 8192) - 8192
    clip = result >> 14
    corr = correction_codes_q9(samples, modes, direct, frac)
    # Both wet and bypass data arrive ten rising edges after sampling; the
    # synchronous dry/wet/mute decision reaches the output on the following edge.
    delayed = np.r_[np.zeros(10, dtype=np.int64), samples[:-10]]
    delayed_corr = np.r_[np.zeros(10, dtype=np.int64), corr[:-10]]
    applied_mode = np.r_[0, modes_hw[:-1]]
    command = np.where(np.isin(applied_mode,[1,2]), delayed << 9, 0)
    command += np.where(applied_mode == 2, delayed_corr, 0)
    expected = np.clip((command+256) >> 9,-8192,8191)
    overflow = (command > 8191*512) | (command < -8192*512)
    sticky = np.zeros_like(clip)
    for i in range(1,len(clip)):
        sticky[i] = overflow[i] or (sticky[i-1] and modes_hw[i] != 0)
    np.testing.assert_array_equal(y, expected)
    np.testing.assert_array_equal(clip,sticky)
    assert np.any(overflow & (expected == 8191)) and np.any(overflow & (expected == -8192))
    wet_start = len(signals[0])+settle
    assert not clip[wet_start:wet_start+len(wet)].any()
    assert not np.any(y[wet_start+len(wet)+len(transitions)-1024:wet_start+len(wet)+len(transitions)])
    offset = wet_start+settle
    ratio = np.fft.rfft(y[offset:offset+n])[bins]/np.fft.rfft(wave)[bins]
    ratio *= np.exp(2j*np.pi*frequencies*10/ADC_HZ)
    target = broad_filter(frequency_variable(frequencies), shape)
    db = 20*np.log10(abs(ratio/target))
    deg = np.angle(ratio/target,deg=True)
    within = (frequencies>=30000)&(frequencies<=800000)
    assert max(abs(db[within])) < .1 and max(abs(deg[within])) < .5
    table = pd.DataFrame(dict(frequency_hz=frequencies, target_gain_db=20*np.log10(abs(target)),
                         target_phase_deg=np.angle(target,deg=True), rtl_gain_db=20*np.log10(abs(ratio)),
                         rtl_phase_deg=np.angle(ratio,deg=True), error_db=db,error_deg=deg))
    (ROOT/'validation').mkdir(exist_ok=True)
    table.to_csv(ROOT/'validation/rtl_bode.csv',index=False,float_format='%.8g')
    metrics = dict(checked_adc_samples=len(y), checked_frequencies=len(frequencies),
                   bypass_latency_clocks=10, correction_sample_rate_hz=ADC_HZ/4,
                   worst_gain_error_db_30_800_khz=max(abs(db[within])),
                   worst_phase_error_deg_30_800_khz=max(abs(deg[within])),
                   clipped_positive_samples=int(np.sum(overflow & (expected==8191))),
                   clipped_negative_samples=int(np.sum(overflow & (expected==-8192))))
    print(json.dumps(metrics,indent=2))
    (ROOT/'validation/rtl_checks.json').write_text(json.dumps(metrics,indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vivado-bin',type=Path,default=Path('/home/levlabcukomen/tools/Vivado/2024.1/bin'))
    main(parser.parse_args().vivado_bin)
