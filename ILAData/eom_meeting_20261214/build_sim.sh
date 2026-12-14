#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
dest=${1:-/tmp/meeting_sim1214}
mkdir -p "$dest"
cd "$dest"
cp "$root/red_pitaya_eom_fra/rtl/eom_sine_q13.mem" .
eq="$root/red_pitaya_eom_iir"
verilator --cc --exe -Wno-fatal --top-module eom_loop_fra -I"$eq" \
  "$root/red_pitaya_eom_loop_fra/eom_loop_fra.v" "$eq/eom_equalizer.v" \
  "$eq/complex_mode.v" "$root/red_pitaya_eom_fra/rtl/eom_fra_core.v" "$here/run_rtl.cpp"
make -C obj_dir -f Veom_loop_fra.mk -j4 OPT_FAST=-O3
