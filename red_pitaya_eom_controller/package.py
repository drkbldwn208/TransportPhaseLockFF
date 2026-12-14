"""Package the routed PYNQ overlay, its matched helper and the commissioning notebook."""
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parent
paths = ["README.md", "EOM_intermediate.ipynb", "eom_intermediate/__init__.py",
         "eom_intermediate/acquisition.py", "overlay/eom_controller.bit",
         "overlay/eom_controller.hwh", "overlay/build_info.txt",
         "overlay/timing_summary.rpt", "overlay/utilization.rpt",
         "validation/rtl_checks.json", "validation/rtl_bode.csv"]

if __name__ == "__main__":
    payload = {p: (root/p).read_bytes() for p in paths}
    manifest = "".join(f"{hashlib.sha256(data).hexdigest()}  {p}\n" for p, data in payload.items())
    path = root/"EOM_intermediate_FALC_125_14_v1_1_PYNQ.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        for p, data in payload.items():
            archive.writestr(p, data)
        archive.writestr("SHA256SUMS", manifest)
    print(path)
