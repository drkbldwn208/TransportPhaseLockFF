#!/bin/bash
# Launch in scratch space so the project and generated IP stay out of the source tree.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
build=$(mktemp -d /tmp/rp-profiles.XXXXXX)
echo "$build"
cd "$build"
# Preload the host device library to avoid a library collision with Vivado 2024.1.
export LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libudev.so.1
"${VIVADO_BIN:-$HOME/tools/Vivado/2024.1/bin}/vivado" -mode batch -source "$root/build.tcl" -tclargs "$build/project" >build.log 2>&1 || { tail -25 build.log; exit 1; }
tail -8 build.log
