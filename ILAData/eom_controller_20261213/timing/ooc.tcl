set_param general.maxThreads 4
read_verilog complex_mode.v
read_verilog -sv falc_equalizer.sv
synth_design -top falc_equalizer -mode out_of_context -part xc7z010clg400-1
create_clock -period 8 [get_ports clk]
report_utilization -file synth.rpt
opt_design
place_design
phys_opt_design
route_design
report_timing_summary -file timing.rpt
report_route_status -file routing.rpt
report_utilization -file resources.rpt
exit
