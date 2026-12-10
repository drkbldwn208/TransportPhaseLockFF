# Stock STEMlab 125-14 v1.1 / XC7Z010-1CLG400.
# ADC and LED locations from RedPitaya-FPGA/brd/redpitaya/1.1/part0_pins.xml.
# DAC locations from its prj/pyrpl/sdc/red_pitaya.xdc. The v1.1 schematic
# sheets 4 and 5 label ADC D0..D13 and the interleaved DAC bus directly.
# Vendor source revision 193483ef25daa8e78c9313a05ca6e5d30dcfd868.
#
# LTC2145-14 full-rate CMOS data changes 0..0.6 ns after CLKOUT+ falls
# (datasheet timing characteristics and Figure 14). Sample on the rising edge.
# Allow +/-0.2 ns of relative PCB clock/data skew; this is a design assumption.
set_input_delay -clock adc_clk_p_i -clock_fall -min -0.200 [get_ports {adc_dat_a_i[*] adc_dat_b_i[*]}]
set_input_delay -clock adc_clk_p_i -clock_fall -max  0.800 [get_ports {adc_dat_a_i[*] adc_dat_b_i[*]}]
set_property IOB TRUE [get_ports {adc_dat_a_i[*] adc_dat_b_i[*]}]

set_property -dict {PACKAGE_PIN Y17 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[0]}]
set_property -dict {PACKAGE_PIN W16 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[1]}]
set_property -dict {PACKAGE_PIN Y16 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[2]}]
set_property -dict {PACKAGE_PIN W15 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[3]}]
set_property -dict {PACKAGE_PIN W14 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[4]}]
set_property -dict {PACKAGE_PIN Y14 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[5]}]
set_property -dict {PACKAGE_PIN W13 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[6]}]
set_property -dict {PACKAGE_PIN V12 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[7]}]
set_property -dict {PACKAGE_PIN V13 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[8]}]
set_property -dict {PACKAGE_PIN T14 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[9]}]
set_property -dict {PACKAGE_PIN T15 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[10]}]
set_property -dict {PACKAGE_PIN V15 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[11]}]
set_property -dict {PACKAGE_PIN T16 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[12]}]
set_property -dict {PACKAGE_PIN V16 IOSTANDARD LVCMOS18} [get_ports {adc_dat_a_i[13]}]

set_property -dict {PACKAGE_PIN R18 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[0]}]
set_property -dict {PACKAGE_PIN P16 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[1]}]
set_property -dict {PACKAGE_PIN P18 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[2]}]
set_property -dict {PACKAGE_PIN N17 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[3]}]
set_property -dict {PACKAGE_PIN R19 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[4]}]
set_property -dict {PACKAGE_PIN T20 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[5]}]
set_property -dict {PACKAGE_PIN T19 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[6]}]
set_property -dict {PACKAGE_PIN U20 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[7]}]
set_property -dict {PACKAGE_PIN V20 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[8]}]
set_property -dict {PACKAGE_PIN W20 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[9]}]
set_property -dict {PACKAGE_PIN W19 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[10]}]
set_property -dict {PACKAGE_PIN Y19 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[11]}]
set_property -dict {PACKAGE_PIN W18 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[12]}]
set_property -dict {PACKAGE_PIN Y18 IOSTANDARD LVCMOS18} [get_ports {adc_dat_b_i[13]}]

set_property -dict {PACKAGE_PIN U18 IOSTANDARD DIFF_HSTL_I_18} [get_ports adc_clk_p_i]
set_property -dict {PACKAGE_PIN U19 IOSTANDARD DIFF_HSTL_I_18} [get_ports adc_clk_n_i]
set_property -dict {PACKAGE_PIN N20 IOSTANDARD LVCMOS18} [get_ports adc_enc_p_o]
set_property -dict {PACKAGE_PIN P20 IOSTANDARD LVCMOS18} [get_ports adc_enc_n_o]
set_property -dict {PACKAGE_PIN V18 IOSTANDARD LVCMOS18} [get_ports adc_csn_o]
set_property -dict {PACKAGE_PIN F16 IOSTANDARD LVCMOS33} [get_ports pll_locked_o]
set_property -dict {SLEW FAST DRIVE 8} [get_ports {adc_enc_p_o adc_enc_n_o adc_csn_o}]

set_property -dict {PACKAGE_PIN M19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[0]}]
set_property -dict {PACKAGE_PIN M20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[1]}]
set_property -dict {PACKAGE_PIN L19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[2]}]
set_property -dict {PACKAGE_PIN L20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[3]}]
set_property -dict {PACKAGE_PIN K19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[4]}]
set_property -dict {PACKAGE_PIN J19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[5]}]
set_property -dict {PACKAGE_PIN J20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[6]}]
set_property -dict {PACKAGE_PIN H20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[7]}]
set_property -dict {PACKAGE_PIN G19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[8]}]
set_property -dict {PACKAGE_PIN G20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[9]}]
set_property -dict {PACKAGE_PIN F19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[10]}]
set_property -dict {PACKAGE_PIN F20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[11]}]
set_property -dict {PACKAGE_PIN D20 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[12]}]
set_property -dict {PACKAGE_PIN D19 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_dat_o[13]}]
set_property -dict {PACKAGE_PIN M17 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_wrt_o}]
set_property -dict {PACKAGE_PIN N16 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_sel_o}]
set_property -dict {PACKAGE_PIN M18 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_clk_o}]
set_property -dict {PACKAGE_PIN N15 IOSTANDARD LVCMOS33 SLEW FAST DRIVE 8} [get_ports {dac_rst_o}]
