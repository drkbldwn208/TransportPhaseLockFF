"""Assess transport-PLL I/Q correction using measured L and a sampled RF model.

No FPGA/project files are changed. Phase PSDs have units rad^2/Hz, one-sided.
The RF detector is nonlinear; propagation through the measured feedback loop
is small-signal. Absolute noise PSDs are conditional on the explicit white
receiver-noise assumption below, not measurements of the laser's noise.
"""
from pathlib import Path
import ctypes
import hashlib
import json
import subprocess
import tempfile
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from numba import njit
from scipy import signal
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares


OUT = Path(__file__).resolve().parent
AUDIT = OUT.parent
PROJECT = OUT.parents[2]
TF_FILE = Path('/home/levlabcukomen/Downloads/transfer_functions_20260628_055233.csv')
RAW_FILE = Path('/home/levlabcukomen/Downloads/sweep_err_inj_20260628_055233.csv')
FS_HZ = 1.96608e9
FABRIC_HZ = FS_HZ / 8
EXTRA_DELAY_S = 2 / FABRIC_HZ
PHASE_LSB_RAD = np.pi / 512
ADC_PEAK_CODES = 0.30 * 32768  # assumed amplitude; comfortably below CORDIC limit
COEFFICIENT_SCALE = 2**16     # signed 18-bit coefficient, 16 fractional bits
DURATION_S = 0.050

# Reference gain ratio is inferred from the measured 5.605-degree 2-theta ripple.
# Beat imbalance is an explicitly assumed, similar-but-not-identical example.
REFERENCE_GAIN = 0.8217710729705783
REFERENCE_SKEW_RAD = 0.0
BEAT_GAIN = 0.86
BEAT_SKEW_RAD = np.deg2rad(4.0)
# Treat the measured non-periodic phase residual as equivalent WHITE receiver
# noise for this test. Its actual spectrum and origin have not been measured.
RESIDUAL_RMS_RAD = np.deg2rad(1.1150081184958265)
NOISE_SIGMA_CODES = ADC_PEAK_CODES * RESIDUAL_RMS_RAD * np.sqrt(REFERENCE_GAIN)


def wrap(x):
    return (x + np.pi) % (2*np.pi) - np.pi


def correction_coefficients(gain, skew_rad):
    """I is unchanged; Q_corrected = a*Q + b*I; no common amplitude multiplier."""
    a = 1 / (gain * np.cos(skew_rad))
    b = -np.tan(skew_rad)
    return np.rint(np.array([a, b]) * COEFFICIENT_SCALE) / COEFFICIENT_SCALE


def loop_model(f_hz, parameters):
    """L = f0/(j f) * (1 + fi/(j f)) * exp(-j 2 pi f tau)."""
    f0_hz, fi_hz, delay_s = parameters
    return f0_hz/(1j*f_hz) * (1 + fi_hz/(1j*f_hz)) * np.exp(-2j*np.pi*f_hz*delay_s)


def fit_loop(f_hz, measured_loop, minimum_hz=2000):
    use = f_hz >= minimum_hz
    def residual(x):
        parameters = (x[0]*1e3, x[1], x[2]*1e-6)
        ratio = loop_model(f_hz[use], parameters) / measured_loop[use]
        return np.r_[np.log(abs(ratio)), np.angle(ratio)]
    result = least_squares(residual, [120, 190, 1.65],
                           bounds=([1, 0, 0], [1000, 10000, 10]))
    parameters = np.array([result.x[0]*1e3, result.x[1], result.x[2]*1e-6])
    ratio = loop_model(f_hz[use], parameters) / measured_loop[use]
    return parameters, dict(minimum_fit_hz=minimum_hz,
                           magnitude_residual_rms_db=float(np.std(20*np.log10(abs(ratio)))),
                           phase_residual_rms_deg=float(np.std(np.angle(ratio, deg=True))))


def interpolate_loop(f_hz, measured_loop, output_hz):
    # Log-frequency interpolation of log magnitude and continuous phase.
    # This function is only called INSIDE the measured frequency range.
    assert np.min(output_hz) >= f_hz[0] and np.max(output_hz) <= f_hz[-1]*(1+1e-12)
    x = np.log(f_hz)
    magnitude = PchipInterpolator(x, np.log(abs(measured_loop)))(np.log(output_hz))
    phase = PchipInterpolator(x, np.unwrap(np.angle(measured_loop)))(np.log(output_hz))
    return np.exp(magnitude + 1j*phase)


