# Build from a scratch directory using Vivado 2024.1; optional -tclargs build_dir.
# The original 125-14 v1.1 FRA supplies the physical I/O and DMA configuration.
set root [file normalize [file dirname [info script]]]
set fra [file join $root .. red_pitaya_eom_fra]
set eq [file join $root .. red_pitaya_eom_iir]
# Use one router thread for reproducible runs on the Zynq-7010.
set_param general.maxThreads 1
set build [file normalize [file join [pwd] eom_ringdown_build]]
if {$argc == 1} {set build [file normalize [lindex $argv 0]]}
if {$argc > 1 || [file exists [file join $build eom_ringdown.xpr]]} {
    error "Supply a fresh build directory for this project."
}
set part xc7z010clg400-1
create_project eom_ringdown $build -part $part
add_files -norecurse [list $fra/rtl/ltc2145_adc_v1_1.v $fra/rtl/axis_red_pitaya_adc.v $fra/rtl/generator_dac.v $fra/rtl/eom_fra_core.v]
add_files -norecurse [list $eq/eom_equalizer.v $eq/complex_mode.v $eq/modes.vh $root/eom_ringdown.v]
set_property include_dirs $eq [current_fileset]
add_files -norecurse $fra/rtl/eom_sine_q13.mem
add_files -fileset constrs_1 -norecurse $fra/constraints/stemlab_v1_1.xdc
create_bd_design system

create_bd_intf_port -mode Master -vlnv xilinx.com:interface:ddrx_rtl:1.0 DDR
create_bd_intf_port -mode Master -vlnv xilinx.com:display_processing_system7:fixedio_rtl:1.0 FIXED_IO
foreach port {adc_clk_p_i adc_clk_n_i} {create_bd_port -dir I $port}
foreach port {adc_dat_a_i adc_dat_b_i} {create_bd_port -dir I -from 13 -to 0 $port}
foreach port {adc_enc_p_o adc_enc_n_o adc_csn_o dac_clk_o dac_rst_o dac_sel_o dac_wrt_o pll_locked_o} {
    create_bd_port -dir O $port
}
create_bd_port -dir O -from 13 -to 0 dac_dat_o

