# Aether · RISC-V system-on-chip

A SystemVerilog project exploring how a RISC-V processor fetches, decodes and eventually executes instructions. The current work focuses on the front end. The long-term target is a four-wide out-of-order core.

[Interactive fetch example](https://aashrithattelli27.github.io/#project/aether) · [Simulation workflow](.github/workflows/ci.yml)

## Implementation status

| Block | What to inspect | Verification |
| --- | --- | --- |
| [Fetch](rtl/cpu/fetch/fetch.sv) | The program counter prioritizes reset, flush, branch redirect, stall and sequential execution in that order. | [One cocotb test](tb/cpu/fetch/test-fetch.py) checks eight scenarios, including simultaneous control signals. |
| [RV64IM decode](https://github.com/AashrithAttelli27/aether-soc-project/blob/59908e5f3f68c839dec376bad1c2d6d0cd3910c8/rtl/cpu/decode/decode.sv) | The combinational decoder extracts immediates and routes arithmetic, load/store and branch operations. | [Nine directed test groups](https://github.com/AashrithAttelli27/aether-soc-project/blob/59908e5f3f68c839dec376bad1c2d6d0cd3910c8/tb/cpu/decode/test-decode.py) cover formats, register zero, shifts, extension routing and illegal encodings. |
| [AXI4 interface](rtl/interconnect/axi4/axi4-interface.sv) | Signal definitions and master/slave modports. | The interface is defined. A connected interconnect still needs integration testing. |

Fetch and AXI4 are on the default branch. The decode links point to the tested revision of the feature branch. Register renaming, out-of-order execution, coherent caches, accelerator integration and FPGA bring-up are planned.

## Reproduce the local checks

With Git, Make, a C++ compiler, Verilator 5.048 and cocotb 2.0.1 available, run the following in a fresh checkout. The pinned revision includes both fetch and decode.

```sh
git clone https://github.com/AashrithAttelli27/aether-soc-project.git
cd aether-soc-project
git switch --detach 59908e5f3f68c839dec376bad1c2d6d0cd3910c8
make lint
make -B sim
```

The local run at that revision passed one fetch test and nine decode tests. The lint target checks the RTL modules and skips the standalone interface. These are block-level checks. Executing a program on an integrated core is a future milestone.

## Design example

Suppose the front end stalls while a branch redirects the program counter. Holding the old address would discard the redirect. The fetch logic selects the branch target first. A simultaneous flush takes precedence over both. The final three fetch scenarios check those competing inputs.
