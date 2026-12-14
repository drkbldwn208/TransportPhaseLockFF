"""Exercise the deployment notebook without hardware and recover a known complex loop gain."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eom_unity as ctrl


class FakeGPIO:
    """Profile selection takes two busy status reads in this mock."""
    def __init__(self):
        self.profile = 0
        self.mode = 0
        self.busy = 0
        self.clip = False
        self.signature = 0xd600
        self.writes = []

    def write(self, offset, word):
        assert offset == 0 and self.busy == 0
        self.writes.append(word)
        self.mode = word & 3
        if self.profile != word >> 2:
            assert self.mode == 0
            self.profile = word >> 2
            self.busy = 2
        if self.mode == 0:
            self.clip = False

    def read(self, offset):
        assert offset == 8
        word = self.signature | (self.profile << 3) | (self.mode << 1) | self.clip
        if self.busy:
            self.busy -= 1
            word |= 32
        return word


def main():
    cells = [''.join(cell['source']) for cell in json.loads((ROOT/'EOM_unity.ipynb').read_text())['cells']
             if cell['cell_type'] == 'code']
    gpio = FakeGPIO()
    probe = {}
    board = SimpleNamespace(ip_dict={'falc_control': {}}, is_loaded=lambda: True, falc_control=gpio,
                            fra_tone=SimpleNamespace(write=lambda offset, value: probe.update({offset: value})))
    def attach(path, download):
        assert not download and Path(path).name == 'eom_unity.bit'
        return board

    namespace = {}
    loop = .87 - 1.16j
    equalizer = .24 + .18j

    def capture(ol, duration_s):
        f_hz = probe[0]*ctrl.acquisition.CLOCK_HZ/2**32
        sample_hz = ctrl.acquisition.SAMPLE_RATE_HZ
        t_s = np.arange(round(duration_s*sample_hz))/sample_hz
        response = 1/equalizer
        if namespace["run"] == "closed":
            response *= loop/(1+loop)
        x = 2000*np.exp(2j*np.pi*f_hz*t_s)
        pairs = np.rint(np.column_stack(((x*response).real, x.real))).astype(np.int16)
        return pairs, dict(adc1_rail=False, adc2_rail=False, sample_rate_hz=sample_hz)

    with TemporaryDirectory(dir=ROOT/'tests') as tmp, patch.dict(sys.modules, {'pynq':SimpleNamespace(Overlay=attach)}):
        cwd = Path.cwd()
        try:
            os.chdir(tmp)
            Path('overlay').mkdir()
            for ext in ('bit', 'hwh'):
                Path('overlay/eom_unity.'+ext).touch()
            for cell in cells:
                exec(cell,namespace)
            assert namespace['bit'].parent == Path('overlay')
            for ext in ('bit', 'hwh'):
                name = 'eom_unity.' + ext
                (Path('overlay') / name).rename(name)
            exec(cells[0], namespace)
            assert namespace['bit'].parent == Path('.')
            assert not gpio.writes and not probe
            assert ctrl.PROFILES == ('restored', 'legacy', 'damped')
            assert ctrl.SCHEMA == 'eom_unity.v1'
            gpio.signature = 0xd5c0  # Earlier attenuated three-profile image
            for fn, args in [(ctrl.set_mode, ('filter',)), (ctrl.acquisition.set_tone, (100e3, 16)),
                             (ctrl.acquisition.mute, ()), (ctrl.acquisition.capture, ())]:
                try:
                    fn(board, *args)
                except RuntimeError as exc:
                    assert 'signature' in str(exc) and not gpio.writes and not probe
                else:
                    raise AssertionError('Wrong overlay accepted')
            gpio.signature = 0xd600
            exec(cells[1].replace('mode = None','mode = "filter"'),namespace)
            assert gpio.writes == [2]
            ctrl.set_mode(board, 'filter', profile='legacy')
            ctrl.set_mode(board, 'filter', profile='damped')
            assert gpio.writes == [2,4,6,8,10]
            gpio.clip=True
            assert ctrl.status(board)['output_clipped']
            ctrl.set_mode(board,'mute')
            assert not ctrl.status(board)['output_clipped']
            ctrl.set_mode(board,'filter')
            with patch.object(ctrl.acquisition, 'capture', capture):
                for run in ('through','closed'):
                    exec(cells[3].replace('run = "idle"', f'run = "{run}"'),namespace)
                    exec(cells[4],namespace)
                    assert probe[8] == 0
                row = namespace['rows'][0]
                point = ctrl.normalize_point(row,namespace['calibration'])
                assert point['L_reliable'] and abs(point['L']-loop) < 1e-4
                old = Path('old.csv')
                old.write_text(namespace['through_path'].read_text().replace(ctrl.SCHEMA, 'eom_profiles.v1'))
                try:
                    ctrl.read_calibration(old)
                except ValueError as exc:
                    assert 'Incompatible CSV' in str(exc)
                else:
                    raise AssertionError('Old calibration accepted')
                ctrl.set_mode(board,'filter',profile='restored')
                before=probe.copy()
                try:
                    exec(cells[3].replace('run = "idle"','run = "closed"'),namespace)
                except ValueError:
                    assert probe == before
                else:
                    raise AssertionError("Different profile calibration accepted")
            with patch.object(ctrl.acquisition,'capture',side_effect=KeyboardInterrupt):
                try:
                    ctrl.sweep(board,[60e3],'interrupted.csv',role='through')
                except KeyboardInterrupt:
                    assert probe[8] == 0
        finally:
            os.chdir(cwd)
    print('Passed notebook defaults, signature rejection, three profiles, profile guard, loop extraction and probe cleanup.')


if __name__ == '__main__':
    main()
