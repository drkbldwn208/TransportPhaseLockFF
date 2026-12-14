# Reproducing the three-profile controller

Run the commands from this source directory in the TransportPhaseLockFF checkout. Vivado 2024.1 defaults to `$HOME/tools/Vivado/2024.1/bin`. Set `VIVADO_BIN` to another bin directory if needed. The synthesis inputs are the checked-in RTL here plus the original converter, probe and constraint files from `../red_pitaya_eom_fra/`. No prior Vivado project is opened.

```bash
python -B tests/check_profiles.py
python -B tests/check_notebook.py
python -B tests/check_metrics.py
bash run_build.sh
python -B package.py
```

XSim and the numerical checks require NumPy and pandas. The workstation I/Q scoring also requires SciPy. `make_profiles.py` regenerates the header from three selected designs under `../ILAData/eom_controller_20261213/main/`. The RTL test checks this match without writing the header. Packaging reads the commissioning results and completed PDF from the analysis tree. The deployment ZIP needs none of the synthesis tools.

The placed and routed checkpoints stay in the printed scratch directory. The build checks setup and hold and rejects extra launch-clock stages. The packaging script checks the pin timing against the loop FRA, HWH register map, simulated responses, SHA-256 manifest and ZIP contents. No board programming is part of this process.
