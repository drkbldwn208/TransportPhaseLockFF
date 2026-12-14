"""Run the core simulation with Icarus Verilog or Vivado XSim."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    reference_rtl = root.parent / "red_pitaya_eom_fra/rtl"
    equalizer = root.parent / "red_pitaya_eom_iir"
    sources = [reference_rtl / "eom_fra_core.v", equalizer / "complex_mode.v",
               equalizer / "eom_equalizer.v", root.parent / "red_pitaya_eom_loop_fra/eom_loop_fra.v",
               root / "eom_ringdown.v"]
    tb = root / "tests/ringdown_tb.sv"
    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        shutil.copy(reference_rtl / "eom_sine_q13.mem", work)
        if shutil.which("iverilog") and shutil.which("vvp"):
            commands = [["iverilog", "-g2012", "-I", equalizer, "-s", "ringdown_tb", "-o", "sim", *sources, tb],
                        ["vvp", "sim"]]
        else:
            vivado_bin = Path(os.environ.get("VIVADO_BIN", ""))
            xvlog = shutil.which("xvlog") or shutil.which(str(vivado_bin / "xvlog"))
            if not xvlog:
                raise SystemExit("Install Icarus Verilog or set VIVADO_BIN to the Vivado bin directory.")
            bin_dir = Path(xvlog).parent
            commands = [[bin_dir / "xvlog", "--sv", "-i", equalizer, *sources, tb],
                        [bin_dir / "xelab", "ringdown_tb", "-s", "sim"],
                        [bin_dir / "xsim", "sim", "-runall"]]
        for command in commands:
            result = subprocess.run(command, cwd=work, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            if result.returncode:
                raise SystemExit(result.stdout)
        if "PASS:" not in result.stdout or "Fatal:" in result.stdout:
            raise SystemExit(result.stdout)
        print(next(line for line in result.stdout.splitlines() if line.startswith("PASS:")))


if __name__ == "__main__":
    main()
