# Add only a shared laser I/Q recorder to the saved B0 design, then rebuild.
set root [file normalize [file join [file dirname [info script]] ..]]
set package $root/build/LASER_IQ_CAPTURE
set report_dir $package/reports
file mkdir $report_dir
proc check_preservation {} {
    global root
    puts [exec python3 $root/scripts/check_laser_iq_capture.py]
}
proc wire_net {source sink} {
    set a [get_bd_pins $source]
    set b [get_bd_pins $sink]
    set old [get_bd_nets -quiet -of_objects $b]
    if {![llength $old]} {connect_bd_net $a $b} elseif {$old ne [get_bd_nets -quiet -of_objects $a]} {
        error "Refusing to replace $sink"
    }
}
if {[catch {
    open_project $root/TransportPhaseLockFF.xpr
    foreach run [get_runs] {
        if {[regexp -nocase {running|queued|launching} [get_property STATUS $run]]} {
            error "A run is active: $run"
        }
    }
    set src $root/TransportPhaseLockFF.srcs/sources_1/new
    if {"resume" ni $argv} {
    open_bd_design [get_files design_1.bd]
    if {![llength [get_files -quiet $src/laser_iq_capture.v]]} {add_files -norecurse $src/laser_iq_capture.v}
    update_compile_order -fileset sources_1
    foreach ip {design_1_laser_pll_0_0 design_1_laser_pll_1_0} {update_module_reference [get_ips $ip]}
    if {![llength [get_bd_cells -quiet laser_iq_capture_0]]} {
        create_bd_cell -type module -reference laser_iq_capture laser_iq_capture_0
        create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 laser_iq_control
        set_property -dict [list CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO_WIDTH 32 CONFIG.C_GPIO2_WIDTH 32 \
            CONFIG.C_ALL_OUTPUTS 1 CONFIG.C_ALL_INPUTS_2 1 CONFIG.C_DOUT_DEFAULT 0x00000000] [get_bd_cells laser_iq_control]
        create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:7.1 laser_iq_dma
        set_property -dict [list CONFIG.c_addr_width 50 CONFIG.c_include_mm2s 0 CONFIG.c_include_sg 0 \
            CONFIG.c_m_axi_s2mm_data_width 128 CONFIG.c_s_axis_s2mm_tdata_width 64 \
            CONFIG.c_sg_length_width 26 CONFIG.c_s2mm_burst_size 64] [get_bd_cells laser_iq_dma]
        create_bd_cell -type ip -vlnv xilinx.com:ip:axis_data_fifo:2.0 laser_iq_fifo
        set_property -dict [list CONFIG.TDATA_NUM_BYTES 8 CONFIG.FIFO_DEPTH 4096 \
            CONFIG.HAS_TKEEP 1 CONFIG.HAS_TLAST 1 CONFIG.IS_ACLK_ASYNC 0] [get_bd_cells laser_iq_fifo]
        set_property CONFIG.NUM_MI 31 [get_bd_cells pll_extension_axi]
        set_property CONFIG.NUM_SI 11 [get_bd_cells smartconnect_0]
        connect_bd_intf_net [get_bd_intf_pins pll_extension_axi/M29_AXI] [get_bd_intf_pins laser_iq_control/S_AXI]
        connect_bd_intf_net [get_bd_intf_pins pll_extension_axi/M30_AXI] [get_bd_intf_pins laser_iq_dma/S_AXI_LITE]
        connect_bd_intf_net [get_bd_intf_pins laser_iq_capture_0/m_axis] [get_bd_intf_pins laser_iq_fifo/S_AXIS]
        connect_bd_intf_net [get_bd_intf_pins laser_iq_fifo/M_AXIS] [get_bd_intf_pins laser_iq_dma/S_AXIS_S2MM]
        connect_bd_intf_net [get_bd_intf_pins laser_iq_dma/M_AXI_S2MM] [get_bd_intf_pins smartconnect_0/S10_AXI]
        assign_bd_address -offset 0xA0560000 -range 64K -target_address_space \
            [get_bd_addr_spaces zynq_ultra_ps_e_0/Data] [get_bd_addr_segs laser_iq_control/S_AXI/Reg] -force
        assign_bd_address -offset 0xA0570000 -range 64K -target_address_space \
            [get_bd_addr_spaces zynq_ultra_ps_e_0/Data] [get_bd_addr_segs laser_iq_dma/S_AXI_LITE/Reg] -force
        assign_bd_address -target_address_space [get_bd_addr_spaces laser_iq_dma/Data_S2MM]
    }
    foreach pin {laser_iq_capture_0/clk laser_iq_control/s_axi_aclk laser_iq_dma/s_axi_lite_aclk \
                 laser_iq_dma/m_axi_s2mm_aclk laser_iq_fifo/s_axis_aclk \
                 pll_extension_axi/M29_ACLK pll_extension_axi/M30_ACLK} {
        wire_net usp_rf_data_converter_0/clk_adc1 $pin
    }
    foreach pin {laser_iq_capture_0/rst_n laser_iq_control/s_axi_aresetn laser_iq_dma/axi_resetn \
                 pll_extension_axi/M29_ARESETN pll_extension_axi/M30_ARESETN} {
        wire_net proc_sys_reset_0/peripheral_aresetn $pin
    }
    wire_net laser_iq_capture_0/fifo_rst_n laser_iq_fifo/s_axis_aresetn
    wire_net laser_iq_control/gpio_io_o laser_iq_capture_0/control
    wire_net laser_iq_capture_0/status laser_iq_control/gpio2_io_i
    foreach index {0 1} {
        wire_net laser_pll_${index}/monitor_i laser_iq_capture_0/i${index}
        wire_net laser_pll_${index}/monitor_q laser_iq_capture_0/q${index}
        wire_net laser_pll_${index}/monitor_valid laser_iq_capture_0/valid${index}
    }
    validate_bd_design
    save_bd_design
    check_preservation
    if {"prepare_only" in $argv} {close_project; exit 0}
    # The standalone FFT's output products are not included by BD generation.
    set fft [get_files */laser_pll_fft_core.xci]
    set_property generate_synth_checkpoint true $fft
    generate_target all $fft
    generate_target all [get_files design_1.bd]
    create_ip_run $fft
    create_ip_run [get_files design_1.bd]
    }
    check_preservation
    set_property INCREMENTAL_CHECKPOINT {} [get_runs impl_1]
    foreach run [get_runs design_1_laser_pll_*_0_synth_1] {reset_run $run}
    reset_run synth_1
    set source_stamps [dict create]
    foreach source [glob $src/laser_pll* $src/laser_iq_capture.v] {dict set source_stamps $source [file mtime $source]}
    launch_runs synth_1 -jobs 4
    wait_on_run synth_1
    puts "LASER_IQ_CAPTURE_SYNTH_STATUS [get_property STATUS [get_runs synth_1]]"
    if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {error "Synthesis failed"}
    dict for {source stamp} $source_stamps {
        if {[file mtime $source] != $stamp} {error "PLL source changed during synthesis: $source"}
    }
    check_preservation
    launch_runs impl_1 -to_step route_design -jobs 4
    wait_on_run impl_1
    set route_status [get_property STATUS [get_runs impl_1]]
    if {![string match {*route_design Complete*} $route_status] &&
        ![string match {Not started phys_opt_design (Post-Route)} $route_status]} {
        error "Routing failed: $route_status"
    }
    if {![file exists $root/TransportPhaseLockFF.runs/impl_1/design_1_wrapper_routed.dcp]} {
        error "Routing completed without a checkpoint"
    }
    if {[get_property STEPS.POST_ROUTE_PHYS_OPT_DESIGN.IS_ENABLED [get_runs impl_1]]} {
        launch_runs impl_1 -to_step {phys_opt_design (Post-Route)} -jobs 4
        wait_on_run impl_1
        if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Post-route optimization failed"}
    }
    open_run impl_1
    report_timing_summary -delay_type min_max -max_paths 20 -report_unconstrained -file $report_dir/timing_summary.rpt
    report_pulse_width -file $report_dir/pulse_width.rpt
    report_utilization -hierarchical -file $report_dir/utilization.rpt
    report_route_status -file $report_dir/route_status.rpt
    report_drc -file $report_dir/drc.rpt
    set critical_drc {}
    foreach violation [get_drc_violations -quiet] {
        if {[get_property SEVERITY $violation] in {Error {Critical Warning}}} {
            lappend critical_drc $violation
        }
    }
    if {[llength $critical_drc]} {error "Critical DRC violations; bitstream withheld: $critical_drc"}
    report_clock_interaction -file $report_dir/clock_interaction.rpt
    report_cdc -file $report_dir/cdc.rpt
    set pll_registers [get_cells -hierarchical -filter {NAME =~ *laser_pll_* && IS_SEQUENTIAL}]
    report_timing -from $pll_registers -delay_type max -max_paths 20 -file $report_dir/pll_setup_paths.rpt
    report_timing -to $pll_registers -delay_type max -max_paths 20 -append -file $report_dir/pll_setup_paths.rpt
    report_timing -to $pll_registers -delay_type min -max_paths 20 -file $report_dir/pll_hold_paths.rpt
    set setup_slack [get_property SLACK [get_timing_paths -max_paths 1]]
    set hold_slack [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
    # The full summary also contains pulse-width checks, which get_timing_paths
    # does not cover. Require its twelve-column design summary to be present.
    set handle [open $report_dir/timing_summary.rpt r]
    set summary [read $handle]
    close $handle
    set timing_columns {}
    foreach line [split $summary "\n"] {
        set fields [regexp -all -inline {\S+} $line]
        if {[llength $fields] != 12} {continue}
        set numeric 1
        foreach field $fields {if {![string is double -strict $field]} {set numeric 0}}
        if {$numeric} {set timing_columns $fields; break}
    }
    if {![llength $timing_columns]} {error "Cannot read complete design timing summary; bitstream withheld"}
    set pulse_slack [lindex $timing_columns 8]
    set failed_endpoints [expr {[lindex $timing_columns 2] + [lindex $timing_columns 6] + [lindex $timing_columns 10]}]
    puts "LASER_IQ_CAPTURE_WNS $setup_slack"
    puts "LASER_IQ_CAPTURE_WHS $hold_slack"
    puts "LASER_IQ_CAPTURE_WPWS $pulse_slack"
    if {$setup_slack < 0 || $hold_slack < 0 || $pulse_slack < 0 || $failed_endpoints != 0} {
        error "Setup, hold or pulse-width timing failed; bitstream withheld"
    }
    check_preservation
    close_design
    launch_runs impl_1 -to_step write_bitstream -jobs 4
    wait_on_run impl_1
    if {![string match {*write_bitstream Complete*} [get_property STATUS [get_runs impl_1]]]} {
        error "Bitstream generation failed"
    }
    file copy -force $root/TransportPhaseLockFF.runs/impl_1/design_1_wrapper.bit $package/TransportPhaseLockFF.bit
    file copy -force $root/TransportPhaseLockFF.gen/sources_1/bd/design_1/hw_handoff/design_1.hwh $package/TransportPhaseLockFF.hwh
    check_preservation
    close_project
    puts "LASER_IQ_CAPTURE_BITSTREAM_COMPLETE $package"
} message options]} {
    puts stderr [dict get $options -errorinfo]
    catch {close_project}
    exit 1
}
exit 0
