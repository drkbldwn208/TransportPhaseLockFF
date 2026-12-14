# Vivado 2024.1. Run against a copy of the Dec 9 mux-equipped, split-tile project.
# Arguments: project.xpr, previous final routed checkpoint, output directory.
if {[llength $argv] != 3} {error "Expected project.xpr, baseline.dcp, output directory"}
lassign $argv project baseline outdir
set project [file normalize $project]
set baseline [file normalize $baseline]
set outdir [file normalize $outdir]
set root [file dirname $project]
set rtl [file join $root TransportPhaseLockFF.srcs sources_1 new transport_streamer_arm.v]
file mkdir $outdir
open_project $project
set bd [get_files design_1.bd]
open_bd_design $bd
proc net {pin} {get_bd_nets -of_objects [get_bd_pins $pin]}
proc tap {from to} {connect_bd_net -net [net $from] [get_bd_pins $to]}
proc connected {source sink} {
    if {[net $source] eq "" || [net $source] ne [net $sink]} {error "Unexpected wiring at $sink"}
}
# Swap the two enabled converters on the Dec9 design; preserve the tile clocks.
set rf usp_rf_data_converter_0
proc axisnet {pin} {get_bd_intf_nets -quiet -of_objects [get_bd_intf_pins $pin]}
if {[llength [get_bd_cells -quiet AxisConstant14Samples_1]]} {
    if {[axisnet pdh_tones_0/m_ref] ne [axisnet $rf/s02_axis]
         || [axisnet AxisConstant14Samples_1/m_axis] ne [axisnet $rf/s22_axis]
         || [axisnet AXISConstant_1/m_axis] ne ""} {
        error "Expected the Dec9 cross-tile design with spare 8-word constant source"
    }
    set cfg {}
    foreach field {Data_Type Interpolation_Mode Mixer_Type Mixer_Mode Coarse_Mixer_Freq Mode Decoder_Mode Invsinc_Ctrl NCO_Freq NCO_Phase} {
        lappend cfg CONFIG.DAC_${field}02 [get_property CONFIG.DAC_${field}22 [get_bd_cells $rf]]
        lappend cfg CONFIG.DAC_${field}22 [get_property CONFIG.DAC_${field}20 [get_bd_cells $rf]]
    }
    delete_bd_objs [axisnet pdh_tones_0/m_ref]
    delete_bd_objs [axisnet AxisConstant14Samples_1/m_axis]
    delete_bd_objs [get_bd_cells AxisConstant14Samples_1]
    # Clear the old fine NCO before disabling its mixer; assign the LP NCO after enabling it.
    set lp_ghz [get_property CONFIG.DAC_NCO_Freq22 [get_bd_cells $rf]]
    set_property CONFIG.DAC_NCO_Freq22 0.0 [get_bd_cells $rf]
    set_property -dict $cfg [get_bd_cells $rf]
    set_property CONFIG.DAC_NCO_Freq02 $lp_ghz [get_bd_cells $rf]
    update_compile_order -fileset sources_1
    update_module_reference [get_ips design_1_pdh_tones_0_0]
}
proc connect_axis_pair {source sink} {
    if {[axisnet $source] eq "" && [axisnet $sink] eq ""} {
        connect_bd_intf_net [get_bd_intf_pins $source] [get_bd_intf_pins $sink]
    }
    if {[axisnet $source] eq "" || [axisnet $source] ne [axisnet $sink]} {
        error "Missing or unexpected AXIS connection: $source -> $sink"
    }
}
connect_axis_pair pdh_tones_0/m_ref $rf/s22_axis
connect_axis_pair AXISConstant_1/m_axis $rf/s02_axis
if {[axisnet pdh_tones_0/m_sum] eq "" || [axisnet pdh_tones_0/m_sum] ne [axisnet $rf/s20_axis]} {
    error "Missing PDH sum connection"
}
connected phase_mux_0/phase_out ErrorSignal_Wrapper_0/phase_1_in
if {![llength [get_bd_cells -quiet transport_arm_0]]} {
    connected pmod_debounce_sync_1/event_pulse dwell_fcw_streamer_64_1/start_r
    set arm_pin axi_gpio_14/gpio2_io_o
    if {[get_bd_nets -quiet -of_objects [get_bd_pins $arm_pin]] ne ""} {error "GPIO14 channel 2 is occupied"}
    if {[get_property CONFIG.C_IS_DUAL [get_bd_cells axi_gpio_16]] == 1} {error "GPIO16 channel 2 is occupied"}
    if {![llength [get_files -quiet $rtl]]} {add_files -norecurse $rtl}
    update_compile_order -fileset sources_1
    create_bd_cell -type module -reference transport_streamer_arm transport_arm_0
    set_property -dict [list CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO2_WIDTH 1 CONFIG.C_ALL_INPUTS_2 1] [get_bd_cells axi_gpio_16]
    set event_net [net dwell_fcw_streamer_64_1/start_r]
    # Connect the new listener first so disconnecting the old one cannot delete the pulse net.
    connect_bd_net -net $event_net [get_bd_pins transport_arm_0/trigger]
    disconnect_bd_net $event_net [get_bd_pins dwell_fcw_streamer_64_1/start_r]
    connect_bd_net [get_bd_pins transport_arm_0/start] [get_bd_pins dwell_fcw_streamer_64_1/start_r]
    connect_bd_net [get_bd_pins $arm_pin] [get_bd_pins transport_arm_0/gpio_arm]
    connect_bd_net [get_bd_pins transport_arm_0/gpio_done] [get_bd_pins axi_gpio_16/gpio2_io_i]
    tap dwell_fcw_streamer_64_1/active_r transport_arm_0/streamer_active
    tap dwell_fcw_streamer_64_1/ap_clk transport_arm_0/clk
    tap dwell_fcw_streamer_64_1/ap_rst_n transport_arm_0/rst_n
    tap axi_gpio_14/s_axi_aclk transport_arm_0/gpio_clk
}
validate_bd_design
save_bd_design
make_wrapper -files $bd -top -force
set fft [get_files */laser_pll_fft_core.xci]
set_property generate_synth_checkpoint true $fft
generate_target all $fft
generate_target all $bd
create_ip_run $fft
create_ip_run $bd
reset_run synth_1
set_property INCREMENTAL_CHECKPOINT $baseline [get_runs impl_1]
set_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED true [get_runs impl_1]
launch_runs synth_1 -jobs 5
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {error "Top synthesis failed"}
launch_runs impl_1 -to_step {phys_opt_design (Post-Route)} -jobs 4
wait_on_run impl_1
if {![file exists [get_property DIRECTORY [get_runs impl_1]]/design_1_wrapper_postroute_physopt.dcp] || [string match {*ERROR*} [get_property STATUS [get_runs impl_1]]]} {
    error "Implementation failed: [get_property STATUS [get_runs impl_1]]"
}
open_run impl_1
# The Dec 9 build has 90 ps of worst-case setup margin. If a new route
# consumes that reserve, give the physical optimizer a small setup target.
# RFADC1_CLK has no added user uncertainty in the original design.
set setup_ns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
if {$setup_ns < 0.085} {
    set clk [get_clocks RFADC1_CLK]
    set_clock_uncertainty -setup 0.095 $clk
    phys_opt_design -directive AggressiveExplore
    set_clock_uncertainty -setup 0.000 $clk
}
set setup_ns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set hold_ns [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
if {$setup_ns < 0.085 || $hold_ns < 0.009} {error "Timing margin below target: setup $setup_ns ns, hold $hold_ns ns"}
report_route_status -file $outdir/route_status.rpt
report_timing_summary -delay_type min_max -file $outdir/timing_summary.rpt
report_incremental_reuse -file $outdir/incremental_reuse.rpt
report_drc -file $outdir/drc.rpt
foreach v [get_drc_violations -quiet] {
    if {[get_property SEVERITY $v] in {Error {Critical Warning}}} {error "DRC failed: $v"}
}
if {![string match {*All user specified timing constraints are met.*} [report_timing_summary -return_string]]} {
    error "Timing failed; see $outdir/timing_summary.rpt"
}
# Write from the signed-off open design so the final physical optimization
# is present in the bitstream.
write_bitstream -force $outdir/TransportPhaseLockFF.bit
file copy -force $root/TransportPhaseLockFF.gen/sources_1/bd/design_1/hw_handoff/design_1.hwh $outdir/TransportPhaseLockFF.hwh
close_project
