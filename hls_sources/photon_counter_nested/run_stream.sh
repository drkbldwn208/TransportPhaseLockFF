#!/usr/bin/env bash
# Run after sourcing Vivado settings64.sh.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$here/../../build/photon_stream_sim"
cd "$here/../../build/photon_stream_sim"
xvlog "$here"/ip/hdl/verilog/*.v
xvlog --sv "$here"/tb_stream.sv
xelab tb_stream -s photon_stream_sim
xsim photon_stream_sim -runall
grep '^PASS' xsim.log
