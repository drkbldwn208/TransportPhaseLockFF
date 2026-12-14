"""Keep the meeting figures separate from the bench validation and raw trials."""
import zipfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
with zipfile.ZipFile(here/'meeting_figures.zip','w',zipfile.ZIP_DEFLATED) as z:
    z.write(here/'summary.txt','summary.txt')
    z.write(here/'ringdown_notes.md','ringdown_notes.md')
    for plot in ('beat_spectrum','eom_bode','eom_detail','complex_plane',
                 'dip_comparison/full_fit','dip_comparison/broadband_fit',
                 'eom_ringdown','ringdown_phase_test','cavity_analogy'):
        for ext in ('.png','.pdf'):
            z.write(here/(plot+ext),Path(plot).name+ext)
if (here/'results.csv').is_file():
    files=[root/path for path in [
        'red_pitaya_eom_fra/rtl/eom_fra_core.v','red_pitaya_eom_fra/rtl/eom_sine_q13.mem',
        'red_pitaya_eom_fra/eom_demod.py','red_pitaya_eom_loop_fra/eom_loop_fra.v',
        'red_pitaya_eom_iir/eom_equalizer.v','red_pitaya_eom_iir/modes.vh','red_pitaya_eom_iir/complex_mode.v',
        'ILAData/eom_inverse_20261211/qc/frequency_quality.csv',
        'ILAData/eom_inverse_20261211/noise_optimized/test_mechanical_model.py',
        'ILAData/eom_inverse_20261211/fit/fit_modes.py',
        'ILAData/eom_controller_20261213/microscopic/local_model.py',
        'ILAData/hybrid_engagement_20261207/fli/gain_scan/free_running_comparison.py']]
    files+=list((here.parent/'eom_inverse_20261211/raw').glob('optical*'))
    files+=[here/name for name in ['build_sim.sh','run_rtl.cpp','validate.py','prepare.py','replay.py',
        'models.csv','spectra.npz','meeting.py','results.py','stress.py','controls.py','METHODS.md',
        'main.csv','null.csv','results.csv','recovered.csv','dip_precision.csv','reconstruction.pdf',
        'equal_gain_check.pdf','dip_check.pdf','spectrum.csv']]
    files+=list(here.glob('trial*.npz'))
    with zipfile.ZipFile(here/'FRA_validation.zip','w',zipfile.ZIP_DEFLATED) as z:
        z.write(here/'METHODS.md','README.md')
        for source in files:
            z.write(source,source.relative_to(root))
for output in here.glob('*.zip'):
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        print(output.name,len(z.namelist()),'files')
