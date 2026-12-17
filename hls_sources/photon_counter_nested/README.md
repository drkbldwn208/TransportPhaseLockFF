# Photon feedback for the transverse pump

The exported Vivado IP is `xilinx.com:hls:photon_counter_controller:2.0` in
`ip/`. It uses the existing 245.76 MHz fabric clock. The external Vitis
project for version 1.0 can stay in place.

The same output stream carries a **DAC amplitude** in mode 1 and a **signed
photodiode request correction** in modes 2 and 3. The RTL mux owns the shot
timer, trigger inputs, DMA6 ramp and final selection. Configure while idle.

| Mode | HLS behavior |
|---|---|
| 0 | Inactive. The photodiode loop receives its usual request. |
| 1 | Standalone photon PI drives the DAC. Existing gains and slew units apply. |
| 2 | Begin after the mux accepts the separate engagement trigger. |
| 3 | Begin after a complete count window strictly exceeds the engagement threshold. |

The mux supplies the latched GPIO17 channel 1 word as `shot_config`. Bits 1–0
are mode, bit 2 selects a sum of 16 nonoverlapping bins for mode 3 qualification,
bits 15–3 limit the absolute correction in PD request codes, and bits 31–16 set
the threshold in counts per qualification window. Bit 2 has no effect on the
regulation update rate.

The controller drains counts while inactive. Each new nested interval skips
the straddling bin. In threshold mode it also excludes the qualifying window
from the control law. The first complete regulation bin initializes the
previous error with zero correction. Configure a positive nominal request,
positive slew and nonzero target. A zero request or deasserted `shot_active`
resets the nested state. The mux must gate its output immediately on shot end
and allow the pipeline to drain between shots.

| AXI-Lite address | Meaning |
|---|---|
| `0x10` | Loop enable |
| `0x18` | Target counts per **single** bin |
| `0x20` | Signed Q10.18 Kp, output codes per count |
| `0x28` | Signed Q10.18 Ki, output codes per count per update |
| `0x30` | Maximum change in output codes per completed bin, 1–32767 |

Nested feedback uses `error = measured - target`. If higher pump power
increases the count rate, both gains should be negative. Recalibrate using
PD request units. The incremental update limits the signed change, blocks
motion farther into a PD DAC rail, then enforces both the correction limit
and the 0–32767 request range. The state retains 18 fractional bits.

## Verification and rebuild

After sourcing the Vivado and Vitis HLS 2024.1 settings, work from this
directory. For an RTL check of the supplied package, run

```sh
./run_stream.sh
```

The test drives AXI-Lite registers and checks accepted data and valid timing
for one-cycle pulses at a 1,230-clock bin interval, sustained back-to-back
bins and signed corrections. The count source emits one-cycle pulses without
retry, so the mux must hold output ready high. The supplied package accepted
all 309 test bins with a nine-clock delay from input to output handshake.

To rebuild the IP and repeat that check, run

```sh
vitis_hls -f run_hls.tcl
./run_stream.sh
```

The script runs C simulation, synthesizes the IP, checks for one-cycle
initiation interval and extracts the new package into `ip/`. The build and
reports remain outside the IP search path in
`../../build/photon_counter_nested/hls/solution1/`. Refresh the IP catalog
after re-exporting. Vitis estimates 2.938 ns, 6 DSPs, 2,733 flip-flops and
3,507 LUTs for this revision. Check routed timing in the full design.
