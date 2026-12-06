"""Verify that the frequency-acquisition build preserves the other experiments.

Compare the saved block design and original non-PLL source hashes with the
baseline captured before this change. Generated IP products are not source.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "build/FREQUENCY_ACQUISITION"
BASELINE = PACKAGE / "baseline"
PLL_CELLS = {"laser_pll_0", "laser_pll_1"}
INTERCONNECTS = {"pll_extension_axi", "axi_interconnect_0", "intensity_servo_axi"}
NEW_GPIO = {
    "pll_scan": (0xA0500000, "laser_pll_0", "scan_range", "scan_rate"),
    "pll_sweep": (0xA0510000, "laser_pll_0", "scan_control", "gain_control"),
    "pll_direct": (0xA0520000, "laser_pll_0", "direct_gain", "direct_limits"),
    "pll2_scan": (0xA0530000, "laser_pll_1", "scan_range", "scan_rate"),
    "pll2_sweep": (0xA0540000, "laser_pll_1", "scan_control", "gain_control"),
    "pll2_direct": (0xA0550000, "laser_pll_1", "direct_gain", "direct_limits"),
}


def source_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_check():
    expected = json.loads((BASELINE / "protected_source_hashes.json").read_text())
    changed = []
    for name, digest in expected["protected_files"].items():
        path = ROOT / name
        if not path.exists() or source_hash(path) != digest:
            changed.append(name)
    if changed:
        raise AssertionError("Protected non-PLL source changed: " + ", ".join(changed))
    return len(expected["protected_files"])


def design_check(allowed_added):
    old = json.loads((BASELINE / "design_1.bd").read_text())["design"]
    path = ROOT / "TransportPhaseLockFF.srcs/sources_1/bd/design_1/design_1.bd"
    new = json.loads(path.read_text())["design"]
    old_cells, new_cells = old["components"], new["components"]
    assert set(old_cells) <= set(new_cells), "An existing BD cell was removed"
    added = set(new_cells) - set(old_cells)
    assert added <= allowed_added, ("Unexpected new BD cells", added - allowed_added)
    for name, cell in old_cells.items():
        if name in PLL_CELLS:
            continue
        before = dict(cell.get("parameters", {}))
        after = dict(new_cells[name].get("parameters", {}))
        if name in INTERCONNECTS:
            old_masters = int(before.get("NUM_MI", {}).get("value", 1))
            new_masters = int(after.get("NUM_MI", {}).get("value", 1))
            assert old_masters <= new_masters <= old_masters + len(allowed_added), name
            before.pop("NUM_MI", None)
            after.pop("NUM_MI", None)
        assert before == after, ("Peripheral parameters changed", name)
        assert cell.get("vlnv") == new_cells[name].get("vlnv"), name
        # Hierarchical controller and counter designs are protected in full.
        if "components" in cell and name not in INTERCONNECTS:
            for section in ("components", "nets", "interface_nets", "ports", "interface_ports"):
                assert cell.get(section) == new_cells[name].get(section), (name, section)
    assert old.get("ports") == new.get("ports"), "External scalar ports changed"
    assert old.get("interface_ports") == new.get("interface_ports"), "External interfaces changed"

    def protected_groups(design, section, port_key):
        groups = set()
        for net in design[section].values():
            group = frozenset(port for port in net[port_key]
                              if port.partition("/")[0] not in PLL_CELLS | allowed_added)
            if group:
                groups.add(group)
        return groups

    checked_nets = 0
    for section, key in (("nets", "ports"), ("interface_nets", "interface_ports")):
        before = protected_groups(old, section, key)
        after = protected_groups(new, section, key)
        # New AXI master clock/reset pins may be added, but existing protected
        # pins must retain exactly their mutual connectivity.
        old_ports = set().union(*before)
        after = {frozenset(group & old_ports) for group in after if group & old_ports}
        assert before == after, ("Protected connections changed", section,
                                 "missing", before - after, "new", after - before)
        checked_nets += len(before)
    for master, definition in old["addressing"].items():
        for space, detail in definition["address_spaces"].items():
            current = new["addressing"][master]["address_spaces"][space]["segments"]
            for segment, value in detail["segments"].items():
                assert current[segment] == value, ("Address changed", master, space, segment)

    for adc, pll, dac in (("m03_axis", "laser_pll_0", "s11_axis"),
                          ("m11_axis", "laser_pll_1", "s13_axis")):
        groups = [set(n["interface_ports"]) for n in new["interface_nets"].values()]
        assert {f"usp_rf_data_converter_0/{adc}", f"{pll}/s_axis"} in groups
        assert {f"{pll}/m_axis", f"usp_rf_data_converter_0/{dac}"} in groups
    net_groups = [set(n["ports"]) for n in new["nets"].values()]
    addresses = new["addressing"]["/zynq_ultra_ps_e_0"]["address_spaces"]["Data"]["segments"]
    for name in added:
        address, pll, low_port, high_port = NEW_GPIO[name]
        params = new_cells[name]["parameters"]
        for parameter, value in (("C_IS_DUAL", "1"), ("C_GPIO_WIDTH", "32"),
                                 ("C_GPIO2_WIDTH", "32"), ("C_ALL_OUTPUTS", "1"),
                                 ("C_ALL_OUTPUTS_2", "1")):
            assert params[parameter]["value"] == value, (name, parameter)
        segment = next(v for v in addresses.values() if v["address_block"] == f"/{name}/S_AXI/Reg")
        assert int(segment["offset"], 16) == address and segment["range"] == "64K", name
        for source, sink in ((f"{name}/gpio_io_o", f"{pll}/{low_port}"),
                             (f"{name}/gpio2_io_o", f"{pll}/{high_port}"),
                             ("usp_rf_data_converter_0/clk_adc1", f"{name}/s_axi_aclk"),
                             ("proc_sys_reset_0/peripheral_aresetn", f"{name}/s_axi_aresetn")):
            assert any({source, sink} <= net for net in net_groups), (source, sink)
    if added:
        for prefix, pll in (("pll", "laser_pll_0"), ("pll2", "laser_pll_1")):
            assert any({f"{prefix}_iir_pole/gpio2_io_o", f"{pll}/direct_slew"} <= net
                       for net in net_groups), (prefix, "direct_slew")
    return dict(protected_nets=checked_nets, added_cells=sorted(added),
                existing_addresses_unchanged=True, converter_parameters_unchanged=True)


def generated_check():
    path = ROOT / "TransportPhaseLockFF.gen/sources_1/bd/design_1/synth/design_1.v"
    rtl = path.read_text()

    def ports(instance):
        match = re.search(rf"\b{instance}\s*\((.*?)\);", rtl, re.S)
        assert match, ("Missing generated instance", instance)
        return dict(re.findall(r"\.([A-Za-z0-9_]+)\s*\(\s*([^()]*)\s*\)", match[1]))

    rf = ports("usp_rf_data_converter_0")
    for adc, pll, dac in (("m03_axis", "laser_pll_0", "s11_axis"),
                          ("m11_axis", "laser_pll_1", "s13_axis")):
        module = ports(pll)
        for signal in ("tdata", "tvalid", "tready"):
            assert rf[f"{adc}_{signal}"] == module[f"s_axis_{signal}"], (adc, signal)
            assert rf[f"{dac}_{signal}"] == module[f"m_axis_{signal}"], (dac, signal)
    assert ports("servo_mux_0")["dac_command_muxed"] == ports("intensity_linearized_0")["legacy_command"]
    assert ports("servo_mux_0")["photon_active"] == ports("photon_counter_contr_0")["shot_active"]
    return source_hash(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-added", nargs="*", default=[])
    parser.add_argument("--generated", action="store_true")
    args = parser.parse_args()
    result = design_check(set(args.allow_added))
    result["protected_source_files"] = source_check()
    if args.generated:
        result["generated_rtl_sha256"] = generated_check()
    result["status"] = "pass"
    PACKAGE.mkdir(parents=True, exist_ok=True)
    (PACKAGE / "preservation_check.json").write_text(json.dumps(result, indent=2) + "\n")
    print("PASS: frequency acquisition preservation", json.dumps(result))


if __name__ == "__main__":
    main()
