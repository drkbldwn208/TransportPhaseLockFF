#!/usr/bin/env bash
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
src="$root/TransportPhaseLockFF.srcs/sources_1/new"
dwell="$root/hls_sources/dwell_fcw_streamer/dwell_fcw_streamer_32_bit/dwell_fcw_streamer_32_prj/solution1/syn/verilog"
v="${XILINX_VIVADO:-$HOME/tools/Vivado/2024.1}"
cd "$(mktemp -d)"
echo "XSim logs in $PWD"
"$v/bin/xvlog" "$root"/hls_sources/photon_counter_nested/ip/hdl/verilog/photon_counter_controller*.v "$dwell"/dwell_fcw_streamer_32*.v "$v/data/verilog/src/glbl.v"
"$v/bin/xvlog" --sv "$src"/{gpio_word_cdc,pmod_debounce_sync,pmod_edge_detect,counts_average,servo_mux,setpoint_switch}.v "$root/tests/photon_shot_tb.sv"
"$v/bin/xelab" -L xpm photon_shot_tb glbl -s shot
"$v/bin/xsim" shot -runall
grep '^PASS photon HLS' xsim.log
