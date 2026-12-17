set_clock_groups -asynchronous -group [get_clocks clk_pl_0] -group [get_clocks RFADC1_CLK]

set_property PACKAGE_PIN G15 [get_ports dac_cs_0] 
set_property IOSTANDARD LVCMOS18 [get_ports dac_cs_0]

set_property PACKAGE_PIN G16 [get_ports dac_mosi_0]
set_property IOSTANDARD LVCMOS18 [get_ports dac_mosi_0]

set_property PACKAGE_PIN H15 [get_ports dac_sclk_0]
set_property IOSTANDARD LVCMOS18 [get_ports dac_sclk_0]

set_property PACKAGE_PIN M15 [get_ports adc_cs_n_0]
set_property IOSTANDARD LVCMOS18 [get_ports adc_cs_n_0] 

set_property PACKAGE_PIN N15 [get_ports adc_sdata0_0]
set_property IOSTANDARD LVCMOS18 [get_ports adc_sdata0_0]

set_property PACKAGE_PIN M16 [get_ports adc_sdata1_0]
set_property IOSTANDARD LVCMOS18 [get_ports adc_sdata1_0]

set_property PACKAGE_PIN N16 [get_ports adc_sclk_0]
set_property IOSTANDARD LVCMOS18 [get_ports adc_sclk_0]

set_property PACKAGE_PIN L17 [get_ports pmod_digital_in_0]
set_property IOSTANDARD LVCMOS18 [get_ports pmod_digital_in_0]

set_property PACKAGE_PIN M17 [get_ports pmod_digital_in_1]
set_property IOSTANDARD LVCMOS18 [get_ports pmod_digital_in_1]

set_property PACKAGE_PIN M14 [get_ports pmod_photon_counter_pulses]
set_property IOSTANDARD LVCMOS18 [get_ports pmod_photon_counter_pulses]

set_property PACKAGE_PIN N14 [get_ports pmod_photon_counter_trigger]
set_property IOSTANDARD LVCMOS18 [get_ports pmod_photon_counter_trigger]

# Dedicated photon-PI engagement edge. ZCU216 J46, PMOD0_4_LS.
set_property PACKAGE_PIN G13 [get_ports pmod_photon_engage]
set_property IOSTANDARD LVCMOS18 [get_ports pmod_photon_engage]
