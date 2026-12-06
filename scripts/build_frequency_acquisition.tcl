# Frequency-only laser acquisition, preserving the user's current saved BD.
# The user's shell monitor owns pynq_overlays; this script never programs hardware.
set root [file normalize [file join [file dirname [info script]] ..]]
set package $root/build/FREQUENCY_ACQUISITION
set report_dir $package/reports
file mkdir $report_dir
set added_gpio {pll_scan pll_sweep pll_direct pll2_scan pll2_sweep pll2_direct}

proc check_preservation {generated} {
    global root added_gpio
    set command [list python3 $root/scripts/check_frequency_acquisition.py --allow-added {*}$added_gpio]
    if {$generated} {lappend command --generated}
    puts [exec {*}$command]
}

proc connect_preserving {source destination} {
    set old [get_bd_nets -quiet -of_objects $destination]
    if {![llength $old]} {
        connect_bd_net $source $destination
    } elseif {$old ne [get_bd_nets -quiet -of_objects $source]} {
        error "Refusing to replace an existing connection at $destination"
    }
}

if {[catch {
    foreach required {design_1.bd TransportPhaseLockFF.xpr protected_source_hashes.json} {
        if {![file exists $package/baseline/$required]} {error "Missing pre-edit baseline: $required"}
    }
    check_preservation 0
    open_project $root/TransportPhaseLockFF.xpr
    open_bd_design [get_files design_1.bd]
    foreach run [get_runs] {
        if {[regexp -nocase {running|queued|launching} [get_property STATUS $run]]} {
            if {[lsearch -exact $argv resume_after_cancel] < 0} {
                error "A Vivado run is already active: $run. Refusing concurrent build."
            }
            # Explicit recovery only after this script's process group has
            # been stopped and no other session owns this project.
            catch {stop_runs $run}
            reset_run $run
        }
    }
    set src $root/TransportPhaseLockFF.srcs/sources_1/new
    set retired {laser_pll_monitor.sv laser_pll_fra.sv laser_pll_phase_probe.sv laser_pll_rf_pm.sv
                 laser_pll_error.sv laser_pll_tracking.sv laser_pll_unwrap.sv laser_pll_phase_scale.sv}
    foreach source [glob $src/laser_pll*.sv $src/laser_pll*.v $src/laser_pll*.vh $src/laser_pll*.mem] {
        set existing [get_files -quiet $source]
        if {[file tail $source] in $retired} {
            if {[llength $existing]} {remove_files $existing}
        } elseif {![llength $existing]} {add_files -norecurse $source}
    }
    set include_dirs [get_property include_dirs [get_filesets sources_1]]
    if {$src ni $include_dirs} {
        lappend include_dirs $src
        set_property include_dirs $include_dirs [get_filesets sources_1]
    }
    update_compile_order -fileset sources_1
    foreach ip {design_1_laser_pll_0_0 design_1_laser_pll_1_0} {
        update_module_reference [get_ips $ip]
    }

    # Append six AXI slots. No existing peripheral, converter or address moves.
    set extension [get_bd_cells pll_extension_axi]
    set old_slots [get_property CONFIG.NUM_MI $extension]
    if {$old_slots ni {23 29}} {error "Unexpected PLL interconnect size $old_slots"}
    set_property CONFIG.NUM_MI 29 $extension
    set clk [get_bd_pins usp_rf_data_converter_0/clk_adc1]
    set rst [get_bd_pins proc_sys_reset_0/peripheral_aresetn]
    foreach {name slot address pll low_port high_port high_default} {
        pll_scan   23 0xA0500000 laser_pll_0 scan_range   scan_rate     0
        pll_sweep  24 0xA0510000 laser_pll_0 scan_control gain_control  65535
        pll_direct 25 0xA0520000 laser_pll_0 direct_gain  direct_limits 0
        pll2_scan   26 0xA0530000 laser_pll_1 scan_range   scan_rate     0
        pll2_sweep  27 0xA0540000 laser_pll_1 scan_control gain_control  65535
        pll2_direct 28 0xA0550000 laser_pll_1 direct_gain  direct_limits 0
    } {
        set gpio [get_bd_cells -quiet $name]
        if {![llength $gpio]} {
            set gpio [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 $name]
            set_property -dict [list CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO_WIDTH 32 CONFIG.C_GPIO2_WIDTH 32 \
                CONFIG.C_ALL_INPUTS 0 CONFIG.C_ALL_INPUTS_2 0 \
                CONFIG.C_ALL_OUTPUTS 1 CONFIG.C_ALL_OUTPUTS_2 1 \
                CONFIG.C_DOUT_DEFAULT 0x00000000 CONFIG.C_DOUT_DEFAULT_2 [format 0x%08X $high_default]] $gpio
            connect_bd_intf_net [get_bd_intf_pins pll_extension_axi/M${slot}_AXI] [get_bd_intf_pins $name/S_AXI]
            assign_bd_address -offset $address -range 64K -target_address_space \
                [get_bd_addr_spaces zynq_ultra_ps_e_0/Data] [get_bd_addr_segs $name/S_AXI/Reg] -force
        }
        connect_preserving $clk [get_bd_pins $name/s_axi_aclk]
        connect_preserving $rst [get_bd_pins $name/s_axi_aresetn]
        connect_preserving $clk [get_bd_pins pll_extension_axi/M${slot}_ACLK]
        connect_preserving $rst [get_bd_pins pll_extension_axi/M${slot}_ARESETN]
        connect_preserving [get_bd_pins $name/gpio_io_o] [get_bd_pins $pll/$low_port]
        connect_preserving [get_bd_pins $name/gpio2_io_o] [get_bd_pins $pll/$high_port]
    }
    connect_preserving [get_bd_pins pll_iir_pole/gpio2_io_o] [get_bd_pins laser_pll_0/direct_slew]
    connect_preserving [get_bd_pins pll2_iir_pole/gpio2_io_o] [get_bd_pins laser_pll_1/direct_slew]
    validate_bd_design
    save_bd_design
    check_preservation 0
    report_ip_status -file $report_dir/ip_status.rpt
    if {[lsearch -exact $argv prepare_only] >= 0} {
        close_project
        puts "FREQUENCY_ACQUISITION_BD_PREPARED"
        exit 0
    }

    # The standalone FFT's output products are not included by BD generation.
    set fft [get_files */laser_pll_fft_core.xci]
    set_property generate_synth_checkpoint true $fft
    generate_target all $fft
    generate_target all [get_files design_1.bd]
    create_ip_run $fft
    create_ip_run [get_files design_1.bd]
    check_preservation 1
    set_property INCREMENTAL_CHECKPOINT {} [get_runs impl_1]
    foreach run [get_runs design_1_laser_pll_*_0_synth_1] {reset_run $run}
    reset_run synth_1
    set source_stamps [dict create]
    foreach source [glob $src/laser_pll*] {dict set source_stamps $source [file mtime $source]}
    launch_runs synth_1 -jobs 4
    wait_on_run synth_1
    puts "FREQUENCY_ACQUISITION_SYNTH_STATUS [get_property STATUS [get_runs synth_1]]"
    if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {error "Synthesis failed"}
    dict for {source stamp} $source_stamps {
        if {[file mtime $source] != $stamp} {error "PLL source changed during synthesis: $source"}
    }
    check_preservation 1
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
    puts "FREQUENCY_ACQUISITION_WNS $setup_slack"
    puts "FREQUENCY_ACQUISITION_WHS $hold_slack"
    puts "FREQUENCY_ACQUISITION_WPWS $pulse_slack"
    if {$setup_slack < 0 || $hold_slack < 0 || $pulse_slack < 0 || $failed_endpoints != 0} {
        error "Setup, hold or pulse-width timing failed; bitstream withheld"
    }
    check_preservation 1
    close_design
    launch_runs impl_1 -to_step write_bitstream -jobs 4
    wait_on_run impl_1
    if {![string match {*write_bitstream Complete*} [get_property STATUS [get_runs impl_1]]]} {
        error "Bitstream generation failed"
    }
    file copy -force $root/TransportPhaseLockFF.runs/impl_1/design_1_wrapper.bit $package/TransportPhaseLockFF.bit
    file copy -force $root/TransportPhaseLockFF.gen/sources_1/bd/design_1/hw_handoff/design_1.hwh $package/TransportPhaseLockFF.hwh
    check_preservation 1
    close_project
    puts "FREQUENCY_ACQUISITION_BITSTREAM_COMPLETE $package"
} message options]} {
    puts stderr [dict get $options -errorinfo]
    catch {close_project}
    exit 1
}
exit 0
