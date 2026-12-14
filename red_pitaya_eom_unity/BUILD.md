# Build and reproduce the gain comparison

Use the original STEMlab 125-14 v1.1 on PYNQ. Build on the workstation from this directory. Vivado 2024.1 defaults to `$HOME/tools/Vivado/2024.1/bin`. The original ADC, DAC, DDS, recorder and board constraints come from the sibling directory `../red_pitaya_eom_fra`. This build creates a disposable project in /tmp and programs no board.

```bash
export OPENBLAS_NUM_THREADS=1 MPLBACKEND=Agg
python3 -B make_profiles.py
python3 -B tests/check_profiles.py
python3 -B tests/check_notebook.py
python3 -B tests/check_metrics.py
python3 -B verify_response.py
bash run_build.sh
python3 -B package.py
```

The two design vectors under `coefficients/` are the inputs for reproducing the hardware. The original three pairs are stored in `make_profiles.py`. The design uses 19 real or conjugate-pair modes for the new profiles plus three modes for the legacy response. A shared binary shift for each mode makes profile selection a coefficient mux. The generator checks stable poles and a geometric bound on every Q9 state. The XSim test checks the actual integer arithmetic, state sequencing, output framing, latency, bypass, clipping and all three transfers. The package checks the hardware handoff, routing, timing, pin delays and file hashes.

To repeat the optional fit, use the complete checkout including the optical data in ILAData and its Python analysis scripts. The fitter uses damped modes as a basis for the digital response. They need not be physical crystal modes. It penalizes gain and phase error relative to the desired near-unity passband, encroachment on −1 over the gain ramp and excessive triplet return gain. The frequency-dependent design targets are soft penalties. Final gain limits are recomputed on the denser grid after quantization. Results can depend on the numerical optimizer and BLAS version.

```bash
OPENBLAS_NUM_THREADS=1 python3 -B unity_fit.py restored .25 .53 /tmp/restored.txt
OPENBLAS_NUM_THREADS=1 python3 -B unity_fit.py damped .235 .55 /tmp/damped.txt
```

Damped starts from the stored Restored vector. The deployment ZIP includes the compiled weights, test evidence and PYNQ notebook. Source and build utilities remain in this directory.