def margins(f_hz, measured_loop):
    # Ignore noisy very-low-frequency phase crossings: inspect the crossover band.
    f_dense = np.geomspace(2000, f_hz[-1], 30000)
    response = interpolate_loop(f_hz, measured_loop, f_dense)
    magnitude_db = 20*np.log10(abs(response))
    phase_deg = np.unwrap(np.angle(response))*180/np.pi
    crossings = np.flatnonzero(np.diff(np.sign(magnitude_db)))
    assert len(crossings) == 1
    k = crossings[0]
    log_fc = np.interp(0, magnitude_db[k:k+2][::-1], np.log(f_dense[k:k+2])[::-1])
    fc_hz = np.exp(log_fc)
    phase_margin_deg = 180 + np.interp(log_fc, np.log(f_dense), phase_deg)
    phase_crossings = np.flatnonzero(np.diff(np.sign(phase_deg+180)))
    assert len(phase_crossings) == 1
    k = phase_crossings[0]
    log_fg = np.interp(-180, phase_deg[k:k+2][::-1], np.log(f_dense[k:k+2])[::-1])
    gain_margin_db = -np.interp(log_fg, np.log(f_dense), magnitude_db)
    sensitivity = 1/(1+response)
    complementary = response/(1+response)
    j = np.argmax(abs(sensitivity))
    return dict(crossover_hz=float(fc_hz), phase_margin_deg=float(phase_margin_deg),
                phase_crossover_hz=float(np.exp(log_fg)), gain_margin_db=float(gain_margin_db),
                sensitivity_peak=float(abs(sensitivity[j])),
                sensitivity_peak_db=float(20*np.log10(abs(sensitivity[j]))),
                sensitivity_peak_hz=float(f_dense[j]),
                detector_noise_transfer_peak=float(np.max(abs(complementary))))


def load_vendor_model():
    """Use existing generated AMD model for the noise-free fixed-point check."""
    directory = Path(tempfile.mkdtemp(prefix='transport_iq_correction_'))
    archive = PROJECT / 'TransportPhaseLockFF.gen/sources_1/ip/cordic_arctan/cmodel/cordic_v6_0_bitacc_cmodel_lin64.zip'
    with zipfile.ZipFile(archive) as source:
        source.extractall(directory)
    subprocess.run(['g++', '-O2', '-shared', '-fPIC', str(AUDIT/'cordic_model.cpp'),
                    f'-I{directory}', f'-L{directory}', '-lIp_cordic_v6_0_bitacc_cmodel',
                    f'-Wl,-rpath,{directory}', '-o', str(directory/'model.so')], check=True)
    ctypes.CDLL(str(directory/'libgmp.so.11'), mode=ctypes.RTLD_GLOBAL)
    model = ctypes.CDLL(str(directory/'model.so'))
    array = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    model.transport_atan.argtypes = [array, array, array, ctypes.c_size_t]
    model.transport_atan.restype = ctypes.c_int
    def evaluate(i_codes, q_codes):
        ii = np.ascontiguousarray(i_codes, dtype=float)
        qq = np.ascontiguousarray(q_codes, dtype=float)
        phase_codes = np.zeros(ii.size)
        assert model.transport_atan(ii, qq, phase_codes, ii.size) == 0
        return phase_codes*PHASE_LSB_RAD
    return evaluate


def adc_quantize(x):
    return 4*np.clip(np.rint(x/4), -8192, 8191)


