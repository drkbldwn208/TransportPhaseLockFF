"""Integrated acquisition RTL regression, with deterministic FFT-bin inputs."""
from pathlib import Path
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'TransportPhaseLockFF.srcs/sources_1/new'
WORK = Path('/tmp/laser_pll_frequency_acquisition_test')
BIN = Path(os.environ.get('VIVADO_BIN', '/home/levlabcukomen/tools/Vivado/2024.1/bin'))


def run():
    WORK.mkdir(exist_ok=True)
    sources = [SRC / f'laser_pll_{name}.sv' for name in
               ('frequency', 'frequency_scale', 'scan', 'direct_frequency',
                'output_gain', 'handoff', 'acquisition')]
    commands = [
        ['xvlog', '--sv', *map(str, sources), str(ROOT / 'tests/laser_pll_frequency_acquisition_tb.sv')],
        ['xelab', 'laser_pll_frequency_acquisition_tb', '-s', 'frequency_acquisition_sim'],
        ['xsim', 'frequency_acquisition_sim', '-runall'],
    ]
    for command in commands:
        result = subprocess.run(
            [str(BIN / command[0]), *command[1:]], cwd=WORK, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        (WORK / f'{command[0]}.log.txt').write_text(result.stdout)
        if result.returncode or 'Fatal:' in result.stdout:
            raise RuntimeError(result.stdout[-6000:])
        if command[0] == 'xsim':
            assert 'PASS:' in result.stdout, result.stdout[-6000:]
            print(next(line for line in result.stdout.splitlines() if line.startswith('PASS:')))


if __name__ == '__main__':
    run()
