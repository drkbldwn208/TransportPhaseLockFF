"""Run the core simulation with Icarus Verilog or Vivado XSim."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    core = root / "rtl/eom_fra_core.v"
    tb = root / "tests/eom_fra_core_tb.sv"
    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        shutil.copy(root / "rtl/eom_sine_q13.mem", work)
        if shutil.which("iverilog") and shutil.which("vvp"):
            commands = [["iverilog", "-g2012", "-s", "eom_fra_core_tb", "-o", "sim", core, tb],
                        ["vvp", "sim"]]
        else:
            vivado_bin = Path(os.environ.get("VIVADO_BIN", ""))
            xvlog = shutil.which("xvlog") or shutil.which(str(vivado_bin / "xvlog"))
            if not xvlog:
                raise SystemExit("Install Icarus Verilog or set VIVADO_BIN to the Vivado bin directory.")
            bin_dir = Path(xvlog).parent
            commands = [[bin_dir / "xvlog", "--sv", core, tb],
                        [bin_dir / "xelab", "eom_fra_core_tb", "-s", "sim"],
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
