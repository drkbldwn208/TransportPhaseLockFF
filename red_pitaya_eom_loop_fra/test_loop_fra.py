"""Synthetic in-loop tests with physical ADC gains, converter delay and a known return."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"red_pitaya_eom_fra"))
import loop_fra as fra


FREQ_WORD = round(209413.7*2**32/fra.rp_eom.CLOCK_HZ)
FREQ_HZ = FREQ_WORD*fra.rp_eom.CLOCK_HZ/2**32


def record_row(role, m=1+0j, sem=.0002, **overrides):
    row = dict(schema=fra.SCHEMA, routing_revision=2, role=role, eq_mode="bypass",
               fcw=FREQ_WORD, frequency_hz=FREQ_HZ, adc1_range_v=1., adc2_range_v=20.,
               m_real=m.real, m_imag=m.imag, m_sem=sem, reliable=True, flags="")
    return dict(row, **overrides)


def test_dual_analog_geometry_and_sensitivity():
    fs = 15_625_000.
    n = 62503
    phase = np.exp(2j*np.pi*FREQ_HZ*np.arange(n)/fs)
    loop = 1.05*np.exp(-2j)
    t_true = loop/(1+loop)
    equalizer = .76*np.exp(-2j*np.pi*FREQ_HZ*230e-9)
    adc1_gain, adc2_gain = .99*np.exp(.02j), .96*np.exp(-.03j)
    ranges = np.array([1., 20.])
    rng = np.random.default_rng(14)

    def measured_row(role, x1, x2):
        analog_v = np.real(phase[:, None]*np.array([x1*adc1_gain, x2*adc2_gain]))
        codes = np.rint(analog_v*8192/ranges + rng.normal(size=(n,2)))
        m, sem, ref_v, ref_sem = fra.fit_record(codes, FREQ_HZ, fs, ranges)
        assert abs(ref_v-abs(x2*adc2_gain)) < 0.0002 and ref_v > 5*ref_sem
        return record_row(role, m, sem)

    # X=IN1, Y=OUT1=E*X, R=OUT2 (FALC injection). Repeat phases and amplitudes differ.
    x = .15*np.exp(-.64j)
    r = .1*np.exp(.83j)
    through = measured_row("through", x, equalizer*x)
    closed = measured_row("closed", t_true*r/equalizer, r)
    split = measured_row("split", r, r)
    ref = {FREQ_WORD: through}
    result = fra.normalize_point(closed, ref)
    assert result["S_reliable"] and result["L_reliable"]
    assert abs(result["H"]-t_true) < .001
    assert abs(result["S"]-1/(1+loop)) < .001
    assert abs(result["L"]-loop) < .003
    electrical = fra.normalize_point(split, ref)
    assert abs(electrical["H"]-equalizer) < .001
    assert electrical["H_reliable"] and not electrical["S_reliable"]


def test_calibration_matching_and_unresolved_results():
    ref = record_row("through")
    c = {FREQ_WORD: ref}
    for params in [dict(eq_mode="filter"), dict(adc2_range_v=1.), dict(adc1_range_v=20.),
                   dict(schema="obsolete"), dict(frequency_hz=FREQ_HZ+1), dict(routing_revision=1)]:
        with pytest.raises(ValueError):
            fra.normalize_point(record_row("closed", **params), c)
    with pytest.raises(ValueError):
        fra.normalize_point(record_row("closed"), {})
    near_unity = fra.normalize_point(record_row("closed"), c)
    assert not near_unity["S_reliable"] and not near_unity["L_reliable"]
    assert "S_unresolved" in near_unity["flags"]
    near_zero = fra.normalize_point(record_row("closed", m=.00001, reliable=False,
                                                flags="tone_below_5sem"), c)
    assert near_zero["S_reliable"] and not near_zero["L_reliable"]
    unresolved = fra.normalize_point(record_row("closed"), {FREQ_WORD: dict(ref, m_sem=1.)})
    assert "unresolved_through" in unresolved["flags"] and not unresolved["H_reliable"]


def test_in2_reference_snr_and_polarity():
    fs = 15.625e6
    n = 20000
    rg = np.random.default_rng(42)
    raw = np.rint(np.c_[100*np.cos(2*np.pi*FREQ_HZ*np.arange(n)/fs),
                        .4*rg.normal(size=n)])
    m, _, ref_peak, ref_sem = fra.fit_record(raw, FREQ_HZ, fs, (1, 1))
    assert np.isnan(m) and ref_peak < 5*ref_sem
    m, _, _, _ = fra.fit_record(raw[:, ::-1], FREQ_HZ, fs, (1, 1))
    assert abs(m) < .001


class Register:
    def __init__(self, value):
        self.value = value
        self.writes = []

    def read(self, address):
        assert address == 8
        return self.value

    def write(self, address, word):
        self.writes.append((address, word))


def test_revision_guard_before_any_write(monkeypatch, tmp_path):
    # Earlier overlay has the same IP names and opposite DAC roles.
    ol = type("Board", (), {"eq_control": Register(2)})()
    def write(*args):
        pytest.fail("Legacy routing was written")
    monkeypatch.setattr(fra.rp_eom, "mute", write)
    monkeypatch.setattr(fra.rp_eom, "set_tone", write)
    with pytest.raises(RuntimeError, match="Wrong RP overlay"):
        fra.set_mode(ol, "bypass")
    with pytest.raises(RuntimeError, match="Wrong RP overlay"):
        fra.sweep(ol, [FREQ_HZ], tmp_path/"legacy.csv", role="closed")
    assert not ol.eq_control.writes and not (tmp_path/"legacy.csv").exists()
    path = tmp_path/"old.csv"
    path.write_text("fcw,real_v_per_code,imag_v_per_code\n1,1,0\n")
    with pytest.raises(ValueError, match="header"):
        fra.read_calibration(path)


def test_hardware_flags_interrupt_and_mode_change(monkeypatch, tmp_path):
    ol = type("Board", (), {"eq_control": Register(10)})()
    opts = dict(role="closed", amplitude_codes=32, repeats=1, settle_s=0)
    assert fra.read_mode(ol) == "bypass"
    fs = 15.625e6
    t = np.arange(10000)/fs
    pairs = np.rint(np.c_[32*np.sin(2*np.pi*FREQ_HZ*t), 80*np.sin(2*np.pi*FREQ_HZ*t)]).astype(np.int16)
    status = dict(sample_rate_hz=fs, adc1_rail=True, adc2_rail=True)
    muted = []
    monkeypatch.setattr(fra.rp_eom, "mute", lambda ol: muted.append(True))
    monkeypatch.setattr(fra.rp_eom, "set_tone", lambda ol, hz, a: hz)
    monkeypatch.setattr(fra.rp_eom, "capture", lambda ol, duration_s: (pairs, status))
    row, = fra.sweep(ol, [FREQ_HZ], tmp_path/"rail.csv", **opts)
    assert not row["reliable"] and "IN2_rail" in row["flags"] and "IN1_rail" in row["flags"]
    assert row["eq_mode"] == "bypass" and row["accepted"] == 0
    status.update(adc1_rail=False, adc2_rail=False)
    ol.eq_control.value = 11  # EQ clip bit
    row, = fra.sweep(ol, [FREQ_HZ], tmp_path/"clip.csv", **opts)
    assert not row["reliable"] and "equalizer_clip_latched" in row["flags"]
    ol.eq_control.value = 10
    row, = fra.sweep(ol, [FREQ_HZ], tmp_path/"through.csv", **dict(opts, role="through"))
    through = fra.read_calibration(tmp_path/"through.csv")
    assert through[FREQ_WORD]["reliable"] and row["reference_snr_min"] > 5
    assert abs(row["m_real"]-.4)<.002
    def stop(*args):
        raise KeyboardInterrupt()
    monkeypatch.setattr(fra.rp_eom, "capture", stop)
    with pytest.raises(KeyboardInterrupt):
        fra.sweep(ol, [FREQ_HZ], tmp_path/"stop.csv", **opts)
    assert len(muted) == 4
    def switch_mode(ol, duration_s):
        ol.eq_control.value = 12
        return pairs, status
    monkeypatch.setattr(fra.rp_eom, "capture", switch_mode)
    with pytest.raises(RuntimeError, match="mode changed"):
        fra.sweep(ol, [FREQ_HZ], tmp_path/"mode.csv", **opts)
    assert "equalizer_mode_changed" in (tmp_path/"mode.csv").read_text()
