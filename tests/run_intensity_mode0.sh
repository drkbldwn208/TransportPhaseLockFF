#!/usr/bin/env bash
# Compare the deployed PD-only path against the replacement on identical RF samples.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
rtl=TransportPhaseLockFF.srcs/sources_1/new
pd="${PD_RTL:-$root/../../VitisProjects/RFSoCIntensityServo/build/hls_workspace/RFSoC_IIR/solution1/impl/ip/hdl/verilog}"
dwell="$root/hls_sources/dwell_fcw_streamer/dwell_fcw_streamer_32_bit/dwell_fcw_streamer_32_prj/solution1/syn/verilog"
vivado="${XILINX_VIVADO:-$HOME/tools/Vivado/2024.1}"
work="$(mktemp -d)"
echo "XSim logs in $work"
cd "$work"

# The four generated files matched the active Vivado ipshared/f0db copy on 15 Dec.
cat > pd.sha256 <<'HASHES'
17c71de2f857b6c348555d044e59915b558e1ce4b3ed902b468c4e8f75c21254  fast_servo_controller.v
815aae575f0693247e65989191189bb74663da667bc9ab05a8f2b11730587ba5  fast_servo_controller_ctrl_s_axi.v
0c5f6b9c2d2e0a0ff9b72803d01f536022d918dd8686ac761664149fe5da7027  fast_servo_controller_mul_40s_28s_58_2_1.v
c5be10f28adc6c86a33dc13d7398cd5ca8fbecdb6add7161c3434fae3785a34a  fast_servo_controller_sparsemux_7_2_16_1_1.v
HASHES
(cd "$pd" && sha256sum --check "$work/pd.sha256")

# Retrieve only the inactive paths used as the reference. No old IP in the live design.
for f in servo_mux.v intensity_{tone.sv,cosine.mem,compensator.sv,linearized.sv,probe.sv}; do
    if [[ -n "${BASELINE_ROOT:-}" ]]; then
        cp "$BASELINE_ROOT/$rtl/$f" .
    else
        git -C "$root" show "13fbca750b8bad1a34c284197bbd2daaccb91c6d:$rtl/$f" > "$f"
    fi
done
sed 's/^module servo_mux(/module original_servo_mux(/' servo_mux.v > original_servo_mux.v
"$vivado/bin/xvlog" "$pd"/fast_servo_controller*.v "$dwell"/dwell_fcw_streamer_32*.v "$vivado/data/verilog/src/glbl.v"
"$vivado/bin/xvlog" --sv "$root/$rtl"/{gpio_word_cdc.v,setpoint_switch.v,intensity_rx_lowpass.sv,sync_axis_power_mod.v,servo_mux.v} \
    original_servo_mux.v intensity_*.sv "$root/tests/intensity_mode0_tb.sv"
"$vivado/bin/xelab" -L xpm intensity_mode0_tb glbl -s compare_pd
"$vivado/bin/xsim" compare_pd -runall
grep '^PASS mode 0' xsim.log
