from pathlib import Path
import zipfile
here=Path.cwd()
base=here.parents[1]
files=[]
for pattern in ['*.tex','*.md','*.py','*.csv','fonts/*','figures/*.pdf','figures/*.png',
                'wide/*.*','crosspaths/*.*']:
    files.extend(here.glob(pattern))
for pattern in ['eom_controller_20261213/physical_note/figures.py',
                'eom_controller_20261213/physical_note/delay_check.csv',
                'eom_inverse_20261211/raw/optical*.csv','eom_inverse_20261211/fit/fit_modes.py',
                'eom_inverse_20261211/fit/resonance_roots.csv','eom_inverse_20261211/fit/validation.csv',
                'eom_inverse_20261211/noise_optimized/test_mechanical_model.py',
                'eom_inverse_20261211/noise_optimized/mechanical_modes.csv',
                'eom_sweep_20261210/optical_bypass*.csv','eom_electrodes_20261213/raw/custom_150V*.csv',
                'eom_electrodes_20261213/raw/custom_15V*204314*.csv',
                'eom_electrodes_20261213/sirah/*213656*.csv',
                'offload_filter_20261208/eom_sweep/electrical/loaded/loaded_transfer.csv',
                'eom_ringdown_20261213/*.csv']:
    p=list(base.glob(pattern))
    assert p,pattern
    files.extend(p)
with zipfile.ZipFile('eom_microscopic_source.zip','w',zipfile.ZIP_DEFLATED) as z:
    z.write(here/'README.md','README.md')
    for f in sorted(set(files)):
        if f.is_file(): z.write(f,f.relative_to(base))
with zipfile.ZipFile('eom_microscopic_source.zip') as z:
    assert z.testzip() is None
    z.extractall('tmp/reproduction')
    print(len(z.namelist()),'files')
