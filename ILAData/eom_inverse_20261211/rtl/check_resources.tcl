# Synthesize the equalizer alone. No placement, routing, bitstream or board access.
# Run Vivado batch from a scratch directory with the candidate_modes.svh available.
set src [file dirname [file normalize [info script]]]
lassign $argv coeff_dir report_dir
set coeff_dir [file normalize $coeff_dir]
set report_dir [file normalize $report_dir]
read_verilog $src/complex_mode.v
read_verilog -sv $src/eom_equalizer.sv
set_property include_dirs [list $coeff_dir] [current_fileset]
set fh [open "design_clock.xdc" w]
puts $fh {create_clock -name adc_clk -period 8.000 [get_ports clk]}
close $fh
read_xdc design_clock.xdc
synth_design -mode out_of_context -top eom_equalizer -part xc7z010clg400-1
report_utilization -file $report_dir/ooc_utilization.rpt
report_timing_summary -file $report_dir/ooc_timing_estimate.rpt
puts "DSP48 blocks: [llength [get_cells -hier -filter {REF_NAME == DSP48E1}]]"
