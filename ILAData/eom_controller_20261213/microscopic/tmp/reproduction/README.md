# From unit cells to zeros in the Matisse response

The objective is to identify which voltage-driven modes contribute to the measured optical beat, and which combinations of them cancel the prompt optical response. All frequency responses refer to the indicated electrical drive point. The oscillator signs include the optical beat convention. No material or geometry has been assumed for the actual device.

The companion document is [microscopic.tex](microscopic.tex). In the source archive, change into `eom_controller_20261213/microscopic` after extracting. Use Tectonic or XeLaTeX to compile. The figures, generated appendix table, fonts and font license are included.

```sh
tectonic microscopic.tex
```

## Reproduce the calculations

The Python code uses NumPy, SciPy, Matplotlib and pandas. Run from this directory in an extracted copy. The relative paths mirror the laboratory archive.

```sh
export MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1
python -B mechanisms.py
python -B electrodes.py
python -B wide/inventory.py
python -B wide/interference.py
python -B wide/joint.py
python -B crosspaths/overlap.py
```

* The central fit uses the complex responses on repeats 1–3. Repeat 4 tests the prediction. The original optical sweeps, analysis modules, archived seeds and pole locations are included. `poles.csv` gives each fit omission error and the rightmost zero after deleting that term without refitting. `cancellations.csv` gives the six contributions at the complex zeros and on the imaginary axis. `damping.csv` is a hypothetical sensitivity test at fixed oscillator strength.
* The wide directory contains the individual window fits, terms evaluated at every local zero, and the separate ten-mode fit. The phase curves use a continuous branch for display. No fitting step uses unwrapped phase. The local affine backgrounds should only be used in their fitted windows.
* The comparison of electrodes uses an independent loaded voltage calibration to test the common differential field hypothesis. See `electrode_test.csv` and the optional crosspaths fit. Cable and terminal differences are systematic uncertainties.
* The time-domain figure uses the archived complex burst envelopes in `eom_ringdown_20261213/traces.csv`. These reduced traces and the late-time and matched-response tables are included. The large raw ADC records are excluded. To regenerate the burst figure from the reduced data inside an extracted copy, run the following commands.

```sh
python -B ../physical_note/figures.py
cp ../physical_note/figures/burst.pdf figures/burst.pdf
tectonic microscopic.tex
```

The text and fixed numerical tables describe the included sweeps. A change of measurements requires reviewing the text, fit windows, labels and tables. The scripts neither program hardware nor communicate with the instruments.
