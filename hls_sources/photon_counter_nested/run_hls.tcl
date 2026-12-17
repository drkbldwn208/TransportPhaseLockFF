# Recreate the version 2.0 IP after sourcing the Vitis HLS settings.
# Keep the extra working copy out of the Vivado hls_sources IP search path.
set here [file dirname [file normalize [info script]]]
set work [file normalize [file join $here ../../build/photon_counter_nested]]

file mkdir $work
cd $work
file copy -force [file join $here main.cpp] [file join $here main.hpp] [file join $here tb_photon.cpp] .
open_project -reset hls
set_top photon_counter_controller
add_files main.cpp
add_files main.hpp
add_files -tb tb_photon.cpp
open_solution solution1 -flow_target vivado
set_part {xczu49dr-ffvf1760-2-e}
create_clock -period 4.069 -name ap_clk

csim_design
csynth_design

# One-cycle count pulses cannot be retried by counts_average.
set fd [open [file join $work hls solution1 syn report photon_counter_controller_csynth.xml]]
set report [read $fd]
close $fd
if {![regexp {<PipelineInitiationInterval>1</PipelineInitiationInterval>} $report]} {
    error "The generated controller must accept one bin per clock"
}
export_design -rtl verilog -format ip_catalog -version 2.0
set archive [file join $work hls solution1 impl ip xilinx_com_hls_photon_counter_controller_2_0.zip]
exec unzip -qo $archive -d [file join $here ip]
exit
