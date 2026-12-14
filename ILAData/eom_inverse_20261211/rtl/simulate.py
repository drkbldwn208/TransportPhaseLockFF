"""Run a multisine through the actual clocked RTL and measure the complex gain."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.signal import sosfreqz
from modal_design import ADC_HZ, MODE_HZ, Q17, make_modes, response, write_parameters

HERE = Path(__file__).resolve().parent


def verify(sos_file, output, vivado_bin, quick=False):
    output.mkdir(parents=True, exist_ok=True)
    sos = np.loadtxt(sos_file, delimiter=',', skiprows=1, ndmin=2)
    modes, direct_int, direct_frac = make_modes(sos)
    write_parameters(output, modes, direct_int, direct_frac)

    # One FFT-periodic multisine. Long warm-up uses the actual slowest pole.
    # 125 Hz bins split the three ~210 kHz modes. Keep whole ADC cycles.
    n = 125000 if quick else 1000000
    bin_hz = ADC_HZ/n
    actual_poles = np.array([1 + complex(m[0],m[1])/(Q17*2**m[6]) for m in modes])
    radii = abs(actual_poles)
    tau_s = -1/(MODE_HZ*np.log(radii.max()))
    n_settle = int(np.ceil(10*tau_s*ADC_HZ/4))*4
    grid = np.unique(np.r_[np.arange(1000,1000000,5000), np.arange(30e3,105001,2000),
                           np.arange(155e3,185001,1000), np.arange(201e3,230001,250),
                           np.arange(288e3,307001,500), np.arange(515e3,582e3,1000),
                           np.round(np.angle(actual_poles)*MODE_HZ/(2*np.pi)), 1e6])
    bins = np.unique(np.maximum(1,np.rint(grid/bin_hz).astype(int)))
    f = bin_hz*bins
    h = response(f, modes, direct_int, direct_frac)
    rng = np.random.default_rng(6219)
    fft = np.zeros(n//2+1, dtype=complex)
    fft[bins] = np.exp(2j*np.pi*rng.uniform(size=len(bins)))
    wave = np.fft.irfft(fft, n)
    fft[bins] *= h
    wet_wave = np.fft.irfft(fft, n)
    scale = 5200/max(np.max(abs(wave)), np.max(abs(wet_wave)))
    wave = np.rint(wave*scale).astype(np.int16)
    # Keep the phase continuous between warm-up and measured FFT window.
    signal = np.r_[wave[np.arange(-n_settle,0)%n], wave]
    bypass = rng.integers(-8192,8192,4096, dtype=np.int16)
    dense_hz = np.linspace(0, 1e6, 50001)
    dense_h = response(dense_hz, modes, direct_int, direct_frac)
    fpeak = dense_hz[np.argmax(abs(dense_h))]
    n_test = max(n_settle, int(0.002*ADC_HZ))
    # Peak-gain sinusoid tests physical output headroom and sticky clipping.
    clip_wave = np.rint(8170*np.cos(2*np.pi*fpeak*np.arange(n_test)/ADC_HZ)).astype(np.int16)
    zero_n = n_settle + 32768
    seq = (bypass, signal, clip_wave, np.zeros(zero_n,dtype=np.int16), np.zeros(128,dtype=np.int16))
    samples = np.concatenate(seq)
    settings = np.repeat([1,2,2,2,0], [len(a) for a in seq])
    packed = (settings.astype(np.uint32)<<16) | (samples.astype(np.int32)&0x3fff)

    with tempfile.TemporaryDirectory(prefix='eom-inverse-xsim-') as tmp:
        work = Path(tmp)
        packed.astype('>u4').tofile(work/'input.bin')
        cmds = [
            ('xvlog','-sv','-i',str(output.resolve()),str(HERE/'complex_mode.v'),str(HERE/'eom_equalizer.sv'),str(HERE/'test_equalizer.sv')),
            ('xelab','-timescale','1ns/1ps','tb','-s','candidate'),
            ('xsim','candidate','-runall'),
        ]
        for program,*args in cmds:
            with (output/(program+'.log')).open('w') as log:
                subprocess.run([str(vivado_bin/program),*args], check=True, cwd=work, stdout=log, stderr=subprocess.STDOUT)
        result = np.fromfile(work/'output.bin', dtype='<u2')
    assert len(result)==len(samples), (len(result),len(samples))
    y = ((result & 0x3fff)^0x2000).astype(np.int32) - 0x2000
    clip = (result & 0x4000) != 0
    n0=len(bypass)
    np.testing.assert_array_equal(y[12:n0],bypass[2:-10])
    j=n0+n_settle
    assert not clip[:j+n].any()
    measured = np.fft.rfft(y[j:j+n])[bins] / np.fft.rfft(wave)[bins]
    # Remove the TEN-CLOCK matched digital bypass phase for a filter/bypass ratio.
    measured *= np.exp(2j*np.pi*f*10/ADC_HZ)
    _,sos_target = sosfreqz(sos, worN=f, fs=MODE_HZ)
    box = (np.sinc(f/MODE_HZ)/np.sinc(f/ADC_HZ))**2
    target = 1 + box*(sos_target - 1)
    dense_sos = sosfreqz(sos, worN=dense_hz, fs=MODE_HZ)[1]
    dense_target = 1 + (dense_sos-1)*(np.sinc(dense_hz/MODE_HZ)/np.sinc(dense_hz/ADC_HZ))**2
    ratio = measured/h
    error_db = 20*np.log10(abs(ratio))
    error_deg = np.angle(ratio, deg=True)
    ideal_poles = np.array([np.roots(s[3:])[np.argmax(np.roots(s[3:]).imag)] for s in sos])
    with (output/'rtl_response.csv').open('w') as stream:
        writer = csv.writer(stream)
        writer.writerow(['frequency_hz','ideal_real','ideal_imag','predicted_real','predicted_imag','simulated_real','simulated_imag','simulation_error_db','simulation_error_deg'])
        writer.writerows(zip(f,target.real,target.imag,h.real,h.imag,measured.real,measured.imag,error_db,error_deg))
    zero_window = y[-128-32768:-128]
    clip_flag=bool(clip[j+n+n_test-1])
    if np.max(abs(dense_h))>1.03:
        assert clip_flag, "Peak-gain tone should have clipped."
    assert not clip[-1] and np.max(abs(y[-100:]))==0
    assert np.max(abs(error_db))<0.1 and np.max(abs(error_deg))<1.0, (np.max(abs(error_db)), np.max(abs(error_deg)))
    sinescale = abs(np.fft.rfft(wave)[bins]).min()*2/n
    metrics = dict(
        inverse_sos_sha256=hashlib.sha256(sos_file.read_bytes()).hexdigest(),
        modes=len(modes), sample_rate_hz=ADC_HZ, correction_rate_hz=MODE_HZ, bypass_delay_adc_clocks=10,
        num_test_tones=len(f), elapsed_simulated_ms=len(samples)/ADC_HZ*1000,
        min_tone_peak_adc_codes=sinescale,
        multisine_peak_adc_codes=int(max(abs(wave))), multisine_peak_dac_codes=int(max(abs(y[j:j+n]))),
        max_simulation_error_db=float(np.max(abs(error_db))), max_simulation_error_deg=float(np.max(abs(error_deg))),
        max_float_to_quantized_db=float(np.max(abs(20*np.log10(abs(dense_h/dense_target))))),
        max_float_to_quantized_deg=float(np.max(abs(np.angle(dense_h/dense_target,deg=True)))),
        maximum_pole_radius=float(max(radii)), mode_ringdown_tau_max_us=float(tau_s*1e6),
        max_pole_center_quantization_hz=float(max(abs(np.angle(actual_poles/ideal_poles))*MODE_HZ/(2*np.pi))),
        max_pole_full_width_quantization_hz=float(max(abs(np.log(abs(actual_poles/ideal_poles))))*MODE_HZ/np.pi),
        largest_bounded_state_codes=max(m[-1] for m in modes), state_capacity_codes=32768,
        max_filter_gain_db_dc_to_1mhz=float(20*np.log10(max(abs(dense_h)))), max_filter_gain_hz=float(fpeak),
        max_sine_input_peak_codes_dc_to_1mhz=float(8191/max(abs(dense_h))), high_amplitude_clip=clip_flag,
        late_zero_input_peak_dac_codes=int(max(abs(zero_window))), late_zero_input_rms_dac_codes=float(np.sqrt(np.mean(zero_window.astype(float)**2))),
        adc_sample_width_bits=14, state_fractional_bits=9, signed_state_width_bits=25,
        estimated_DSP48_multipliers=3*len(modes)+int(direct_int!=0))
    (output/'rtl_metrics.json').write_text(json.dumps(metrics, indent=2)+'\n')
    print(json.dumps(metrics,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sos',type=Path,default=HERE.parent/'inverse_sos.csv')
    p.add_argument('--out',type=Path,default=HERE)
    p.add_argument('--vivado-bin',type=Path,default=Path('/home/levlabcukomen/tools/Vivado/2024.1/bin'))
    p.add_argument('--quick',action='store_true')
    args=p.parse_args()
    verify(args.sos,args.out,args.vivado_bin,args.quick)
