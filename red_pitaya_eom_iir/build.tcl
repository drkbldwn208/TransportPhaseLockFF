# Original STEMlab 125-14 v1.1 converter I/O, clocks, constraints and PS preset.
set root [file normalize [file dirname [info script]]]
set ref [file join $root .. red_pitaya_eom_fra]
set build [file join [pwd] equalizer_build]
if {[file exists $build]} {error "Use a fresh scratch directory."}
set part xc7z010clg400-1
set adc_bus_msb 13
set adc_adapter ltc2145_adc_v1_1
create_project eom_fra $build -part $part
foreach name {axis_red_pitaya_adc ltc2145_adc_v1_1 generator_dac} {add_files $ref/rtl/$name.v}
add_files $root/complex_mode.v
add_files $root/eom_equalizer.v
add_files $root/modes.vh
set_property include_dirs $root [current_fileset]
add_files -fileset constrs_1 $ref/constraints/stemlab_v1_1.xdc
create_bd_design system

create_bd_intf_port -mode Master -vlnv xilinx.com:interface:ddrx_rtl:1.0 DDR
create_bd_intf_port -mode Master -vlnv xilinx.com:display_processing_system7:fixedio_rtl:1.0 FIXED_IO
foreach port {adc_clk_p_i adc_clk_n_i} {create_bd_port -dir I $port}
foreach port {adc_dat_a_i adc_dat_b_i} {create_bd_port -dir I -from $adc_bus_msb -to 0 $port}
foreach port {adc_enc_p_o adc_enc_n_o adc_csn_o dac_clk_o dac_rst_o dac_sel_o dac_wrt_o pll_locked_o} {
    create_bd_port -dir O $port
}
create_bd_port -dir O -from 13 -to 0 dac_dat_o

create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 ps
# The original Z10 systemZ10.tcl and Gen 2 use this x16, 512 MiB geometry.
# The running board OS has initialized PS MIO and DDR.
set_property -dict [list CONFIG.PCW_FPGA_FCLK0_ENABLE {1} CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {125} \
    CONFIG.PCW_UIPARAM_DDR_PARTNO {MT41J256M16 RE-125} CONFIG.PCW_UIPARAM_DDR_BUS_WIDTH {16 Bit} \
    CONFIG.PCW_DDR_RAM_HIGHADDR {0x1FFFFFFF} CONFIG.PCW_USE_S_AXI_HP0 {0} \
    CONFIG.PCW_S_AXI_HP0_DATA_WIDTH {64}] [get_bd_cells ps]
create_bd_cell -type ip -vlnv xilinx.com:ip:clk_wiz:6.0 pll
# AD9767 interleaved frame. Data/select toggle every 4 ns, IQCLK rises
# nominally 1.5 ns after each data launch and IQWRT rises 0.5 ns later.
set_property -dict [list CONFIG.PRIM_IN_FREQ {125} CONFIG.PRIM_SOURCE {Differential_clock_capable_pin} \
    CONFIG.USE_RESET {false} CONFIG.CLKOUT1_REQUESTED_OUT_FREQ {125} CONFIG.CLKOUT2_USED {true} \
    CONFIG.CLKOUT2_REQUESTED_OUT_FREQ {250} CONFIG.CLKOUT3_USED {true} \
    CONFIG.CLKOUT3_REQUESTED_OUT_FREQ {250} CONFIG.CLKOUT3_REQUESTED_PHASE {-45} \
    CONFIG.NUM_OUT_CLKS {3}] [get_bd_cells pll]
create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 reset
foreach {name value} {zero 0 one 1} {
    create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 $name
    set_property CONFIG.CONST_VAL $value [get_bd_cells $name]
}
create_bd_cell -type module -reference $adc_adapter adc
create_bd_cell -type module -reference generator_dac dac

