# Vivado 2024.1. Explicit project path allows testing in a private project copy.
# prepare updates the saved BD and top wrapper. build routes that prepared design.
if {[llength $argv] != 2 || [lindex $argv 0] ni {prepare build}} {
    error "Usage: vivado -mode batch -source build_pdh4.tcl -tclargs prepare|build project.xpr"
}
set action [lindex $argv 0]
set project_path [file normalize [lindex $argv 1]]
set project_dir [file dirname $project_path]
set rf usp_rf_data_converter_0

proc require_axis {source sink} {
    set a [get_bd_intf_nets -quiet -of_objects [get_bd_intf_pins $source]]
    set b [get_bd_intf_nets -quiet -of_objects [get_bd_intf_pins $sink]]
    if {[llength $a] != 1 || $a ne $b} {error "Expected $source -> $sink"}
}
proc require_wire {source sink} {
    set a [get_bd_nets -quiet -of_objects [get_bd_pins $source]]
    set b [get_bd_nets -quiet -of_objects [get_bd_pins $sink]]
    if {[llength $a] != 1 || $a ne $b} {error "Expected $source -> $sink"}
}

open_project $project_path
open_bd_design [get_files design_1.bd]
if {$action eq "prepare" && ![llength [get_bd_intf_ports -quiet vout21]]} {
    # Detach the old 8-lane demod reference before refreshing the 14-lane wrapper.
    require_axis pdh_tones_0/m_ref $rf/s02_axis
    delete_bd_objs [get_bd_intf_nets -of_objects [get_bd_intf_pins pdh_tones_0/m_ref]]
    update_compile_order -fileset sources_1
    update_module_reference [get_ips design_1_pdh_tones_0_0]

    # Mirror DAC230/0's complete data-path configuration onto its unused neighbour.
    # Keep tile clocks and the existing LP RF drive on DAC230/2 unchanged.
    set params [list CONFIG.DAC_Slice21_Enable true]
    foreach field {Data_Type Data_Width Interpolation_Mode Mixer_Type Mixer_Mode Coarse_Mixer_Freq Mode Decoder_Mode Invsinc_Ctrl} {
        lappend params CONFIG.DAC_${field}21 [get_property CONFIG.DAC_${field}20 [get_bd_cells $rf]]
    }
    set_property -dict $params [get_bd_cells $rf]
    connect_bd_intf_net [get_bd_intf_pins pdh_tones_0/m_ref] [get_bd_intf_pins $rf/s21_axis]
    make_bd_intf_pins_external [get_bd_intf_pins $rf/vout21]
    set_property name vout21 [get_bd_intf_ports -of_objects [get_bd_intf_nets -of_objects [get_bd_intf_pins $rf/vout21]]]

    # Leave the old external output quiet with a valid zero on every fabric clock.
    foreach {name width value sink} {pdh_old_ref_zero 128 0 s02_axis_tdata pdh_old_ref_valid 1 1 s02_axis_tvalid} {
        set cell [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 $name]
        set_property -dict [list CONFIG.CONST_WIDTH $width CONFIG.CONST_VAL $value] $cell
        connect_bd_net [get_bd_pins $name/dout] [get_bd_pins $rf/$sink]
    }
}
require_axis pdh_tones_0/m_sum $rf/s20_axis
require_axis pdh_tones_0/m_ref $rf/s21_axis
require_axis AxisConstant14Samples_1/m_axis $rf/s22_axis
require_axis axi_dma_7/M_AXIS_MM2S dwell_fcw_streamer_64_1/s_axis_cmd
require_wire phase_mux_0/phase_out ErrorSignal_Wrapper_0/phase_1_in
require_wire $rf/clk_adc1 $rf/s2_axis_aclk
require_wire $rf/clk_adc1 pdh_tones_0/clk
require_wire proc_sys_reset_0/peripheral_aresetn $rf/s2_axis_aresetn
require_wire proc_sys_reset_0/peripheral_aresetn pdh_tones_0/rst_n
require_wire pdh_old_ref_zero/dout $rf/s02_axis_tdata
require_wire pdh_old_ref_valid/dout $rf/s02_axis_tvalid
foreach field {Data_Type Data_Width Interpolation_Mode Mixer_Type Mixer_Mode Coarse_Mixer_Freq Mode Decoder_Mode Invsinc_Ctrl} {
    if {[get_property CONFIG.DAC_${field}20 [get_bd_cells $rf]] ne [get_property CONFIG.DAC_${field}21 [get_bd_cells $rf]]} {
        error "DAC230/0 and /1 have different $field"
    }
}
validate_bd_design
if {$action eq "prepare"} {
    save_bd_design
    make_wrapper -files [get_files design_1.bd] -top -force
    puts "PDH4_PREPARED $project_path"
    close_project
    exit 0
}

