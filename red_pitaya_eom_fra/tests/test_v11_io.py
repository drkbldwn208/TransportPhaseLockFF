"""Simulate the board-facing input/output registers using Xilinx UNISIM ODDR."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest


def test_v11_schematic_package_pins():
    # FPGA U1A and U1B on original v1.1 development schematic sheets 4 & 5.
    # Each string lists D0 through D13. There are no D[-2] or D[-1] pads on
    # the two 14-bit ADC buses. LED0 is the PLL lock diagnostic.
    expected = {}
    for bus, pins, standard in [
        ("adc_dat_a_i", "Y17 W16 Y16 W15 W14 Y14 W13 V12 V13 T14 T15 V15 T16 V16", "LVCMOS18"),
        ("adc_dat_b_i", "R18 P16 P18 N17 R19 T20 T19 U20 V20 W20 W19 Y19 W18 Y18", "LVCMOS18"),
        ("dac_dat_o", "M19 M20 L19 L20 K19 J19 J20 H20 G19 G20 F19 F20 D20 D19", "LVCMOS33"),
    ]:
        for bit, pin in enumerate(pins.split()):
            expected[f"{bus}[{bit}]"] = pin, standard
    expected.update(adc_clk_p_i=("U18", "DIFF_HSTL_I_18"), adc_clk_n_i=("U19", "DIFF_HSTL_I_18"),
                    adc_enc_p_o=("N20", "LVCMOS18"), adc_enc_n_o=("P20", "LVCMOS18"),
                    adc_csn_o=("V18", "LVCMOS18"), pll_locked_o=("F16", "LVCMOS33"),
                    dac_wrt_o=("M17", "LVCMOS33"), dac_clk_o=("M18", "LVCMOS33"),
                    dac_rst_o=("N15", "LVCMOS33"), dac_sel_o=("N16", "LVCMOS33"))
    xdc = (Path(__file__).resolve().parents[1] / "constraints/stemlab_v1_1.xdc").read_text()
    actual = {}
    for pin, standard, port in re.findall(
            r"PACKAGE_PIN (\w+) IOSTANDARD (\w+)[^}]*\}\s+\[get_ports \{?([\w]+(?:\[\d+\])?)", xdc):
        assert port not in actual
        actual[port] = pin, standard
    assert actual == expected


def test_converter_io_v11(tmp_path):
    root = Path(__file__).resolve().parents[1]
    bin_dir = Path(os.environ.get("VIVADO_BIN", ""))
    xvlog = shutil.which("xvlog") or shutil.which(str(bin_dir / "xvlog"))
    if not xvlog:
        pytest.skip("Set VIVADO_BIN or source Vivado settings64.sh for the UNISIM timing check.")
    bin_dir = Path(xvlog).parent
    commands = [
        [bin_dir / "xvlog", "--sv", bin_dir.parent / "data/verilog/src/glbl.v",
         root / "rtl/axis_red_pitaya_adc.v", root / "rtl/ltc2145_adc_v1_1.v", root / "rtl/generator_dac.v",
         root / "tests/eom_v11_io_tb.sv"],
        [bin_dir / "xelab", "-L", "unisims_ver", "eom_v11_io_tb", "glbl", "-s", "v11"],
        [bin_dir / "xsim", "v11", "-runall"],
    ]
    for command in commands:
        result = subprocess.run(command, cwd=tmp_path, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        assert result.returncode == 0, result.stdout
    assert "PASS: v1.1 ADC" in result.stdout, result.stdout