create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 ps
# The original Z10 systemZ10.tcl and Gen 2 use this x16, 512 MiB geometry.
# The running board OS has initialized PS MIO and DDR.
set_property -dict [list CONFIG.PCW_FPGA_FCLK0_ENABLE {1} CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {125} \
    CONFIG.PCW_UIPARAM_DDR_PARTNO {MT41J256M16 RE-125} CONFIG.PCW_UIPARAM_DDR_BUS_WIDTH {16 Bit} \
    CONFIG.PCW_DDR_RAM_HIGHADDR {0x1FFFFFFF} CONFIG.PCW_USE_S_AXI_HP0 {1} \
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
create_bd_cell -type module -reference ltc2145_adc_v1_1 adc
create_bd_cell -type module -reference generator_dac dac
create_bd_cell -type module -reference eom_ringdown core

foreach name {rd_tone rd_control rd_length rd_window eq_control} {
    create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 $name
    set_property -dict [list CONFIG.C_ALL_OUTPUTS {1} CONFIG.C_DOUT_DEFAULT {0x00000000}] [get_bd_cells $name]
}
set_property -dict [list CONFIG.C_GPIO_WIDTH {32} CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO2_WIDTH {13} \
    CONFIG.C_ALL_OUTPUTS_2 {1} CONFIG.C_DOUT_DEFAULT_2 {0x00000000}] [get_bd_cells rd_tone]
set_property -dict [list CONFIG.C_GPIO_WIDTH {1} CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO2_WIDTH {32} \
    CONFIG.C_ALL_INPUTS_2 {1}] [get_bd_cells rd_control]
set_property CONFIG.C_GPIO_WIDTH {32} [get_bd_cells rd_length]

set_property -dict [list CONFIG.C_GPIO_WIDTH {32} CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_OUTPUTS_2 {1} CONFIG.C_DOUT_DEFAULT_2 {0x00000000}] [get_bd_cells rd_window]
set_property -dict [list CONFIG.C_GPIO_WIDTH {2} CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO2_WIDTH {4} CONFIG.C_ALL_INPUTS_2 {1}] [get_bd_cells eq_control]

create_bd_cell -type ip -vlnv xilinx.com:ip:axis_data_fifo:2.0 capture_fifo
set_property -dict [list CONFIG.TDATA_NUM_BYTES {4} CONFIG.FIFO_DEPTH {16384} \
    CONFIG.HAS_TKEEP {1} CONFIG.HAS_TLAST {1}] [get_bd_cells capture_fifo]
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:7.1 rd_dma
set_property -dict [list CONFIG.c_include_sg {0} CONFIG.c_include_mm2s {0} \
    CONFIG.c_sg_length_width {26} CONFIG.c_m_axi_s2mm_data_width {64} \
    CONFIG.c_s_axis_s2mm_tdata_width {32} CONFIG.c_s2mm_burst_size {16}] [get_bd_cells rd_dma]
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 control
set_property CONFIG.NUM_MI {6} [get_bd_cells control]
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 memory
set_property CONFIG.NUM_MI {1} [get_bd_cells memory]

connect_bd_intf_net [get_bd_intf_ports DDR] [get_bd_intf_pins ps/DDR]
connect_bd_intf_net [get_bd_intf_ports FIXED_IO] [get_bd_intf_pins ps/FIXED_IO]
foreach {source sink} {
    ps/M_AXI_GP0 control/S00_AXI
    control/M00_AXI rd_tone/S_AXI
    control/M01_AXI rd_control/S_AXI
    control/M02_AXI rd_length/S_AXI
    control/M03_AXI rd_dma/S_AXI_LITE
    control/M04_AXI rd_window/S_AXI
    control/M05_AXI eq_control/S_AXI
    core/m_axis capture_fifo/S_AXIS
    capture_fifo/M_AXIS rd_dma/S_AXIS_S2MM
    rd_dma/M_AXI_S2MM memory/S00_AXI
    memory/M00_AXI ps/S_AXI_HP0
} {connect_bd_intf_net [get_bd_intf_pins $source] [get_bd_intf_pins $sink]}
foreach {source sink} {
    adc/m_axis_tdata core/adc_data
    core/dac_data dac/s_axis_tdata
    one/dout dac/s_axis_tvalid
    eq_control/gpio_io_o core/mode
    core/eq_status eq_control/gpio2_io_i
    rd_window/gpio_io_o core/pre_samples
    rd_window/gpio2_io_o core/burst_samples
    rd_tone/gpio_io_o core/fcw
    rd_tone/gpio2_io_o core/amplitude
    rd_control/gpio_io_o core/arm
    core/status rd_control/gpio2_io_i
    rd_length/gpio_io_o core/total_samples
    pll/clk_out2 dac/ddr_clk
    pll/clk_out3 dac/wrt_clk
    pll/locked dac/locked
    pll/locked reset/dcm_locked
    ps/FCLK_RESET0_N reset/ext_reset_in
    rd_dma/s2mm_prmry_reset_out_n capture_fifo/s_axis_aresetn
} {connect_bd_net [get_bd_pins $source] [get_bd_pins $sink]}
foreach {port pin} {
    adc_clk_p_i pll/clk_in1_p adc_clk_n_i pll/clk_in1_n
    adc_dat_a_i adc/adc_dat_a adc_dat_b_i adc/adc_dat_b adc_csn_o adc/adc_csn
    dac_clk_o dac/dac_clk dac_rst_o dac/dac_rst dac_sel_o dac/dac_sel
    dac_wrt_o dac/dac_wrt dac_dat_o dac/dac_dat pll_locked_o pll/locked
} {connect_bd_net [get_bd_ports $port] [get_bd_pins $pin]}
connect_bd_net [get_bd_pins zero/dout] [get_bd_ports adc_enc_p_o] [get_bd_ports adc_enc_n_o]
foreach pin {
    adc/aclk dac/aclk core/clk reset/slowest_sync_clk
    ps/M_AXI_GP0_ACLK ps/S_AXI_HP0_ACLK control/ACLK control/S00_ACLK control/M00_ACLK
    control/M01_ACLK control/M02_ACLK control/M03_ACLK control/M04_ACLK rd_window/s_axi_aclk rd_tone/s_axi_aclk
    control/M05_ACLK eq_control/s_axi_aclk
    rd_control/s_axi_aclk rd_length/s_axi_aclk memory/ACLK memory/S00_ACLK memory/M00_ACLK
    rd_dma/s_axi_lite_aclk rd_dma/m_axi_s2mm_aclk capture_fifo/s_axis_aclk
} {connect_bd_net [get_bd_pins pll/clk_out1] [get_bd_pins $pin]}
foreach pin {
    dac/aresetn core/rst_n control/ARESETN control/S00_ARESETN control/M00_ARESETN
    control/M01_ARESETN control/M02_ARESETN control/M03_ARESETN control/M04_ARESETN rd_window/s_axi_aresetn rd_tone/s_axi_aresetn
    control/M05_ARESETN eq_control/s_axi_aresetn
    rd_control/s_axi_aresetn rd_length/s_axi_aresetn memory/ARESETN memory/S00_ARESETN
    memory/M00_ARESETN rd_dma/axi_resetn
} {connect_bd_net [get_bd_pins reset/peripheral_aresetn] [get_bd_pins $pin]}
foreach {offset segment} {
    0x40000000 rd_tone/S_AXI/Reg
    0x40010000 rd_control/S_AXI/Reg
    0x40020000 rd_length/S_AXI/Reg
    0x40030000 rd_window/S_AXI/Reg
    0x40040000 eq_control/S_AXI/Reg
    0x40400000 rd_dma/S_AXI_LITE/Reg
} {assign_bd_address -offset $offset -range 0x10000 [get_bd_addr_segs $segment]}
assign_bd_address -offset 0 -range 0x20000000 -target_address_space [get_bd_addr_spaces rd_dma/Data_S2MM] \
    [get_bd_addr_segs ps/S_AXI_HP0/HP0_DDR_LOWOCM]
validate_bd_design
if {[get_property CONFIG.C_EXT_RESET_HIGH [get_bd_cells reset]] != 0} {
    error "PS FCLK_RESET0_N requires an active-low external reset input."
}
save_bd_design
set bd [get_files system.bd]
# Global synthesis also carries the sine initialization file into the core.
set_property SYNTH_CHECKPOINT_MODE None $bd
generate_target all $bd
add_files -norecurse [make_wrapper -files $bd -top]
set_property top system_wrapper [current_fileset]
update_compile_order -fileset sources_1
# Keep synthesis, routing and their reports in one batch process.
synth_design -top system_wrapper -part $part
opt_design
place_design -directive Explore
phys_opt_design -directive AggressiveExplore
write_checkpoint -force $build/placed.dcp
route_design -directive Explore
if {[get_property SLACK [get_timing_paths -delay_type max -max_paths 1]] < 0} {
    phys_opt_design -directive AggressiveExplore
}
report_timing_summary -file $build/timing_summary.rpt
report_utilization -file $build/utilization.rpt
report_io -file $build/io.rpt
report_datasheet -file $build/pin_timing.rpt
report_drc -file $build/drc.rpt
set setup_ns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set hold_ns [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
if {$setup_ns < 0 || $hold_ns < 0} {error "Implementation missed timing: $setup_ns ns setup, $hold_ns ns hold."}
write_checkpoint -force $build/routed.dcp
set out $root/overlay
file mkdir $out
write_bitstream -force $build/eom_ringdown.bit
file copy -force $build/eom_ringdown.gen/sources_1/bd/system/hw_handoff/system.hwh $out/eom_ringdown.hwh
# Publish by rename: the RFSoC close-write watcher only handles .bit writes.
file copy -force $build/eom_ringdown.bit $out/eom_ringdown.bit.tmp
file rename -force $out/eom_ringdown.bit.tmp $out/eom_ringdown.bit
foreach report {timing_summary.rpt utilization.rpt} {
    file copy -force $build/$report $out/$report
}
set info [open $out/build_info.txt w]
puts $info "STEMlab 125-14 v1.1 / $part / Vivado [version -short]"
puts $info "Post-route worst setup slack $setup_ns ns, worst hold slack $hold_ns ns."
puts $info "125 MHz IN1 -> loop FRA equalizer -> OUT1 (10 clocks in bypass); independent phase-reset DDS burst on OUT2. DMA 15.625 MS/s, signed int16 IN1 then IN2."
puts $info "eq_control 0x40040000: CH1 mode (0 mute, 1 bypass, 2 filter), CH2 routing bit 3, mode bits 2:1, clipped bit 0."
puts $info "rd_tone: FCW and peak codes; rd_control: arm and status 0x52440200|flags; rd_length: total samples."
puts $info "rd_window: pre and burst lengths in sample periods; DMA rd_dma length width 26."
close $info
puts "Exported $out/eom_ringdown.bit and matching HWH."