@njit
def receiver_noise_record(n_samples, bin_size, sigma_codes, coefficients, seed):
    """RF-rate nonlinear detector with ADC quantization and phase quantization.

    Both cases use exactly the same four channel-noise sequences. Independent
    equal-variance noise is added AFTER the channel imbalance. No optical phase
    noise is invented. Output is comparator-added noise 2*delta_ref-delta_beat.
    Phase quantization approximates the CORDIC's 12-bit output; internal CORDIC
    iterations are validated separately with the actual vendor model.
    """
    np.random.seed(seed)
    output = np.zeros((2, n_samples//bin_size))
    accum_before = 0.0
    accum_after = 0.0
    minimum_margin = 32768.0
    # 85 MHz / 1.96608 GHz = 2125 / 49152. Use exact periodic phase to avoid
    # floating-point accumulator drift. White noise prevents coherent quantizer
    # lines from being confused with broadband quantization noise.
    period = 49152
    phase_reference = np.empty(period)
    phase_beat = np.empty(period)
    i_reference = np.empty(period)
    q_reference = np.empty(period)
    i_beat = np.empty(period)
    q_beat = np.empty(period)
    for k in range(period):
        theta = 2*np.pi*((2125*k) % period)/period + 0.31
        theta_b = 2*theta + 0.47
        phase_reference[k] = theta
        phase_beat[k] = theta_b
        i_reference[k] = ADC_PEAK_CODES*np.cos(theta)
        q_reference[k] = ADC_PEAK_CODES*REFERENCE_GAIN*np.sin(theta+REFERENCE_SKEW_RAD)
        i_beat[k] = ADC_PEAK_CODES*np.cos(theta_b)
        q_beat[k] = ADC_PEAK_CODES*BEAT_GAIN*np.sin(theta_b+BEAT_SKEW_RAD)
    for n in range(n_samples):
        k = n % period
        ir = 4*np.rint((i_reference[k]+sigma_codes*np.random.randn())/4)
        qr = 4*np.rint((q_reference[k]+sigma_codes*np.random.randn())/4)
        ib = 4*np.rint((i_beat[k]+sigma_codes*np.random.randn())/4)
        qb = 4*np.rint((q_beat[k]+sigma_codes*np.random.randn())/4)
        qc_r = np.rint(coefficients[0]*qr+coefficients[1]*ir)
        qc_b = np.rint(coefficients[2]*qb+coefficients[3]*ib)
        peak = max(abs(ir), abs(qr), abs(ib), abs(qb), abs(qc_r), abs(qc_b))
        minimum_margin = min(minimum_margin, 16384-peak)
        pr = PHASE_LSB_RAD*np.floor(np.arctan2(qr, ir)/PHASE_LSB_RAD)
        pb = PHASE_LSB_RAD*np.floor(np.arctan2(qb, ib)/PHASE_LSB_RAD)
        pc_r = PHASE_LSB_RAD*np.floor(np.arctan2(qc_r, ir)/PHASE_LSB_RAD)
        pc_b = PHASE_LSB_RAD*np.floor(np.arctan2(qc_b, ib)/PHASE_LSB_RAD)
        er = (pr-phase_reference[k]+np.pi) % (2*np.pi)-np.pi
        eb = (pb-phase_beat[k]+np.pi) % (2*np.pi)-np.pi
        ec_r = (pc_r-phase_reference[k]+np.pi) % (2*np.pi)-np.pi
        ec_b = (pc_b-phase_beat[k]+np.pi) % (2*np.pi)-np.pi
        accum_before += 2*er-eb
        accum_after += 2*ec_r-ec_b
        if n % bin_size == bin_size-1:
            output[0, n//bin_size] = accum_before/bin_size
            output[1, n//bin_size] = accum_after/bin_size
            accum_before = 0.0
            accum_after = 0.0
    return output, minimum_margin


def low_frequency_psd(record, first_bin_size):
    """Analysis decimator only; not a proposed filter in the feedback path.

    First boxcar preserves low frequencies, then a steep FIR removes RF-image
    residue before downsampling to 480 kS/s. Compare 64 vs 128 first-bin sizes
    to test whether measurement aliasing affects the reported 1--200 kHz band.
    """
    input_rate = FS_HZ/first_bin_size
    final_rate = 480000.0
    factor = int(round(input_rate/final_rate))
    assert np.isclose(input_rate/factor, final_rate)
    taps = signal.firwin(factor*128+1, 220000, window=('kaiser', 8.6), fs=input_rate)
    reduced = signal.resample_poly(record, up=1, down=factor, axis=1, window=taps)
    reduced = reduced[:, 256:-256]  # remove analysis-filter endpoint transients
    f, psd = signal.welch(reduced, fs=final_rate, nperseg=4096, noverlap=2048,
                          detrend='constant', axis=1, scaling='density')
    return f, psd, reduced


def band_power(f, psd, low, high):
    use = (f >= low) & (f <= high)
    return float(np.trapz(psd[use], f[use]))


def log_bin_for_plot(f_hz, psd):
    """Average PSD values within frequency bins; leave exported data unchanged."""
    edges=np.geomspace(500,200001,85)
    centers=[]
    values=[]
    for left,right in zip(edges[:-1],edges[1:]):
        use=(f_hz>=left)&(f_hz<right)
        if np.any(use):
            centers.append(np.exp(np.mean(np.log(f_hz[use]))))
            values.append(np.mean(psd[use]))
    return np.array(centers),np.array(values)


def main():
    OUT.mkdir(exist_ok=True)
    data = pd.read_csv(TF_FILE)
    raw = pd.read_csv(RAW_FILE)
    f = data.freq_hz.to_numpy()
    measured_loop = data.L_real.to_numpy()+1j*data.L_imag.to_numpy()
    pre = raw.e_pre_I.to_numpy()+1j*raw.e_pre_Q.to_numpy()
    post = raw.e_post_I.to_numpy()+1j*raw.e_post_Q.to_numpy()
    control = raw.ctrl_I.to_numpy()+1j*raw.ctrl_Q.to_numpy()
    assert np.allclose(f, raw.freq_hz)
    assert np.allclose(measured_loop, -pre/post)
    # This export uses C with the negative controller polarity: L = -P*C.
    measured_p = data.P_real.to_numpy()+1j*data.P_imag.to_numpy()
    measured_c = data.C_real.to_numpy()+1j*data.C_imag.to_numpy()
    assert np.allclose(measured_loop, -measured_p*measured_c)
    assert np.allclose(measured_c, control/post)
    assert np.all(raw.ctrl_overflow == 0)
    parameters, fit_quality = fit_loop(f, measured_loop)
    delayed_loop = measured_loop*np.exp(-2j*np.pi*f*EXTRA_DELAY_S)
    margin_rows = {name:margins(f, response) for name,response in [
        ('measured', measured_loop), ('two_added_clocks', delayed_loop),
        ('both_PI_gains_times_0p7', 0.7*measured_loop)]}
    print('Loop fit and margins:', parameters, margin_rows, flush=True)
    coefficients = np.r_[correction_coefficients(REFERENCE_GAIN, REFERENCE_SKEW_RAD),
                         correction_coefficients(BEAT_GAIN, BEAT_SKEW_RAD)]
    # Check the geometric inverse itself independently of phase quantization.
    test_angle=np.linspace(-np.pi,np.pi,10000,endpoint=False)
    for k,(gain,skew) in enumerate([(REFERENCE_GAIN,REFERENCE_SKEW_RAD),(BEAT_GAIN,BEAT_SKEW_RAD)]):
        ii=np.cos(test_angle);qq=gain*np.sin(test_angle+skew)
        aa,bb=coefficients[2*k:2*k+2]
        assert np.max(abs(wrap(np.arctan2(aa*qq+bb*ii,ii)-test_angle))) < 2e-5

    # Actual vendor CORDIC model: exact 25-us periodic tone record, no noise.
    print('Checking static correction using AMD bit-accurate CORDIC model.', flush=True)
    cordic = load_vendor_model()
    period = 49152
    theta = 2*np.pi*((2125*np.arange(period)) % period)/period+0.31
    phases = [theta, 2*theta+0.47]
    gains = [REFERENCE_GAIN, BEAT_GAIN]
    skews = [REFERENCE_SKEW_RAD, BEAT_SKEW_RAD]
    detector_errors = []
    static_metrics = []
    for branch,phase in enumerate(phases):
        ii = adc_quantize(ADC_PEAK_CODES*np.cos(phase))
        qq = adc_quantize(ADC_PEAK_CODES*gains[branch]*np.sin(phase+skews[branch]))
        aa,bb = coefficients[2*branch:2*branch+2]
        qc = np.rint(aa*qq+bb*ii)
        before = wrap(cordic(ii,qq)-phase)
        after = wrap(cordic(ii,qc)-phase)
        detector_errors.append([before,after])
        static_metrics.append(dict(branch=['85_MHz','170_MHz'][branch],
                                   gain_ratio=gains[branch], skew_deg=float(np.rad2deg(skews[branch])),
                                   before_ripple_rms_deg=float(np.rad2deg(np.std(before))),
                                   after_ripple_rms_deg=float(np.rad2deg(np.std(after))),
                                   before_mean_deg=float(np.rad2deg(np.mean(before))),
                                   after_mean_deg=float(np.rad2deg(np.mean(after)))))
    detector_errors = np.array(detector_errors)
    comparator = 2*detector_errors[0]-detector_errors[1]
    comparator -= np.mean(comparator,axis=1,keepdims=True)
    harmonics = 2*np.fft.rfft(comparator, axis=1)/period
    line_f = np.fft.rfftfreq(period,1/FS_HZ)
    low_line_mask = (line_f >= 1000) & (line_f <= 200000)
    line_loop = interpolate_loop(f,measured_loop,line_f[low_line_mask])
    line_T = line_loop/(1+line_loop)
    vendor_low_rms = np.sqrt(np.sum(abs(harmonics[:,low_line_mask]*line_T)**2,axis=1)/2)

    # Conditional RF-frequency extrapolation: discrete integrator + PI + delay.
    # The measured sweep ENDS AT 200 kHz. These RF spur values are model-only.
    rf_predictions = []
    for rf_hz in [170e6,340e6]:
        j=np.argmin(abs(line_f-rf_hz))
        integrator_mag = parameters[0]*np.pi/(FS_HZ*np.sin(np.pi*rf_hz/FS_HZ))
        # Bound T for this assumed |L| regardless of the unknown RF delay phase.
        T_bound = integrator_mag/(1-integrator_mag)
        for condition in range(2):
            peak = float(abs(harmonics[condition,j])*T_bound)
            rf_predictions.append(dict(frequency_hz=rf_hz, corrected=bool(condition),
                                       detector_peak_rad=float(abs(harmonics[condition,j])),
                                       assumed_loop_magnitude=float(integrator_mag),
                                       modeled_output_peak_rad=peak,
                                       small_PM_sideband_dbc=float(20*np.log10(max(peak/2,1e-30)))))

    print('Simulating RF-rate receiver noise; 50 ms at 1.96608 GS/s.',flush=True)
    n_samples=int(round(DURATION_S*FS_HZ/128))*128
    record64, margin_codes=receiver_noise_record(n_samples,64,NOISE_SIGMA_CODES,coefficients,20261130)
    assert margin_codes>0, 'Corrected samples violated documented CORDIC input range.'
    print('RF simulation complete; forming low-frequency PSDs.',flush=True)
    f_psd, psd64, reduced=low_frequency_psd(record64,64)
    record128=record64.reshape(2,-1,2).mean(axis=2)
    f_check,psd128,_=low_frequency_psd(record128,128)
    assert np.allclose(f_psd,f_check)
    use=(f_psd>=f[0]) & (f_psd<=f[-1])
    ff=f_psd[use]
    L=interpolate_loop(f,measured_loop,ff)
    L_after=L*np.exp(-2j*np.pi*ff*EXTRA_DELAY_S)
    T=L/(1+L)
    T_after=L_after/(1+L_after)
    detector_psd=psd64[:,use]
    output_psd=np.array([detector_psd[0]*abs(T)**2,detector_psd[1]*abs(T_after)**2])
    output_after_no_delay=detector_psd[1]*abs(T)**2
    # Small-noise analytic check: average the atan2 noise gradient around the
    # ellipse. The correction does not average or remove additive receiver noise.
    sigma_relative=NOISE_SIGMA_CODES/ADC_PEAK_CODES
    variance_before=sigma_relative**2/(np.array(gains)*np.cos(skews))
    variance_after=.5*sigma_relative**2*(1+np.sum(coefficients.reshape(2,2)**2,axis=1))
    quantization_variance=PHASE_LSB_RAD**2/12
    expected_white_psd=2/FS_HZ*np.array([
        4*variance_before[0]+variance_before[1]+5*quantization_variance,
        4*variance_after[0]+variance_after[1]+5*quantization_variance])
    white_band=(ff>=1000)&(ff<=100000)
    simulated_white_psd=np.mean(detector_psd[:,white_band],axis=1)
    assert np.all(abs(simulated_white_psd/expected_white_psd-1)<.10)
    bands={}
    for lo,hi in [(1000,10000),(10000,100000),(1000,200000)]:
        key=f'{lo:g}_{hi:g}_Hz'
        p_before=band_power(ff,output_psd[0],lo,hi)
        p_after=band_power(ff,output_psd[1],lo,hi)
        p_after_no_delay=band_power(ff,output_after_no_delay,lo,hi)
        bands[key]=dict(before_rms_rad=np.sqrt(p_before),after_rms_rad=np.sqrt(p_after),
                        after_no_delay_rms_rad=np.sqrt(p_after_no_delay),
                        after_over_before_power_db=10*np.log10(p_after/p_before),
                        after_no_delay_over_before_power_db=10*np.log10(p_after_no_delay/p_before),
                        analysis_decimation_change_db=[10*np.log10(
                            band_power(f_psd,psd128[k],lo,hi)/band_power(f_psd,psd64[k],lo,hi))
                            for k in range(2)])
    # Fixed-point, coherent noise-free lines are not a universal noise floor.
    noise_free_lines=pd.DataFrame({'frequency_hz':line_f[low_line_mask],
                                  'detector_before_peak_rad':abs(harmonics[0,low_line_mask]),
                                  'detector_after_peak_rad':abs(harmonics[1,low_line_mask]),
                                  'output_before_peak_rad':abs(harmonics[0,low_line_mask]*line_T),
                                  'output_after_peak_rad':abs(harmonics[1,low_line_mask]*line_T)})
    noise_free_lines.to_csv(OUT/'noise_free_quantization_lines.csv',index=False)
    pd.DataFrame(dict(frequency_hz=ff,
                     detector_before_rad2_per_Hz=detector_psd[0],
                     detector_after_rad2_per_Hz=detector_psd[1],
                     output_before_rad2_per_Hz=output_psd[0],
                     output_after_with_2_clocks_rad2_per_Hz=output_psd[1],
                     output_after_no_added_delay_rad2_per_Hz=output_after_no_delay,
                     T_magnitude=abs(T),S_magnitude=abs(1/(1+L)))).to_csv(OUT/'simulated_phase_psd.csv',index=False)
    np.savez_compressed(OUT/'simulated_detector_record.npz',
                        phase_error_before_rad=reduced[0],phase_error_after_rad=reduced[1],
                        sample_rate_hz=480000.0)
    summary=dict(source_files={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [TF_FILE,RAW_FILE]},
                 measured_frequency_range_hz=[float(f[0]),float(f[-1])],
                 raw_transfer_definition='L=-e_pre/e_post; P=e_pre/u; C=u/e_post; L=-P*C',
                 loop_fit=dict(f0_hz=parameters[0],integral_corner_hz=parameters[1],delay_s=parameters[2],**fit_quality),
                 loop_fit_range_checks=[dict(minimum_hz=lo,parameters=fit_loop(f,measured_loop,lo)[0].tolist())
                                        for lo in [1000,5000,10000]],
                 margins=margin_rows,added_delay_s=EXTRA_DELAY_S,
                 simulation=dict(sample_rate_hz=FS_HZ,duration_s=DURATION_S,rf_samples=n_samples,
                                 adc_peak_codes=ADC_PEAK_CODES,independent_noise_sigma_codes=NOISE_SIGMA_CODES,
                                 noise_assumption='Equal independent white noise in each ADC channel; level chosen from 85-MHz residual RMS, whose true spectrum is unknown.',
                                 static_correction_coefficients=coefficients.tolist(),coefficient_fraction_bits=16,
                                 minimum_headroom_to_documented_CORDIC_limit_codes=margin_codes,
                                 phase_output_model='atan2 with 12-bit phase quantization; static tests use vendor bit-accurate CORDIC',
                                 optical_phase_noise='Not included: plots show detector-added residual only.'),
                 static_detector_metrics=static_metrics,
                 white_noise_sanity_check=dict(analytic_psd_rad2_per_Hz=expected_white_psd.tolist(),
                                               simulated_psd_rad2_per_Hz=simulated_white_psd.tolist()),
                 noise_free_vendor_model_output_1k_200k_rms_rad=vendor_low_rms.tolist(),
                 rf_spur_extrapolation=rf_predictions,noise_bands=bands)
    (OUT/'results.json').write_text(json.dumps(summary,indent=2)+'\n')

    plt.rcParams.update({'font.size':11,'axes.grid':True,'grid.alpha':.22})
    fig,axes=plt.subplots(2,2,figsize=(13,9),constrained_layout=True)
    colors=['#d97918','#2369ad']
    angle=np.linspace(-np.pi,np.pi,4096,endpoint=False)
    for branch,(gain,skew) in enumerate(zip(gains,skews)):
        ii=np.cos(angle);qq=gain*np.sin(angle+skew)
        aa,bb=coefficients[2*branch:2*branch+2]
        e_before=wrap(np.arctan2(qq,ii)-angle)
        e_after=wrap(np.arctan2(aa*qq+bb*ii,ii)-angle)
        axes[0,0].plot(np.rad2deg(angle),np.rad2deg(e_before-np.mean(e_before)),
                       label=f'{[85,170][branch]} MHz before',ls=['-','--'][branch],color=colors[branch])
        axes[0,0].plot(np.rad2deg(angle),np.rad2deg(e_after-np.mean(e_after)),color='0.2',lw=1,
                       label='After correction (both)' if branch==0 else None)
    axes[0,0].set(xlabel='True RF phase [deg]',ylabel='Periodic phase error [deg]',
                  title='Static mismatch is corrected')
    axes[0,0].legend(fontsize=9)
    for k,label in enumerate(['Before correction','After correction']):
        for ax,values in [(axes[0,1],detector_psd[k]),(axes[1,0],output_psd[k])]:
            smooth_f,smooth_psd=log_bin_for_plot(ff,values)
            ax.loglog(ff,values,color=colors[k],alpha=.10,lw=.6)
            ax.loglog(smooth_f,smooth_psd,label=label+(' + 2 clocks' if k and ax is axes[1,0] else ''),
                      color=colors[k],lw=1.8)
    axes[0,1].set(xlabel='Offset frequency [Hz]',ylabel='Comparator-added PSD [rad²/Hz]',
                  title='Low-frequency detector noise: little change',xlim=(500,200000))
    axes[1,0].set(xlabel='Offset frequency [Hz]',ylabel='True phase-error contribution [rad²/Hz]',
                  title='Propagated through measured |L/(1+L)|²',xlim=(500,200000))
    for ax in [axes[0,1],axes[1,0]]:
        ax.axvspan(1000,10000,color='0.5',alpha=.10)
        ax.legend(fontsize=9)
    for k,label in enumerate(['Before','Corrected + 2 clocks']):
        selection=ff>=1000
        fs=ff[selection];p=output_psd[k,selection]
        cumulative=np.r_[0,np.cumsum(.5*(p[1:]+p[:-1])*np.diff(fs))]
        axes[1,1].semilogx(fs,np.sqrt(cumulative)*1000,label=label,color=colors[k])
    axes[1,1].set(xlabel='Upper integration frequency [Hz]',ylabel='RMS from 1 kHz [mrad]',
                  title='Detector-added residual; not total laser noise')
    axes[1,1].legend(fontsize=9)
    fig.suptitle('I/Q correction test — 85 MHz measured-equivalent mismatch; 170 MHz assumed mismatch\n'
                 'White receiver noise is assumed; absolute PSD is a simulation, not measured laser noise',fontsize=13)
    fig.savefig(OUT/'phase_noise_psd.png',dpi=170)
    plt.close(fig)

    fig,axes=plt.subplots(3,1,figsize=(11,10),sharex=True,constrained_layout=True)
    fd=np.geomspace(2000,200000,2000)
    ld=interpolate_loop(f,measured_loop,fd)
    for response,label,color,style in [(ld,'Measured loop','#d97918','-'),
          (ld*np.exp(-2j*np.pi*fd*EXTRA_DELAY_S),'Two added clocks','#2369ad','--'),
          (.7*ld,'Both PI gains ×0.7 (prediction)','#388049','-')]:
        axes[0].semilogx(fd,20*np.log10(abs(response)),label=label,color=color,ls=style)
        axes[1].semilogx(fd,np.unwrap(np.angle(response))*180/np.pi,color=color,ls=style)
        axes[2].semilogx(fd,20*np.log10(abs(1/(1+response))),color=color,ls=style)
    axes[0].axhline(0,color='k',lw=.8);axes[1].axhline(-180,color='k',lw=.8)
    axes[0].set(ylabel='Open-loop magnitude [dB]',title='Measured crossover ≈120 kHz; phase margin ≈18°')
    axes[1].set(ylabel='Open-loop phase [deg]')
    axes[2].set(ylabel='Disturbance sensitivity |S| [dB]',xlabel='Frequency [Hz]')
    axes[0].legend(fontsize=10)
    fig.savefig(OUT/'loop_margins.png',dpi=170)
    plt.close(fig)
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':
    main()