create_bd_cell -type module -reference eom_equalizer eq
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 eq_control
set_property -dict [list CONFIG.C_GPIO_WIDTH 2 CONFIG.C_ALL_OUTPUTS 1 CONFIG.C_DOUT_DEFAULT {0x00000000} CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO2_WIDTH 1 CONFIG.C_ALL_INPUTS_2 1] [get_bd_cells eq_control]
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 control
set_property CONFIG.NUM_MI 1 [get_bd_cells control]
foreach {a b} {DDR ps/DDR FIXED_IO ps/FIXED_IO} {connect_bd_intf_net [get_bd_intf_ports $a] [get_bd_intf_pins $b]}
foreach {a b} {ps/M_AXI_GP0 control/S00_AXI control/M00_AXI eq_control/S_AXI} {connect_bd_intf_net [get_bd_intf_pins $a] [get_bd_intf_pins $b]}
foreach {a b} {adc/m_axis_tdata eq/adc_data eq/dac_data dac/s_axis_tdata eq_control/gpio_io_o eq/mode eq/clipped eq_control/gpio2_io_i one/dout dac/s_axis_tvalid pll/clk_out2 dac/ddr_clk pll/clk_out3 dac/wrt_clk pll/locked dac/locked pll/locked reset/dcm_locked ps/FCLK_RESET0_N reset/ext_reset_in} {connect_bd_net [get_bd_pins $a] [get_bd_pins $b]}
foreach {port pin} {
    adc_clk_p_i pll/clk_in1_p adc_clk_n_i pll/clk_in1_n
    adc_dat_a_i adc/adc_dat_a adc_dat_b_i adc/adc_dat_b adc_csn_o adc/adc_csn
    dac_clk_o dac/dac_clk dac_rst_o dac/dac_rst dac_sel_o dac/dac_sel
    dac_wrt_o dac/dac_wrt dac_dat_o dac/dac_dat pll_locked_o pll/locked
} {connect_bd_net [get_bd_ports $port] [get_bd_pins $pin]}
connect_bd_net [get_bd_pins zero/dout] [get_bd_ports adc_enc_p_o] [get_bd_ports adc_enc_n_o]

foreach pin {adc/aclk dac/aclk eq/clk reset/slowest_sync_clk ps/M_AXI_GP0_ACLK eq_control/s_axi_aclk control/ACLK control/S00_ACLK control/M00_ACLK} {connect_bd_net [get_bd_pins pll/clk_out1] [get_bd_pins $pin]}
foreach pin {dac/aresetn eq/rst_n eq_control/s_axi_aresetn control/ARESETN control/S00_ARESETN control/M00_ARESETN} {connect_bd_net [get_bd_pins reset/peripheral_aresetn] [get_bd_pins $pin]}
assign_bd_address -offset 0x40000000 -range 0x10000 [get_bd_addr_segs eq_control/S_AXI/Reg]
validate_bd_design
if {[get_property CONFIG.C_EXT_RESET_HIGH [get_bd_cells reset]] != 0} {
    error "PS FCLK_RESET0_N requires an active-low external reset input."
}
save_bd_design
set bd [get_files system.bd]
# Build the small PS and converter pipeline in one global synthesis run.
set_property SYNTH_CHECKPOINT_MODE None $bd
generate_target all $bd
add_files -norecurse [make_wrapper -files $bd -top]
set_property top system_wrapper [current_fileset]
update_compile_order -fileset sources_1
# Keep synthesis, routing and their reports in one batch process.
synth_design -top system_wrapper -part $part
opt_design
place_design
phys_opt_design
route_design
report_timing_summary -file $build/timing_summary.rpt
report_utilization -file $build/utilization.rpt
report_io -file $build/io.rpt
report_datasheet -file $build/pin_timing.rpt
report_drc -file $build/drc.rpt
set setup_ns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set hold_ns [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
if {$setup_ns < 0 || $hold_ns < 0} {error "Implementation missed timing: $setup_ns ns setup, $hold_ns ns hold."}
write_checkpoint -force $build/routed.dcp
write_bitstream -force $build/eom_fra.bit

set out $root/overlay
file mkdir $out
file copy -force $build/eom_fra.bit $out/eom_equalizer.bit
file copy -force $build/eom_fra.gen/sources_1/bd/system/hw_handoff/system.hwh $out/eom_equalizer.hwh
puts "Exported equalizer. Worst setup $setup_ns ns, hold $hold_ns ns"
