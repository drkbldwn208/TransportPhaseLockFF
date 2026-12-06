"""Compare full B0 control path with observation taps; exercise muted recording."""
from pathlib import Path
import subprocess
import shutil
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'TransportPhaseLockFF.srcs/sources_1/new'
WORK=ROOT/'build/LASER_IQ_CAPTURE/frontend_test'
BIN=Path('/home/levlabcukomen/tools/Vivado/2024.1/bin')
WORK.mkdir(parents=True,exist_ok=True)
baseline=(ROOT/'build/LASER_IQ_CAPTURE/baseline/laser_pll.sv').read_text()
(WORK/'laser_pll_baseline.sv').write_text(baseline.replace('module laser_pll #','module laser_pll_baseline #'))
shutil.copy(SRC/'laser_pll_sine.mem',WORK)
names=['mixer','fir','cordic','frequency','frequency_scale','scan','direct_frequency','output_gain','handoff','acquisition','iir']
sources=[SRC/f'laser_pll_{n}.sv' for n in names]+[SRC/'laser_pll.sv',SRC/'laser_pll_dac.v',WORK/'laser_pll_baseline.sv',ROOT/'tests/laser_iq_frontend_tb.sv']
for cmd in [['xvlog','--sv','-i',str(SRC),*map(str,sources)],['xelab','laser_iq_frontend_tb','-s','iq_frontend_sim'],['xsim','iq_frontend_sim','-runall']]:
 p=subprocess.run([str(BIN/cmd[0]),*cmd[1:]],cwd=WORK,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 (WORK/(cmd[0]+'.txt')).write_text(p.stdout)
 assert p.returncode==0 and 'Fatal:' not in p.stdout,p.stdout[-5000:]
 if cmd[0]=='xsim':
  assert 'PASS:' in p.stdout,p.stdout[-5000:]
  print(next(s for s in p.stdout.splitlines() if s.startswith('PASS:')))