set package [file join $project_dir build PDH4]
file mkdir $package/reports
set cache_dir [file join $project_dir TransportPhaseLockFF.cache ip]
if {[file isdirectory $cache_dir]} {
    set_property ip_cache_permissions {read write} [current_project]
}
set fft [get_files */laser_pll_fft_core.xci]
set_property generate_synth_checkpoint true $fft
generate_target all $fft
generate_target all [get_files design_1.bd]
create_ip_run $fft
create_ip_run [get_files design_1.bd]
set_property INCREMENTAL_CHECKPOINT {} [get_runs impl_1]
reset_run synth_1
launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {error "Synthesis failed"}
launch_runs impl_1 -to_step route_design -jobs 4
wait_on_run impl_1
if {![string match {*route_design Complete*} [get_property STATUS [get_runs impl_1]]] &&
    ![string match {*Not started phys_opt_design (Post-Route)*} [get_property STATUS [get_runs impl_1]]]} {
    error "Routing failed: [get_property STATUS [get_runs impl_1]]"
}
if {[get_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED [get_runs impl_1]]} {
    launch_runs impl_1 -to_step {phys_opt_design (Post-Route)} -jobs 4
    wait_on_run impl_1
    if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Post-route optimization failed"}
}
open_run impl_1
set pdh [get_cells -hierarchical -filter {NAME =~ *pdh_tones_0 && IS_PRIMITIVE == 0}]
report_utilization -cells $pdh -file $package/reports/pdh_utilization.rpt
# Fourteen carrier/modulation ROM pairs plus seven reference pairs, two
# RAMB36s per pair. Check INIT data too: a missing .mem can yield silent DACs.
set roms [get_cells -hierarchical -filter {NAME =~ *pdh_tones_0* && REF_NAME == RAMB36E2}]
if {[llength $roms] != 42} {error "Expected 42 PDH ROM blocks; got [llength $roms]"}
foreach rom $roms {
    set populated 0
    foreach init [list_property -regexp $rom {^INIT_[0-9A-F][0-9A-F]$}] {
        if {[regexp -nocase {'h[0-9a-f]*[1-9a-f]} [get_property $init $rom]]} {set populated 1; break}
    }
    if {!$populated} {error "Empty PDH cosine ROM: $rom"}
}
set summary [report_timing_summary -delay_type min_max -return_string]
set f [open $package/reports/timing_summary.rpt w]
puts $f $summary
close $f
if {![string match {*All user specified timing constraints are met.*} $summary]} {
    error "Timing failed. Inspect $package/reports/timing_summary.rpt"
}
report_route_status -file $package/reports/route_status.rpt
report_drc -file $package/reports/drc.rpt
foreach violation [get_drc_violations -quiet] {
    if {[get_property SEVERITY $violation] in {Error {Critical Warning}}} {error "DRC failed: $violation"}
}
close_design
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {![string match {*write_bitstream Complete*} [get_property STATUS [get_runs impl_1]]]} {error "Bitstream failed"}
file copy -force [get_property DIRECTORY [get_runs impl_1]]/design_1_wrapper.bit $package/TransportPhaseLockFF.bit
file copy -force $project_dir/TransportPhaseLockFF.gen/sources_1/bd/design_1/hw_handoff/design_1.hwh $package/TransportPhaseLockFF.hwh
close_project
puts "PDH4_BITSTREAM $package"
