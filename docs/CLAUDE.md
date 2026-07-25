# custom-soc-project — Master Specification

> **Instructions for Claude (Code / Chat / Cowork):**
> This is the canonical project spec — read it fully before responding.
> Every architectural decision here is **LOCKED**. Do not propose alternatives unless explicitly asked.
> **Role:** advisor and reviewer only. Aashrith writes every line of RTL, testbench, and software.
> Never generate production code unprompted. Explain concepts, review work, answer questions.
> When asked about a build step, confirm the concept is understood *before* any implementation discussion.

---

## Current State

- **Phase:** Week 2 — Phase 2 (CPU Core), Step 6 (Fetch) **complete**; Step 7 (Decode) next
- **Decisions:** All locked (14 top-level + sub-decisions 7b, 7c, 8e — see *Locked Design Decisions*)
- **Summer target:** Steps 1–42 (OoO CPU + AI accelerator + FPGA bring-up + first Tiny Tapeout candidate); **holding to original plan/timeline as of this update**
- **FPGA decision:** deliberately deferred; do not raise board/BRAM questions again until Step 40 or explicitly asked

### Done — Phase 1 (Steps 1–4), CI green
- [x] Step 1 — GitHub repo (https://github.com/AashrithAttelli27/custom-soc-project, public), full folder structure, `.gitignore`, `README.md`, `docs/CLAUDE.md`
- [x] Step 2 — `rtl/cpu/fetch/counter.sv` lints clean (`verilator --lint-only -Wall`, 0 warnings)
- [x] Step 3 — `tb/cpu/fetch/test-counter.py` (cocotb) passes
- [x] Step 4 — project `Makefile` (`lint`/`sim`/`clean`) + `.github/workflows/ci.yml`; CI green
  - Verilator must be built from source in CI (apt-get version 5.020 too old for cocotb; need 5.036+, using 5.048 to match local)
  - `TOPLEVEL_LANG = verilog` in cocotb Makefiles even for `.sv` sources (cocotb quirk, not a bug)
- [x] Counter/test-counter treated as throwaway toolchain-proof artifacts, not real fetch logic (counter.sv may still be sitting in `rtl/cpu/fetch/` alongside the real `fetch.sv` — harmless, can be deleted anytime)

### Done — Step 5: AXI4 interface definition
- [x] `rtl/interconnect/axi4/axi4-interface.sv` — full 28-signal AXI4 interface (`axi4_if`), all 5 channels (AW/W/B/AR/R), parameterized (`DATA_WIDTH=128`, `ADDR_WIDTH=32`, `ID_WIDTH=4`)
- [x] `master` and `slave` modports, both hand-derived signal-by-signal (VALID/content travels with sender, READY always travels back to sender)
- [x] Lints clean under `make lint`
- **Known naming tradeoff (accepted, not a bug):** kebab-case filenames (Decision 13) can never exactly match SV identifiers (no hyphens allowed in identifiers) for any multi-word name. Verilator's `DECLFILENAME` warning is suppressed project-wide via `-Wno-DECLFILENAME` in the root `Makefile`'s `lint` target. Actual filename is `axi4-interface.sv` (module/interface name `axi4_if`) — filename and identifier will not match going forward; this is expected.

### Done — Step 6: Fetch stage (RTL + testbench, sim passing)
- [x] `rtl/cpu/fetch/fetch.sv` — RTL complete, lints clean
  - Ports: `clk`, `rst`, `flush_valid`/`flush_target`, `branch_redirect_valid`/`branch_redirect_target`, `stall`, `pc` (output)
  - Parameters: `ADDR_WIDTH` (default 32, matches AXI4 interface's `ADDR_WIDTH`), `RESET_VECTOR` (default `'0` — FPGA case; sim testbench should instantiate with `RESET_VECTOR = 32'h8000_0000` per Decision 12a's reset-vector split)
  - Priority chain (highest to lowest): **reset → flush → branch redirect → stall → PC+4 default**. Reasoning locked in: flush and branch redirect both abandon the current path entirely, so neither needs to wait on a pending memory response (stall only matters when *continuing* on the current path — i.e., it only meaningfully applies below both redirect types)
  - PC and both redirect-target signals are `ADDR_WIDTH` bits, **not** 64 — this is address width (governed by Decision 12a's memory map, `0xFFFF_FFFF` ceiling), independent of XLEN/RV64 (register/data width). This distinction was a real point of confusion during the session and is worth re-confirming Aashrith retains it in the next session, not re-deriving from scratch — a quick check-in question ("why is PC 32 bits, not 64?") is enough to confirm before moving on, rather than a full re-derivation.
  - No memory/ICache exists yet — fetch's `stall` input is a placeholder port for now; real driving logic arrives at Step 19
- [x] `tb/cpu/fetch/test-fetch.py` — cocotb testbench, **all 8 cases pass**:
  1. reset → PC = RESET_VECTOR
  2. flush alone → PC = flush_target
  3. branch redirect alone → PC = branch_redirect_target
  4. stall alone → PC holds
  5. nothing asserted → PC += 4
  6. flush + branch_redirect → flush wins
  7. flush + stall → flush wins (stall can't block a redirect)
  8. branch_redirect + stall → branch redirect wins
- [x] Linted together with `axi4-interface.sv` — root `Makefile` now auto-discovers all RTL, so this is structural rather than a one-off check
- **Testbench structure:** `step(dut)` helper (edge + 1 ns settle) and `idle(dut)` helper (deassert all control inputs). Expected values compared against Python constants, not read back from DUT input ports. Failure messages print hex.
- **Key testbench discipline (derived this session, applies to every future TB):** drive inputs → `await RisingEdge` → short `Timer` → read/assert → drive next inputs. `RisingEdge` resumes in the *active* region, before NBA updates land, so a read immediately after it returns the **stale** pre-edge value; the `Timer(1, units="ns")` nudge steps past the NBA settle. `ReadOnly()` is the alternative but forbids driving, which is awkward mid-test.
- **False-green pattern to watch for:** a priority test is meaningless if PC already holds the expected value going in. Between priority cases, deassert everything and take a cycle so PC moves to `target + 4` — then a wrong-priority bug produces a different value and actually fails.

### Build system changes (this session)
- Root `Makefile` now discovers rather than hardcodes:
  - `RTL_SOURCES = $(shell find rtl -name '*.sv')` for `lint`
  - `TB_DIRS = $(dir $(shell find tb -name Makefile))` for `sim` and `clean`, looped with `|| exit 1` so a failing TB stops the run (without it, CI can go green on a broken block)
  - Rationale: wildcards fail *noisily* on files you didn't mean to include; explicit lists fail *silently* on files you forgot to add. For a CI gate, noisy-and-wrong beats quiet-and-incomplete.
- `.PHONY: lint sim clean` **required** — `sim` collided with the existing `sim/` directory (Decision 13 structure) and Make reported "up to date" without running the recipe.
- `tb/cpu/fetch/Makefile` updated off the Step 3 counter: `VERILOG_SOURCES`/`TOPLEVEL`/`MODULE` now point at fetch; `$(PWD)` → `$(CURDIR)` (`$(PWD)` is inherited from the shell and isn't reliably updated by `make -C`).
- Parameter plumbing, single source of truth:
  ```make
  RESET_VECTOR ?= 0x80000000
  COMPILE_ARGS += -GRESET_VECTOR=$(RESET_VECTOR)
  export RESET_VECTOR
  ```
  Must sit **above** the cocotb `include`. Python side reads `int(os.environ["RESET_VECTOR"], 0)` — one definition, two consumers, no drift. Override the FPGA case with `make sim RESET_VECTOR=0x0`.

### Next action
**Step 7 — Decode.** RV64IMAC opcode/control, purely combinational. Test exhaustively before rename (Step 10) depends on it.

### Open item
- `rtl/cpu/fetch/counter.sv` (Step 2 throwaway) is now being linted automatically by the RTL wildcard. Decide whether to delete it or keep it.

### Refresher pattern (apply automatically at conversation start after a gap)
Aashrith is refreshing both SystemVerilog and Python throughout — treat prior exposure as fragile, not absent. Re-derive from first principles (plain Verilog/EE316 knowledge for SV; nothing assumed for Python) rather than assuming retention of previously-explained constructs, even ones covered earlier this same project. Don't re-explain unprompted mid-flow — wait for signals of uncertainty like this one.

### Working style note
Aashrith wants to derive answers himself with guided questioning, not be told the answer outright — including for reasoning steps (e.g. signal direction, bit widths), not just code. When a wrong guess is made, explain why it's wrong via first-principles questions before giving the correct answer.

---

## Project Identity

- **Name:** custom-soc-project
- **Team:** Aashrith + 1 collaborator — rising junior ECE, UT Austin
- **Goal:** Modular custom SoC built from scratch as a long-term portfolio project
- **Target companies:** NVIDIA, AMD, Intel, Qualcomm, Google, Apple, Broadcom, Samsung, Micron, Amazon
- **Target roles:** CPU/GPU architecture, cache controllers, memory systems, AI accelerators/TPUs, SRAM/cache design, clock distribution, SerDes, DSP, PLLs, PCIe, Ethernet MAC
- **Approach:** Human-led design, one decision at a time, full reasoning understood. Claude explains and reviews — it does **not** generate code.

---

## Decision Summary (Quick Reference)

| # | Topic | Choice |
|---|-------|--------|
| 1 | ISA | RV64IMAC; custom0–custom3 reserved |
| 2 | Microarchitecture | R10K OoO — ROB, RS, free list, map table, arch map table, CDB |
| 3 | Issue width | 4-wide, parameterized (`ISSUE_WIDTH = 4`) |
| 4 | ROB + RF size | 128-entry ROB; 128 physical registers (96 rename + 32 arch) |
| 5 | Branch predictor | TAGE (8 tables, geometric history); gshare placeholder first |
| 6 | Interconnect | AXI4 crossbar; `AXI_DATA_WIDTH` 128 (FPGA) / 256 (silicon) |
| 7 / 7b / 7c | Caches | L1 I/D 32KB 8-way, L2 256KB, LLC ~1MB; exclusive; MESI snooping; BRAM budget |
| 8 / 8e | AI accelerator | 8×8 systolic, weight-stationary, INT8, scratchpad; hybrid custom0 + DMA + IRQ interface |
| 9 | GPU (post-summer) | SIMT, 32-thread warps, parameterized multi-SM (`NUM_SMS` 1→4), GPU L2 → shared LLC |
| 10 | Peripherals | UART, Timer, PLIC, GPIO, SPI (all AXI4 slaves) |
| 11 | Software stack | v1a reset stub → v1b M-mode traps → v2 SBI; thin C drivers; `aether_gemm()` API |
| 12 | Memory controller | DRAM @ `0x8000_0000`; ~200-line MIG wrapper; graduated boot ROM |
| 13 | Repo + standards | kebab-case, GitHub Flow, Verilator CI per PR |
| 14 | Implementation order | 42 steps (summer), 73 total (full roadmap) |

---

## Summer Deliverable (v1 — 8 Weeks)

Working OoO RV64 CPU + AI accelerator connected via AXI4, verified in Verilator, synthesized to FPGA.

FPGA is **not** needed to start — Verilator covers ~90% of development. Buy/borrow an FPGA around week 6–7.

| Weeks | Work |
|-------|------|
| 1–2 | SV env, Verilator, AXI4 interface skeleton, cocotb framework |
| 2–4 | OoO CPU: fetch, decode, R10K rename, ROB, RS, all FUs, in-order commit |
| 4–5 | Memory: non-blocking L1 I/D, MSHRs, store queue, L2, LLC |
| 5–6 | Branch predictor (gshare → TAGE), prefetcher, full pipeline integration |
| 6–7 | AI accelerator: 8×8 systolic array, custom0 interface, DMA engine |
| 7–8 | Full verification suite, FPGA synthesis, first Tiny Tapeout candidate |

---

## Long-Term SoC Architecture

### Unified Memory (Apple Silicon style)
CPU, GPU, and AI accelerator share one physical memory pool. No discrete per-unit memory.

```
  [CPU Core]    [GPU Shader Array]    [AI Accelerator]
      |                |                     |
   L1/L2           GPU L1/L2             Scratchpad
      |                |                     |
      +----------------+---------------------+
                       |
           [Unified Interconnect (AXI4 Crossbar)]
                       |
           [Shared Last-Level Cache (LLC)]
                       |
              [Memory Controller]  →  [Unified DRAM]
```

### Interconnect Roadmap

| Phase | Protocol | Notes |
|-------|----------|-------|
| v1 (summer) | AXI4 crossbar | Industry standard; any master → any slave |
| v2 | Ring | Fixed latency, better scaling |
| v3 | Mesh NoC | Many-core, NVIDIA/Intel style |

---

## IP Block Roadmap

| IP Block | Domain | Priority |
|----------|--------|----------|
| RV64 OoO CPU | Custom CPUs, pipelines | Summer core |
| L1/L2/LLC + controller | SRAM/cache, memory systems | Summer core |
| AXI4 crossbar | Bus design | Summer core |
| Systolic AI accelerator | TPUs, AI accelerators | Summer stretch |
| SIMT GPU | GPU architecture | Post-summer v1 |
| Ethernet MAC | Networking | Post-summer v1 |
| DSP (FFT/FIR) | DSP, baseband | Post-summer v2 |
| PLL (ring oscillator) | PLLs, mixed-signal | Post-summer v2 |
| Clock distribution | Clocking, gating | Post-summer v2 |
| PCIe controller | PCIe | Long-term |
| SerDes PHY | High-speed SerDes | Long-term |
| RF digital baseband | RF/wireless | Long-term |

---

## Locked Design Decisions

### Decision 1 — ISA
**RV64IMAC.** Integer (I), Mul/Div (M), Atomics (A), Compressed (C). FP (F/D) deferred to post-summer. custom0–custom3 reserved for accelerator instructions.
**Why:** Open standard, no licensing, mature toolchain (GCC/LLVM/Spike); custom opcode space is essential for the accelerator interface.

---

### Decision 2 — Microarchitecture
**R10K-style out-of-order superscalar.** Explicit register renaming; ROB for in-order commit + precise exceptions; RS for OoO issue; free list + map table + arch map table; CDB for result broadcast.
**Why:** Industry-standard OoO model. Validated by EECS470 (Michigan): 4 students built a 3-wide RV32IM OoO in 6 weeks, no AI tools.

---

### Decision 3 — Issue Width
**4-wide superscalar, fully parameterized.**
```systemverilog
parameter int ISSUE_WIDTH = 4;
```
Wider than the EECS470 3-wide reference; tunable down to 2 or 1 for debugging without architectural change.
**Why:** Demonstrates superscalar scaling; parameterization is industry best practice.

---

### Decision 4 — ROB + Physical Register File
**128-entry ROB; 128 physical registers (96 rename + 32 arch).**

| Structure | Size | Rationale |
|-----------|------|-----------|
| ROB | 128 | Long AI/DMA latency chains — keep CPU busy while waiting |
| Physical RF | 128 | 32 arch + 96 rename; sustains up to 128 in-flight instructions |
| Free list | 96 | Available rename tags |
| Map table | 32 | Speculative rename mappings |
| Arch map table | 32 | Committed state; restored on mispredict |

*Note: 96 rename tags < 128 ROB entries is intentional — not every in-flight instruction writes a register (stores, branches).*

---

### Decision 5 — Branch Predictor
**Full TAGE (Seznec 2006), built in stages.**

| Phase | Predictor | Notes |
|-------|-----------|-------|
| placeholder | gshare (2-bit counters) | Correct baseline, fast to build |
| v1 final | TAGE, 8 tables | Geometric history lengths |
| long-term | TAGE-SC-L | + Statistical Corrector + Loop predictor |

History lengths grow geometrically (e.g., 5/10/20/40/80/160/320/640). Each table entry: tag + 3-bit counter + useful bit.
**Why:** TAGE is production-grade (AMD/Intel/ARM). Learning the full predictor is the goal.

---

### Decision 6 — Interconnect
**AXI4 crossbar, parameterized data width.**
```systemverilog
parameter int AXI_DATA_WIDTH = 128;  // FPGA
// parameter int AXI_DATA_WIDTH = 256; // silicon — one-line change
```
5 channels (AW/W/B/AR/R), VALID/READY per channel, burst support.
128-bit on FPGA (Nexys Video MIG user interface is 128-bit; 256-bit would add a width-conversion bottleneck). 256-bit for silicon.
**Why:** Industry standard; any master → any slave; scales to add GPU/cores without a bus redesign.

---

### Decision 7 — Cache Hierarchy
**3-level exclusive hierarchy.** Line size **64 B** (everywhere, all levels).

| Level | Size | Assoc | Sets | Notes |
|-------|------|-------|------|-------|
| L1 I | 32KB | 8-way | 64 (2⁶) | Per-core, private |
| L1 D | 32KB | 8-way | 64 (2⁶) | Per-core, private, non-blocking |
| L2 | 256KB | 8-way | 512 (2⁹) | Per-core, private |
| LLC | ~1MB | **8-way** | 2048 (2¹¹) | Shared across all agents |

- **Associativity:** Fixed to 8-way for power-of-2 sets (32KB / (8 × 64B) = 64). 6-way would give 85.3 sets (needs modulo indexing); Apple uses 192KB to make 6-way clean. 8-way also reduces conflict misses vs 6-way. **LLC associativity is the one cache parameter still open (8-way assumed; 16-way TBD at implementation — does not change the ~1MB BRAM figure).**
- **Inclusion:** Exclusive — L1 evict → L2, L2 evict → LLC. Maximizes effective capacity.
- **Write policy:** Write-back, write-allocate.
- **MSHRs:** Non-blocking caches, multiple outstanding misses.

---

### Decision 7b — Cache Coherency
**MESI snooping (v1) → directory-based (v2).**

| State | Meaning |
|-------|---------|
| M | Dirty, exclusive; write back on eviction |
| E | Clean, exclusive |
| S | Clean, possibly shared |
| I | Invalid / stale |

Reservation sets support A-extension atomics (LR/SC). v2 moves to directory-based coherency when scaling past ~4 cores.

---

### Decision 7c — BRAM Budget (Nexys Video, XC7A200T)
**Total BRAM: ~1,642 KB** (13,140 Kb).

| Structure | BRAM |
|-----------|------|
| L1 ICache (32KB) | 32 |
| L1 DCache (32KB) | 32 |
| L2 (256KB) | 256 |
| LLC (~1MB) | 1,024 |
| CPU structures (ROB/RS/RF/…) | ~75 |
| AI accelerator scratchpad | **TBD — carved from headroom** |
| **Subtotal (CPU + caches + accel)** | **~1,419 + scratchpad** |
| **Headroom before GPU/scratchpad** | **~223** |

**Caveats (locked numbers kept; read before FPGA synthesis):**
1. Sizes above count *data array* only. Tag arrays, valid/dirty/MESI state, and LRU bits add real BRAM (an 8-way 32KB cache has ~512 tags). Treat the headroom as optimistic; confirm against the Vivado utilization report at Step 40.
2. The **AI accelerator scratchpad** (Decision 8) consumes BRAM and is in the summer build — size it explicitly during Step 32 and subtract from headroom.
3. **GPU is post-summer and is NOT budgeted here.** A 4-SM GPU needs ≥64 KB of register file alone (Decision 9), plus GPU L1, shared memory, and GPU-private L2 — almost certainly exceeding remaining headroom on this board. The GPU targets a larger FPGA; its BRAM budget is owned by the GPU phase, not this table.

---

### Decision 8 — AI Accelerator
**Systolic array, weight-stationary.**

| Parameter | v1 | Future |
|-----------|----|--------|
| Array | 8×8 PEs | 32×32 on larger FPGA |
| Data type | INT8 | INT4 → FP16 → BF16 |
| Scratchpad | On-chip SRAM (BRAM) | Feeds array without hitting DRAM each cycle |
| Op | GEMM | Convolution, attention (roadmap) |

Each PE is a MAC. Weights load once; activations stream through. Output → scratchpad → DMA to memory.

---

### Decision 8e — CPU ↔ Accelerator Interface
**Hybrid: custom0 instruction (config/trigger) + DMA (data) + interrupt (completion).**
```
CPU                          Accelerator
 |-- custom0 (configure) ----> | dims, data addr, op type
 |-- custom0 (trigger) ------> | start GEMM
 |   CPU continues             |
 |        DMA engine <-------> | streams weights + activations
 |<-- interrupt -------------- | done, result in scratchpad
```
CPU enqueues and continues — conceptually like CUDA's command queue, but fixed-function.
**Why hybrid:** MMIO config is too slow; pure DMA lacks a low-latency trigger. custom0 + DMA mirrors TPU / Apple Neural Engine designs.

---

### Decision 9 — GPU Architecture (Post-Summer)
**SIMT, parameterized multi-SM, GPU-private L2 → shared LLC.**
```systemverilog
parameter int NUM_SMS      = 1;   // designed to scale to 4
parameter int WARP_SIZE    = 32;  // NVIDIA parity
parameter int WARPS_PER_SM = 4;   // latency hiding
parameter int SHADER_CORES = 8;   // ALUs per SM
```
**Per SM:** warp scheduler (switches warps on memory stall), register file (32 threads × 4 warps × 32 regs × 4 B = **16 KB/SM**), shader cores (ALU/SFU/LSU), SM-local shared memory / L1.

**Shared once across SMs:** thread-block scheduler, GPU-private L2 (internal crossbar), per-SM coalescing unit.

**Memory path:** `GPU SMs → GPU L2 → AXI4 crossbar → shared LLC → controller`. GPU-private L2 keeps the GPU's streaming pattern from thrashing CPU data in the LLC. CPU and GPU share only LLC + controller.

**Scaling:** design for N SMs, instantiate 1. Adding SM #2 = `NUM_SMS = 2`; scheduler and L2 crossbar handle distribution.

**Coalescing note:** a 32-thread warp × 4 B = 128 B = **two** 64-B SoC cache lines (Decision 7). Either accept 2-line coalescing or give the GPU a 128-B line — decide in the GPU phase. *("Perfect single-line coalescing" only holds if GPU lines are 128 B; the rest of the SoC stays 64 B.)*

**Why:** SIMT/32-thread warps is the model behind CUDA/ROCm/Metal. Warp scheduling, divergence, and coalescing are interview-grade even with 1 SM; v2 GPU is additive, not a redesign.

---

### Decision 10 — Peripherals
**UART + Timer + PLIC + GPIO + SPI** — all memory-mapped AXI4 slaves.

| Peripheral | Purpose | Notes |
|------------|---------|-------|
| UART | `printf` debug console | Mandatory for debugging |
| Timer | Benchmarks, timeouts | RISC-V mtime/mtimecmp |
| PLIC | Interrupt controller | Routes timer/DMA/accel IRQs; RISC-V standard |
| GPIO | LEDs/buttons/switches | Status during debug |
| SPI | SD-card program load | Master-mode only (v1) |

Address map: see Decision 12a (single source of truth). Post-v1: Ethernet MAC, I2C, PCIe.

---

### Decision 11 — Software Stack
Three layers, each built incrementally.

**Layer 1 — Boot/runtime (graduated):**

| Phase | Runs | Size |
|-------|------|------|
| v1a | Asm reset stub → `main()` | ~20 lines asm |
| v1b | M-mode trap handler (timer, accel IRQs) | ~100 lines C |
| v2 | SBI-style firmware (M-mode) + app in S-mode | Pre-Linux |

Reset stub: set SP, zero BSS, jump to C `main()`. (Application entry point is `0x8000_0000`; for the **hardware reset vector** see Decision 12a — it differs between sim and FPGA.)

**Layer 2 — Peripheral drivers:** thin C, one file each (`uart.c`, `timer.c`, `gpio.c`, `spi.c`, `plic.c`), ~50–100 lines, MMIO register macros. Representative:
```c
#define UART_BASE    0x10000000
#define UART_TX      (*(volatile uint32_t*)(UART_BASE + 0x00))
#define UART_STATUS  (*(volatile uint32_t*)(UART_BASE + 0x04))
void uart_putc(char c) { while (!(UART_STATUS & 0x1)); UART_TX = c; }
```
These drivers are also the primary HW verification artifacts — if the driver works, the RTL is correct.

**Layer 3 — Accelerator API** (`sw/accel-api/aether-accel.h`):
```c
void aether_gemm(int8_t* A, int8_t* B, int8_t* C, int M, int N, int K);
void aether_conv2d(int8_t* in, int8_t* w, int8_t* out,
                   int H, int W, int C_in, int C_out, int ksize);
```
Each call: configure via custom0 → set up DMA → wait on interrupt → return. **`aether_conv2d` is software-side im2col → GEMM** (the hardware does GEMM only in v1 per Decision 8); native conv hardware is roadmap. This is the demo-able, interview-ready inference API.

---

### Decision 12 — Memory Controller

**12a — Address map (single source of truth):**
```
0x0000_0000 - 0x0000_3FFF   Boot ROM (4KB on-chip BRAM)
0x0C00_0000 - 0x0FFF_FFFF   PLIC (RISC-V standard base)
0x1000_0000 - 0x1000_0FFF   UART
0x1000_1000 - 0x1000_1FFF   Timer (mtime / mtimecmp)
0x1000_2000 - 0x1000_2FFF   GPIO
0x1000_3000 - 0x1000_3FFF   SPI
0x8000_0000 - 0xFFFF_FFFF   DRAM (Nexys Video: 512 MiB DDR3 populated here)
```

**Reset vector — depends on target (resolves the boot-ROM tension):**
| Target | CPU reset vector | Why |
|--------|------------------|-----|
| Verilator sim | `0x8000_0000` | Simulator pre-loads the ELF into the DRAM model — jump straight in |
| FPGA | `0x0000_0000` (boot ROM) | DRAM isn't initialized at power-on; boot ROM must run first |

In both cases the **application entry point** is `0x8000_0000` (RISC-V Linux convention; map stays valid when an OS is added). Make the reset vector a parameter.

**12b — MIG wrapper:** Nexys Video DDR3 MIG exposes a **128-bit AXI4 slave**. Thin wrapper (~200 lines SV): AXI4 ID remapping (MIG has limited ID width), outstanding-request queue, optional ECC reporting. **FPGA-only** — simulation uses a behavioral DRAM model instead (see 12c), so the MIG wrapper itself is built late (Step 35), not early.

**12c — Boot/memory model (graduated):**
| Phase | Mechanism |
|-------|-----------|
| Sim | Behavioral DRAM model loads the ELF directly; CPU jumps to `0x8000_0000`. *This model is the "memory stub" the CPU testbench uses from the LSU (Step 16) onward, until real caches replace it at Step 23.* |
| FPGA | 4KB boot ROM @ `0x0000_0000` initializes MIG, loads the app from SD via SPI, jumps to `0x8000_0000` |

---

### Decision 13 — Repository Structure & Standards

**Philosophy:** human-led throughout. Claude advises/reviews; it does **not** write RTL, testbenches, or software. Aashrith writes every line.

**Naming (strict):** kebab-case for all files/dirs; letters/numbers/hyphens only (underscores allowed *inside* SV/C identifiers, never in filenames); no spaces. Extensions: `.sv`, `.py`, `.xdc`, `.md`. Test files under `tb/`, prefixed `tb-` (SV) or `test-` (Python).

**Known collision — kebab-case vs. Python identifiers (recorded Step 6, decision deferred):** cocotb's `MODULE = test-fetch` works because cocotb resolves it via `importlib` string lookup, not a Python `import` statement. But a hyphenated name is **not a valid Python identifier**, so the moment a shared testbench helper module is wanted, `import test-utils` is a syntax error — not a lookup failure. Two options when that day comes (likely Step 7+, once a second testbench exists): use `importlib.import_module("test-utils")` at each call site, or carve an underscore exception for Python helper modules only. Same class of problem as the SV `DECLFILENAME` tradeoff above.

**Structure:**
```
custom-soc-project/
├── .github/{workflows,ISSUE_TEMPLATE,PULL_REQUEST_TEMPLATE.md}
├── docs/{decisions(ADRs),diagrams,CLAUDE.md}
├── rtl/
│   ├── cpu/{fetch,decode,rename,issue,execute,commit,top}
│   ├── cache/{l1-icache,l1-dcache,l2-cache,llc}
│   ├── interconnect/axi4
│   ├── accelerator/systolic-array
│   ├── gpu/                      # post-summer
│   ├── peripherals/{uart,timer,gpio,spi,plic}
│   ├── memory/{mem-controller,boot-rom}
│   └── soc-top.sv
├── tb/{cpu/*,cache/*,interconnect,accelerator,peripherals,system}
├── sim/{verilator,modelsim}
├── sw/{boot,drivers,accel-api,tests}
├── fpga/{constraints,vivado(gitignored)}
├── tapeout/sky130
├── scripts/{lint.sh,run-sim.sh,synth.sh}
└── .gitignore, README.md, CONTRIBUTING.md, LICENSE
```
Representative leaf files: `rtl/cpu/rename/{rename-stage,free-list,map-table}.sv`; `rtl/cache/l1-dcache/{l1-dcache,store-queue,mshr}.sv`; `rtl/accelerator/systolic-array/{systolic-array,pe,dma-engine,accel-top}.sv`; `sw/accel-api/{aether-accel.h,aether-gemm.c}`.

**SV module header (every `.sv`):**
```systemverilog
// ================================================================
// Module  : <module-name>      Project : custom-soc-project
// Author  : <name>             Date    : YYYY-MM-DD
// Description : <1–2 sentences>
// Dependencies: <modules this instantiates>
// ================================================================
```

**Branching — GitHub Flow:** `main` is always working and sim-passing. One feature branch per IP block (`feature/cpu-fetch`, …); PR → peer review → merge. No direct commits to `main`.

**Commits:** `<block>: <imperative>` — e.g. `cpu/fetch: add PC register and next-PC mux`, `cache/l1-icache: implement MSHR for non-blocking misses`.

**`.gitignore` (key):** `vivado/ *.jou *.log`, `sim/verilator/obj_dir/ *.vcd *.fst`, `__pycache__/ *.pyc`, `.DS_Store Thumbs.db`.

**CI (every PR):** (1) Verilator `--lint-only` on all `.sv`; (2) cocotb sim for modified blocks; (3) pass/fail summary on the PR.

**GitHub topics:** `risc-v system-on-chip systemverilog computer-architecture fpga out-of-order ai-accelerator cache axi4 verilator`.

---

### Decision 14 — Implementation Order

**Principle:** Aashrith writes every line. Claude explains/reviews/advises. No step is done until its testbench passes *and* every design choice behind it is understood.

#### Phase 1 — Infrastructure (Week 1)
| Step | Task | Why this order |
|------|------|----------------|
| 1 | Repo, branching, README, .gitignore, CONTRIBUTING | Everything depends on the repo |
| 2 | Verilator `--lint-only` on a hello-world SV module | Prove toolchain before real RTL |
| 3 | cocotb trivial testbench (toggle a counter) | Prove sim env end-to-end |
| 4 | Makefile (`lint`/`sim`/`clean`) + GitHub Actions CI | CI from day 1 — bad code can't reach main |
| 5 | AXI4 SV interface (signal bundle, zero logic) | Every bus module needs this "plug shape" first |

#### Phase 2 — CPU Core (Weeks 2–4)
*Each stage gets its own cocotb testbench. The behavioral DRAM model (Decision 12c) serves as the memory stub from Step 16 on.*
| Step | Task | Why this order |
|------|------|----------------|
| 6 | Fetch — PC reg, PC+4, stall/flush | First in pipeline |
| 7 | Decode — RV64IMAC opcode/control (combinational) | Test exhaustively before rename |
| 8 | Free list — circular buffer of free phys tags | Rename depends on it; build standalone |
| 9 | Map table + arch map table | Rename depends on it; standalone first |
| 10 | Rename — decode → free list/map → dispatch | Integrates 8–9; test RAW/WAW/WAR removal |
| 11 | ROB — alloc at dispatch, in-order commit at head | Core of precise state |
| 12 | Reservation station — wakeup (CDB tag match) + select (oldest ready) | Depends on ROB tags; CDB inputs driven manually in isolation (real CDB at Step 17) |
| 13 | ALU — all RV64I ops (combinational) | Test each opcode vs Python golden |
| 14 | Multiply unit — MUL/MULH/DIV/REM (multi-cycle) | Test vs Python `//` `%` |
| 15 | Branch unit — condition + target, all branch types | 6 conditions + JAL + JALR |
| 16 | Load/store unit + 8-entry store queue | Addr calc + load forwarding (uses memory stub) |
| 17 | CDB — result broadcast + arbitration | Wiring + priority; test simultaneous broadcast |
| 18 | Commit — in-order retire, arch map update, mispredict recovery | Hardest piece; test precise-exception restore |

#### Phase 3 — Memory System (Weeks 4–5)
| Step | Task | Why this order |
|------|------|----------------|
| 19 | L1 ICache — 32KB/8-way/64 sets, non-blocking + MSHRs | Read-only, simpler than DCache |
| 20 | L1 DCache — write-back/write-allocate, store-queue integ, MSHRs | Reuses MSHR pattern |
| 21 | L2 — 256KB exclusive (receives L1 evicts) | Test L1→L2 eviction |
| 22 | LLC — ~1MB shared, on AXI4 | Test full miss L1→L2→LLC→mem |
| 23 | Swap memory stub → real caches in CPU testbench | First full pipeline sim with real memory |

#### Phase 4 — Branch Predictor + Integration (Week 5)
| Step | Task | Why this order |
|------|------|----------------|
| 24 | gshare — 2-bit counters, global history | Placeholder; plug into fetch, measure |
| 25 | Prefetcher — sequential next-line | Cuts cold ICache miss latency |
| 26 | Full CPU integration — run real RV64 asm end-to-end | First true end-to-end CPU (caches in from Step 23) |
| 27 | TAGE — 8 tables, replace gshare | Verify accuracy gain on loop-heavy code |

#### Phase 5 — AI Accelerator (Weeks 6–7)
| Step | Task | Why this order |
|------|------|----------------|
| 28 | Single PE — 8-bit MAC | Verify arithmetic in isolation |
| 29 | 8×8 array — 64 PEs, weight-stationary | Test vs numpy GEMM |
| 30 | DMA engine — AXI4 master → scratchpad | Data movement first (tested vs stub slave) |
| 31 | custom0 decode — extend decode to recognize custom0 fields | Adds to Step 7 decode |
| 32 | Accel top — array + DMA + IRQ + control regs on AXI4; **size scratchpad BRAM here** | Full path: custom0 → DMA → array → IRQ |

#### Phase 6 — SoC Integration (Week 7)
| Step | Task | Why this order |
|------|------|----------------|
| 33 | AXI4 crossbar — route CPU+DMA masters ↔ caches/peripherals/controller | Built once all masters/slaves exist (pre-crossbar integ uses point-to-point AXI4) |
| 34 | Peripherals — UART/Timer/PLIC/GPIO/SPI (~100 lines each) | PLIC last (needs Timer to test IRQ routing) |
| 35 | Memory controller + MIG wrapper | Behavioral DDR3 for sim; real MIG for FPGA |
| 36 | `soc-top.sv` — wire CPU + accel + crossbar + peripherals + memory | Full-system end-to-end sim |

#### Phase 7 — Software + FPGA (Week 8)
| Step | Task | Why this order |
|------|------|----------------|
| 37 | `boot.S` + linker script @ `0x8000_0000` | Must run before any C |
| 38 | C drivers (uart/timer/gpio/spi/plic) | Also verify the peripheral RTL |
| 39 | Accel C API (`aether_gemm`, `aether_conv2d` via im2col) | High-level over custom0 + DMA |
| 40 | Vivado synthesis — fix timing, BRAM mapping, XDC; **check utilization vs Decision 7c** | FPGA reveals issues sim hides |
| 41 | FPGA bring-up — UART hello world, run GEMM | Final v1 proof |
| 42 | First Tiny Tapeout candidate (branch predictor or cache controller) | First silicon submission |

#### Post-Summer v1 — GPU
| Step | Task |
|------|------|
| 43 | GPU study — Stanford CS149 / CMU 15-418 |
| 44 | Single shader core — ALU + FP, 32-thread SIMD |
| 45 | Warp scheduler — 4 warps/SM, switch on stall |
| 46 | Register file — banked, 32×4×32 |
| 47 | SM top — shader cores + scheduler + RF + shared mem |
| 48 | GPU L1 (per SM) + GPU L2 (shared, GPU-private) |
| 49 | Thread-block scheduler |
| 50 | Coalescing unit — merge 32 addrs into aligned AXI4 reqs |
| 51 | GPU top (`NUM_SMS=1`) — SM + L1 + coalescing + AXI4 master |
| 52 | Connect to SoC (GPU → GPU L2 → shared LLC) |
| 53 | GPU driver + vector-add kernel (CUDA-style API) |
| 54 | Scale to `NUM_SMS=2` — verify block distribution |

#### Post-Summer v1 — Ethernet MAC
| Step | Task |
|------|------|
| 55 | Study IEEE 802.3 frame format |
| 56 | MAC TX — frame assembly, CRC gen, GMII/RGMII |
| 57 | MAC RX — parse, CRC check, error detect |
| 58 | DMA — descriptor-based TX/RX rings |
| 59 | Connect to SoC + C driver (send/recv) |
| 60 | Tiny Tapeout — MAC TX path |

#### Post-Summer v2 — DSP (FFT/FIR)
| Step | Task |
|------|------|
| 61 | FIR — pipelined MAC chain, configurable taps, fixed-point |
| 62 | FFT — radix-2 Cooley-Tukey, butterfly, twiddle ROM |
| 63 | Test vs scipy.signal golden |
| 64 | AXI4 + DMA + C API (`dsp_fft`, `dsp_fir`) |
| 65 | Tiny Tapeout — FIR filter |

#### Post-Summer v2 — PLL + Clock Distribution
| Step | Task |
|------|------|
| 66 | PLL fundamentals — VCO, phase detector, loop filter, divider |
| 67 | Ring-oscillator PLL in sky130 (Xschem + ngspice) |
| 68 | Clock distribution — H-tree, gating cells |
| 69 | Integrate PLL as SoC clock source |
| 70 | Tiny Tapeout — ring-oscillator PLL |

#### Long-Term — PCIe + SerDes + RF
| Step | Task |
|------|------|
| 71 | PCIe — TLP parsing, link training, AXI4 bridge |
| 72 | SerDes PHY — CDR, equalizer, 8b/10b |
| 73 | RF baseband — OFDM mod/demod, matched filter |

#### v2 SoC Upgrades (parallel, unnumbered)
- Coherency: MESI snooping → directory-based (past 4 cores)
- Interconnect: crossbar → ring → mesh NoC
- Multi-core: add CPU #2, verify coherency on shared data
- Boot: bare-metal → OpenSBI port
- OS: boot Linux (requires MMU + S-mode + SBI)

---

## Background & Learning Philosophy

**Core philosophy (this governs every Claude interaction):**
- **Human-led always.** Aashrith writes every line of RTL, testbench, and software. Claude explains, reviews, advises — never generates production code.
- **Learn as you do.** Concepts are introduced when needed, anchored to a real problem — not front-loaded.
- **Master the tools.** For each tool: what it is, why, and how to use it properly. No black boxes.
- **Replicable knowledge.** The goal is the ability to start a new project independently afterward.

### Starting Background
| Skill | Level | Relevance |
|-------|-------|-----------|
| C | Strong (OS, arch courses) | Drivers, bootloader, sw stack — transfers directly |
| C++ | Beginner | Verilator harness — simple usage only |
| Verilog | Intermediate (EE316, Prof. Orshansky: combinational/sequential, FSMs, datapath, ALU, regfiles, RTL, timing; Basys3 labs) | SV is a superset — all transfers |
| Python | Beginner | cocotb — async/await + basic scripting |
| Java | Some | Mostly irrelevant; shows adaptability |

### Verilog → SystemVerilog (reference)
| Old | Use | Note |
|-----|-----|------|
| `reg`/`wire` | `logic` | One type for everything |
| `always @(posedge clk)` | `always_ff` | Explicit flip-flop intent |
| `always @(*)` | `always_comb` | Explicit combinational intent |
| Positional ports | `.port(signal)` | Always named |
| — | `parameter int W = 8` | For all configurable values |

*Key insight: SV is a strict superset of Verilog — the EE316 stopwatch would compile unchanged. You're upgrading, not restarting.*

### Tool Learning Roadmap
| Tool | When | Via |
|------|------|-----|
| SystemVerilog | Week 1 | ChipVerify |
| Git + GitHub | Week 1 D1 | GitHub "Hello World" (30 min) |
| GitHub Actions | Week 1 D2–3 | Line-by-line when writing the YAML |
| Verilator | Week 1 | Verilator docs + guided first use |
| Make | Week 1–2 | Familiar from C; ~20-line file |
| cocotb | Week 2 | "Getting Started" + counter |
| C++ (harness) | Week 2+ | LearnCpp ch. 1–9, 15 (~3–4 h) |
| RISC-V GCC | Week 7 | Arch background covers it; linker scripts new but small |
| RISC-V asm | Week 7 | Patterson & Hennessy; LC3 transfers |
| Vivado | Week 6–7 | GUI-guided first use |
| OpenLane2 | Post-summer | Tiny Tapeout docs + Zero-to-ASIC |

**Week 1 order:** D1–2 Git/GitHub → D2–3 SV constructs → D3–4 Verilator lint → D4–5 cocotb → D5 Makefile + CI. End of week 1: working env + automated CI + tool understanding. Week 2: real RTL.

---

## Technology Stack
| Layer | Tool |
|-------|------|
| HDL | SystemVerilog |
| Simulation | Verilator (fast) + ModelSim/QuestaSim (waveforms) |
| Verification | cocotb → UVM for complex blocks |
| FPGA synth | Vivado (AMD/Xilinx) |
| Tapeout | OpenLane2 + sky130 (Tiny Tapeout) |
| Analog | Xschem + ngspice |
| PCB | KiCad |

---

## FPGA Target — Nexys Video (Artix-7 XC7A200T)
- ~1,642 KB BRAM (13,140 Kb); ample LUTs for full v1 SoC
- 512 MiB DDR3; MIG exposes a 128-bit AXI4 user interface
- ~$350 — **check UT Austin ECE labs first for loaners**

---

## Tiny Tapeout Strategy
- Submit one verified IP block per round (~2–3×/year), sky130, ~160µm × 100µm per tile
- Round 1: small, well-verified block (cache controller, DSP, or PLL)
- Round 2+: CPU subcomponents (branch predictor, ROB, issue queue) → full cores
- Full SoC can't fit in one tile — modular submission is intentional

---

## Division of Work
| Person A | Person B |
|----------|----------|
| µarch: CPU pipeline, caches, accelerator RTL | Verification: cocotb, assertions, debug infra |
| AXI4 bus + interconnect | OpenLane flow, Tiny Tapeout submissions |
| GPU shader core (post-summer) | PCB carrier board (post-summer) |

---

## Key Resources
| Topic | Resource |
|-------|----------|
| SystemVerilog | HDLBits, ChipVerify |
| Computer Arch | Patterson & Hennessy, *Computer Org & Design: RISC-V Edition* |
| Cache coherency | Nagarajan et al., *Primer on Memory Consistency & Cache Coherence* (free PDF) |
| AXI4 | ARM AMBA AXI4 spec (free) + ZipCPU.com |
| TAGE | Seznec 2006 |
| GPU | Stanford CS149 / CMU 15-418 |
| Verification | cocotb.org |
| Tapeout | Tiny Tapeout docs + Zero-to-ASIC (Matt Venn) |
| Reference OoO | EECS470 (Michigan) — 3-wide RV32IM, 4 students, 6 weeks, no AI |

---

## Tool Workflow
| Situation | Tool |
|-----------|------|
| Writing RTL, debugging, lint/sim | Claude Code (`claude` in the repo) |
| Design decisions, architecture, learning | Claude Chat / Cowork |
| Updating this file after a decision | Claude Code or Cowork |

Claude Code reads `docs/CLAUDE.md` at session start — context restored automatically, no pasting.

---

## Decisions Still Open
- LLC associativity: 8-way assumed; 8-way vs 16-way finalized at Step 22 (no BRAM impact).
- AI accelerator scratchpad size: locked at Step 32, subtracted from BRAM headroom.
- GPU memory budget (RF/L1/shared/L2): owned by the GPU phase on its target FPGA, not the summer board.

---

*Last updated: 2026-07-25 — **Step 6 (Fetch) COMPLETE.** `test-fetch.py` passes all 8 cases including the three priority tests (flush>branch_redirect, flush>stall, branch_redirect>stall) that actually exercise the locked priority chain. Build system reworked: root Makefile auto-discovers RTL and TB dirs, `.PHONY` added (sim/ dir collision), `$(PWD)`→`$(CURDIR)`, RESET_VECTOR plumbed via `-G` + `export` with the Makefile as single source of truth. Next action: Step 7 (Decode). Steps 1–6 done; holding to original 8-week plan.*
