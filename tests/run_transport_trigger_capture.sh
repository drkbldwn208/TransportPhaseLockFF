#!/usr/bin/env bash
# Trigger-level transport simulation, using the synthesized DMA7 HLS streamer.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
rtl="$root/TransportPhaseLockFF.srcs/sources_1/new"
dwell="$root/hls_sources/dwell_fcw_streamer/dwell_streamer_64_bit/dwell_fcw_streamer_64_prj/solution1/syn/verilog"
vivado="${XILINX_VIVADO:-$HOME/tools/Vivado/2024.1}"
work="$(mktemp -d)"
echo "XSim logs in $work"
cd "$work"
# XSim requires a name on the original wrapper's anonymous unwrapper instance.
# Name the instance only in this temporary simulation copy.
sed '/^PhaseUnwrapper_8Lane #(/,/^)(/s/^)(/) unwrap_lanes (/' "$rtl/ErrorSignal_Wrapper.v" > ErrorSignal_Wrapper.v
"$vivado/bin/xvlog" "$dwell"/dwell_fcw_streamer_64*.v "$vivado/data/verilog/src/glbl.v"
"$vivado/bin/xvlog" --sv "$rtl"/{pmod_debounce_sync.v,transport_streamer_arm.v,transport_phase_capture.v,gpio_word_cdc.v} \
    "$rtl"/{PhaseAccumulator_8Lane.sv,PhaseAccumulator_Wrapper.v,phaseTruncateExtend.sv,phaseTruncateExtendWrapper.v} \
    "$rtl"/{phase_mux.v,PhaseUnwrapper_8Lane.sv} ErrorSignal_Wrapper.v "$root/tests/transport_trigger_capture_tb.sv"
"$vivado/bin/xelab" -L xpm transport_trigger_capture_tb glbl -s transport_trigger
"$vivado/bin/xsim" transport_trigger -runall
grep '^PASS transport trigger' xsim.log
