# custom-soc-project — Master Specification

> **Instructions for Claude (Code / Chat / Cowork):**
> This is the canonical project spec — read it fully before responding.
> Every architectural decision here is **LOCKED**. Do not propose alternatives unless explicitly asked.
> **Role:** advisor and reviewer only. Aashrith writes every line of RTL, testbench, and software.
> Never generate production code unprompted. Explain concepts, review work, answer questions.
> When asked about a build step, confirm the concept is understood *before* any implementation discussion.

---

## Current State

- **Phase:** Phase 2 (CPU Core), Step 7 (Decode) — output bundle fully derived, RTL not yet started
- **Decisions:** All locked (14 top-level + sub-decisions 7b, 7c, 8e — see *Locked Design Decisions*)
- **Summer target:** Steps 1–42 (OoO CPU + AI accelerator + FPGA bring-up + first Tiny Tapeout candidate)
- **Schedule reality check (2026-08-08):** 7 of 42 steps done at roughly the 4-week mark. The original 8-week table below is retained as the *intended ordering*, but the calendar is no longer tracking it. Steps 6–7 absorbed significant build-system and first-principles time that later steps should not repeat. Do not silently re-assert "on track" in future updates — re-scope explicitly if needed. Phase 2 (Steps 6–18) is the priority; Phases 5–7 are the natural trim points if time runs short.
- **FPGA decision:** deliberately deferred; do not raise board/BRAM questions again until Step 40 or explicitly asked

### Done — Phase 1 (Steps 1–4), CI green
- [x] Step 1 — GitHub repo (https://github.com/AashrithAttelli27/custom-soc-project, public), full folder structure, `.gitignore`, `README.md`, `docs/CLAUDE.md`
- [x] Step 2 — Verilator lint proven on a throwaway module
- [x] Step 3 — cocotb testbench proven end-to-end on the same throwaway
- [x] Step 4 — project `Makefile` (`lint`/`sim`/`clean`) + `.github/workflows/ci.yml`; CI green
  - Verilator must be built from source in CI (apt-get version 5.020 too old for cocotb; need 5.036+, using 5.048 to match local)
  - `TOPLEVEL_LANG = verilog` in cocotb Makefiles even for `.sv` sources (cocotb quirk, not a bug)
- [x] **`counter.sv` / `test-counter.py` deleted** (2026-08-08). Step 2/3 throwaway toolchain proofs; `fetch.sv` + `test-fetch.py` now exercise the same path more thoroughly on every CI run, and the wildcard-based discovery meant the throwaways were costing lint/sim time for zero signal. Recoverable from git history if ever needed.

### Done — Step 5: AXI4 interface definition
- [x] `rtl/interconnect/axi4/axi4-interface.sv` — full 28-signal AXI4 interface (`axi4_if`), all 5 channels (AW/W/B/AR/R), parameterized (`DATA_WIDTH=128`, `ADDR_WIDTH=32`, `ID_WIDTH=4`)
- [x] `master` and `slave` modports, both hand-derived signal-by-signal (VALID/content travels with sender, READY always travels back to sender)
- [x] Lints clean under `make lint`
- **Known naming tradeoff (accepted, not a bug):** kebab-case filenames (Decision 13) can never exactly match SV identifiers (no hyphens allowed in identifiers) for any multi-word name. Verilator's `DECLFILENAME` warning is suppressed project-wide via `-Wno-DECLFILENAME` in the root `Makefile`'s `lint` target. This is expected and permanent.

### Done — Step 6: Fetch stage
- [x] `rtl/cpu/fetch/fetch.sv` — RTL complete, lints clean
  - Ports: `clk`, `rst`, `flush_valid`/`flush_target`, `branch_redirect_valid`/`branch_redirect_target`, `stall`, `pc` (output)
  - Parameters: `ADDR_WIDTH` (default 32, matches AXI4 interface's `ADDR_WIDTH`), `RESET_VECTOR` (default `'0` — FPGA case; sim instantiates `32'h8000_0000` per Decision 12a)
  - Priority chain (highest to lowest): **reset → flush → branch redirect → stall → PC+4 default**. Reasoning locked in: flush and branch redirect both abandon the current path entirely, so neither needs to wait on a pending memory response (stall only matters when *continuing* on the current path)
  - PC and both redirect-target signals are `ADDR_WIDTH` bits, **not** 64 — address width (Decision 12a memory map, `0xFFFF_FFFF` ceiling) is independent of XLEN/RV64 (register/data width). **Retained and confirmed** — no longer needs re-checking.
  - No memory/ICache exists yet — `stall` is a placeholder port; real driving logic arrives at Step 19
- [x] `tb/cpu/fetch/test-fetch.py` — cocotb, **8/8 cases passing**, including all three priority tests that actually exercise the locked chain
- [x] Merged to `main` via `feature/cpu-fetch`; CI green

#### ⚠ Step 6 deferred item — RV64C breaks the PC+4 default
`fetch.sv`'s lowest-priority term is hardcoded `PC + 4`. That is correct **only for RV64I**. Decision 1 locks RV64IMA**C**, and the C extension is not optional in practice — the compiler emits compressed forms freely, interleaved with 32-bit instructions.

Two distinct problems, with two distinct fixes:

1. **Variable increment.** Instruction length is determined by bits `[1:0]` of the instruction word: `11` → 32-bit, anything else (`00`/`01`/`10`) → 16-bit. Next-PC must be `PC + 2` or `PC + 4` accordingly. **Fix:** a 2:1 mux feeding the lowest-priority input of the existing priority chain. The chain structure is unchanged; reset/flush/branch-redirect still override identically. *Small edit, but it introduces a new dependency — next-PC now reads fetched instruction data, which `fetch.sv` currently never touches.*
2. **Split instructions.** If instructions may begin on any 2-byte boundary, a 32-bit instruction can straddle two aligned fetch words (low half in the word at `100`, high half in the word at `104`). These arrive on **different cycles**, so no mux can solve it — there is nothing to select between when only half exists. **Fix:** an **instruction alignment buffer**, a separate module between the ICache and decode holding partial words plus control state. Also wants to buffer more than one word: a single 4-byte fetch can contain two whole compressed instructions, and a 4-wide machine wants several instructions delivered per cycle.

**Status:** *documented, not built.* The alignment buffer cannot be meaningfully built or tested until an ICache exists to feed it → **Step 19**. `fetch.sv` stays as-is and gains only the variable increment. Failure mode if forgotten: at Step 26 the first real compiled binary containing compressed instructions desynchronizes the fetch stream permanently after the first 2-byte instruction — every subsequent PC lands mid-instruction and decode consumes garbage. Not an occasional wrong answer; total execution failure.

### Done — Build system rework (with Step 6)
- Root `Makefile` auto-discovers RTL sources and testbench directories (no manual file lists)
- `.PHONY` targets fixed; `$(CURDIR)` used throughout (sim subprocesses may run from a different working directory, so relative paths silently miss)
- `RESET_VECTOR` plumbed end-to-end: one definition in the Makefile → Verilator `-G` → environment → Python. One definition, two consumers.

#### Resolved — kebab-case vs. Python identifiers
The constraint is narrower than it first appears. cocotb loads test files via `importlib.import_module()`, which takes a plain **string** — `test-fetch` resolves fine. Hyphens only break the `import x` / `from x import y` *statement*, which is parsed as an identifier.

| File kind | Convention | Reason |
|---|---|---|
| cocotb entry points (`test-*.py`, named in `MODULE`) | **kebab-case**, unchanged | loaded by string, never imported |
| importable shared helpers (`tb/common/*.py`) | **snake_case** | must survive a real `import` statement |

Same class of exception already accepted for `axi4-interface.sv` / `axi4_if`: the filesystem convention yields exactly at the language-identifier boundary and nowhere else. Decision 13 is **not** amended — this is a logged exception.

Two Makefile pieces this requires:
```make
export PYTHONPATH := $(CURDIR)/tb/common:$(PYTHONPATH)
TB_DIRS := $(dir $(wildcard tb/*/*/Makefile))
```
`export` pushes the variable into the environment of every recipe subprocess — cocotb's Python is launched several layers down by the Verilator harness, so a plain Make variable would not reach it. `:=` expands immediately so repeated includes don't re-append. Keying discovery on **Makefile presence** (not directory existence) means helper directories can never be mistaken for testbenches — self-documenting, and it won't bite again at Step 8.

### In progress — Step 7: Decode
Output bundle fully derived (see *Decode Output Bundle* below). RTL not started.

- [ ] `rtl/cpu/decode/decode.sv` — purely combinational
- [ ] `tb/cpu/decode/test-decode.py` — exhaustive; Step 10 (rename) depends on this being right

### Next action
Write `decode.sv`. Open sub-decision to make *before* writing the enum: whether `alu_op` is one wide shared enum covering ALU + M-extension ops, or split per functional unit. Then the testbench — immediate generation across all five formats (including negative values, where sign extension is where bugs hide) deserves dedicated cases.

**Open question from last session, unanswered:** why does a *branch* need dedicated hardware in fetch, when a load or store — which also computes an address — doesn't touch fetch at all? Good opener for the next session.

---

## Decode Output Bundle (Step 7) — derived, locked

**Contract:** after decode, nothing downstream ever looks at the raw 32-bit instruction word again. Every field below was derived by walking forward through the locked steps and asking what each consumer demands.

| Field | Kind | Consumers | Notes |
|---|---|---|---|
| `rs1`, `rs2`, `rd` | slice | rename, ROB | fixed bit positions in every format: `rs1`=[19:15], `rs2`=[24:20], `rd`=[11:7] |
| `reg_write` | derived | rename, ROB | does this instruction write a register? |
| `mem_write` | derived | ROB, LSU | store → release to memory at commit |
| `is_branch` | derived | ROB, RS | |
| `fu_select` | derived (enum) | RS | `FU_ALU` / `FU_MUL` / `FU_BRANCH` / `FU_LSU` |
| `alu_op` | derived (enum) | ALU, mul unit | `ALU_ADD`, `ALU_SUB`, `ALU_XOR`, `ALU_SLT`, … |
| `alu_src` | derived | rename, ALU | operand B from register or immediate |
| `imm` | **computed** | ALU, LSU, branch unit | gather scattered bits per format, sign-extend to XLEN |
| `mem_size` | derived | LSU | byte / half / word / double |
| `mem_unsigned` | derived | LSU | load only — sign- vs zero-extend |

Three fields are plain slices; one is real computed logic; the rest are **conclusions decode reaches so nobody downstream re-reads the instruction word**.

### Reasoning behind each derived field (retain this)

- **Opcode is the format discriminator.** Bits `[6:0]`, same position in every format. Read it first → know the format → know how to interpret everything else. `funct3` (3 bits, 8 values) can never be the primary discriminator across 100+ instructions; it narrows *within* a format. `funct7` narrows further. This layering shapes the RTL: outer decision on opcode, inner decisions on `funct3`/`funct7`.
- **`reg_write` exists because formats reuse bit positions.** S-type has no `rd` field at all — bits `[11:7]` hold `imm[4:0]`. The encoding doesn't flag `rd`'s absence, it reuses the space. Decode reads the opcode, knows the format, and emits an explicit bit so rename never needs to know about formats.
- **Stores and branches write no register.** `sd x5, 0(x6)` reads both registers and writes memory; `beq` reads both and redirects the PC. Allocating a rename tag for either would consume a free-list entry that is written by nobody and freed holding nothing. **This is the reason for the Decision 4 note that 96 rename tags < 128 ROB entries** — every instruction gets a ROB entry (in-order retire), only register-writers consume a tag.
- **`reg_write` is suppressed when `rd == x0`.** `add x0, x1, x2` is a legal, compiler-emitted NOP. Asserting `reg_write` would consume a tag *and* corrupt the map table by pointing `x0` at a non-zero physical register.
- **`alu_op` is an enum, not raw bits.** Handing the ALU opcode+`funct3` would force it to re-derive `add` vs `sub` from `funct7` — a second decoder inside the ALU, a third inside the mul unit. Decode absorbs the opcode/`funct3`/`funct7` cross-product once. Note `add` (R-type) and `addi` (I-type) both emit `ALU_ADD`; the register-vs-immediate difference is carried by `alu_src`, not `alu_op`.
- **`fu_select` is coarser than `alu_op` on purpose.** The RS routes traffic and doesn't care whether it's `add` or `xor` — both go to the ALU. Different granularity, different decision, separate field.
- **`alu_src` is needed by rename too, not just the ALU.** For an I-type instruction the `rs2` bit positions hold immediate bits, not a register number. Rename must not look up or wait on an operand that doesn't exist — an instruction stalling forever on a phantom source is a nasty bug.
- **`imm` is genuine logic, not a slice.** Five formats scatter the immediate differently (S-type splits it; B-type splits *and* shuffles; J-type thoroughly scrambles). The encoding is arranged so a given immediate bit tends to come from the same wire across formats — cheap muxing, ugly to read. Decode selects the format, gathers, and sign-extends to XLEN.
- **`mem_unsigned` is load-only.** There is no `sbu` — a store writes the register's low bits and drops the rest, nothing to extend. So `mem_unsigned` is a don't-care when `mem_write` is high: the testbench must either drive it to a fixed value or explicitly assert nothing about it.
- **RV64 quirk:** `lw` sign-extends 4 bytes to 64; `lwu` zero-extends. RV32 had no such distinction. Same family as `ld`/`sd` and `addiw`/`addw` — check the RV64I table in the ISA spec when transcribing.

**Scope caveat:** this bundle covers **RV64I + M only**. The **A** extension will add its own FU routing plus the `aq`/`rl` ordering pair; **C** is covered by the Step 6 deferred item above. Add both when reached — do not speculate now. Step 31 also extends this decode for custom0.

**Nature of this step:** opcode encodings are arbitrary committee decisions, **not derivable from first principles**. Treat the RISC-V Unprivileged ISA spec (Ch. 24 instruction listings, RV32I/RV64I opcode maps) as the lookup table it is. Don't try to reason out mnemonics.

### RISC-V instruction formats (reference)
```
R-type:  funct7      | rs2 | rs1 | funct3 |     rd      | opcode
I-type:  imm[11:0]         | rs1 | funct3 |     rd      | opcode
S-type:  imm[11:5]   | rs2 | rs1 | funct3 |  imm[4:0]   | opcode
B-type:  imm[12|10:5]| rs2 | rs1 | funct3 | imm[4:1|11] | opcode
U-type:  imm[31:12]                       |     rd      | opcode
J-type:  imm[20|10:1|11|19:12]            |     rd      | opcode
```

| Format | Used by | Shape |
|---|---|---|
| R | `add`, `sub`, `xor`, `mul` | reg op reg → reg |
| I | `addi`, `lw`, `ld`, `jalr` | reg op imm → reg |
| S | `sb`, `sh`, `sw`, `sd` | two regs + imm, no dest |
| B | `beq`, `bne`, `blt` | two regs + offset, no dest |
| U | `lui`, `auipc` | 20-bit upper immediate → reg |
| J | `jal` | large jump offset → reg |

---

## Design note — `x0` / `p0` hardwiring (affects Steps 9, 10, 18)

`x0` is a real register slot in the encoding — nameable as `rs1`, `rs2`, or `rd` — but architecturally hardwired: reads return 0, writes are discarded. It buys a set of pseudo-instructions for free (`add x7, x0, x3` = move, `addi x0, x0, 0` = NOP, `beq x5, x0, L` = branch-if-zero, `jal x0, L` = jump discarding the link).

In an OoO machine this needs an explicit answer, because rename substitutes physical tags and nothing downstream knows architectural `x0` was involved:

- **Write side:** `reg_write` suppressed when `rd == 0` (see bundle above). So `x0`'s map table entry is never *updated* by any instruction.
- **Read side:** sources are looked up unconditionally — rename does not special-case `x0`. So the entry is **read but never written**, meaning it must be correct from cycle 0 and stay correct forever.

**Resolution — reserve `p0` at reset:**
- Physical register `p0` permanently holds zero.
- Map table initialized at reset so architectural `x0` → `p0`.
- **`p0` is never placed on the free list**, so no instruction can ever be allocated it and overwrite the zero.
- Arch map table gets the same initialization, so mispredict recovery restores it.

Then everything downstream just works: a source read of `x0` returns `p0`, the RS marks it ready immediately (never in-flight), the FU reads zero.

**This also explains the Decision 4 numbers:** 128 physical / 96 free-list / 32 arch. The 32 not on the free list are those holding committed architectural state at reset — including `p0`. The free list starts at 96 because 32 are already spoken for.

*Implementation lands at Step 9, but it is a reset-initialization detail that is invisible until a test fails mysteriously — recorded here deliberately.*

---

## Execution model — bare metal (frame for Steps 19, 26, 37)

Recorded because it frames the memory map and boot decisions, and because it's the thing most easily confused with how an OS-hosted program runs.

**The address space is a numbered array of bytes.** The CPU emits an address; *what responds* depends entirely on the range. That is what Decision 12a is — a wiring plan for the crossbar's address decoder. Reading `0x1000_0004` doesn't touch memory; it returns UART status bits. Memory-mapped I/O = peripherals pretending to be memory so the CPU needs no special instructions.

**Startup (FPGA):** at power-on DRAM is uninitialized garbage (DDR3 not trained), so the reset vector points at the boot ROM at `0x0000_0000` — real on-chip storage holding contents from bitstream configuration. Boot ROM initializes the memory controller, pulls the binary off SD over SPI, writes it to DRAM at `0x8000_0000`, jumps there. **Sim:** the testbench pre-loads the ELF into the behavioral DRAM model, so the reset vector is `0x8000_0000` directly. That is the Decision 12a reset-vector split.

**Program layout at `0x8000_0000`,** placed by the linker script:
```
0x8000_0000  .text     machine code
             .rodata   string literals, constant tables
             .data     initialized globals
             .bss      zero-init globals (size only, no bytes in the file)
             heap  →   grows upward
             ←  stack  grows downward from top of RAM
```
`boot.S` (Step 37) does exactly three things, because C cannot run until they're done: set SP to top of RAM, zero `.bss`, `jal main`. C assumes a working stack for locals/return addresses and assumes uninitialized globals are zero — neither is true at power-on.

**Then it runs:** the PC walks forward through `.text` (the PC+increment path). Every fetch is a read at the PC, through the ICache once Step 19 exists. Branches/calls redirect it — that's the flush/redirect inputs. Loads and stores hit `.data`, `.bss`, the stack, or a peripheral register depending purely on the computed address. `uart_putc` is a store to `0x1000_0000` — same store instruction as writing a global, different address. **It doesn't end:** bare metal has no OS to return to; `main` returns to the stub, which spins or waits on interrupts.

**What this design is NOT:** no filesystem, no OS, no virtual memory, no process abstraction. One program, one fixed address, running alone. `0x8000_0000` in the program *is* physical `0x8000_0000` on the DDR3 — no translation. The boot ROM's SD read is raw sector reads over SPI to a hardcoded address, not a filesystem operation.

**What Linux would additionally require** (all listed under *v2 SoC Upgrades*, none in the 42 steps): an **MMU** — hardware page-table walker plus TLB, translating on every access, which is what makes per-process isolation possible; **S-mode** privilege separation (this design is M-mode only per Decision 11 v1a/v1b); and then filesystems, scheduling, `fork`, demand paging — all *software* sitting on those primitives.

**The frame to keep:** the CPU doesn't know what an OS is. It fetches from the PC, executes, and traps when told. An OS is a program that uses traps and an MMU to give *other* programs the illusion of owning the machine. Build the primitives; the abstraction is software that could be added later.

---

## Working Style (governs every Claude interaction)

### Socratic scope — refined
| Domain | Mode |
|---|---|
| RTL, testbench logic, design reasoning (signal direction, bit widths, priority logic, field derivation) | **Socratic** — guide with questions toward the answer |
| Build plumbing (Make syntax, tool invocation, environment setup, git commands) | **Direct** — lookup-table knowledge with no first-principles derivation. Give the answer *with* an explanation of what each piece does. |

### Cadence — one question at a time
Explain, *then* ask **one** question. Stacking three or four questions per turn has been flagged as too much and derails the derivation. When a wrong guess is made, explain why it's wrong via first-principles reasoning before giving the correct answer.

### Refresher pattern (apply automatically at conversation start after a gap)
Refreshing both SystemVerilog and Python throughout — treat prior exposure as **fragile, not absent**. Re-derive from first principles (plain Verilog/EE316 knowledge for SV; nothing assumed for Python) rather than assuming retention, even for constructs covered earlier in this same project. Don't re-explain unprompted mid-flow — wait for signals of uncertainty.

### Context length management
Long build sessions hit context compaction. Warn proactively when a conversation is getting long enough to be at risk, so a fresh chat can be started deliberately rather than losing state silently. Update this file *before* starting the fresh chat.

---

## cocotb Testbench Discipline (learned at Step 6 — apply to every testbench)

1. **Timing:** drive inputs → `await RisingEdge(dut.clk)` → `await Timer(1, units="ns")` → read/assert → drive next. `RisingEdge` resumes **before** nonblocking assignments land, so an immediate read returns the stale pre-edge value.
2. **`always_ff` samples inputs as they were going into the edge**, so stimulus must be driven *before* the await, not after.
3. **Sync vs. async reset** is determined entirely by whether `rst` appears in the sensitivity list as its own trigger.
4. **False-green priority trap:** a priority test proves nothing if the DUT already holds the expected value going in. Insert a settling cycle with all signals deasserted between priority cases so each test transitions to a *different* value.
5. **Drive every input explicitly** at the top of each test block rather than inheriting state from the previous one.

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

*(Table below is the intended ordering. See the schedule reality check at the top — the calendar is no longer tracking these week numbers.)*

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

**C extension detail (relevant from Step 6 on):** compressed forms are 16-bit encodings of the most common instructions, restricted so they fit (often only 8 of 32 registers reachable, smaller immediates, many two-operand forms where the destination doubles as a source). Each maps one-to-one onto a full 32-bit instruction — nothing new is computable. Payoff is code density (~25–30% smaller binaries → fewer ICache misses, less fetch bandwidth). Compressed and uncompressed are **freely interleaved** by the compiler; length is identified by bits `[1:0]` (`11` = 32-bit, else 16-bit). See the Step 6 deferred item for the two hardware consequences.

---

### Decision 2 — Microarchitecture
**R10K-style out-of-order superscalar.** Explicit register renaming; ROB for in-order commit + precise exceptions; RS for OoO issue; free list + map table + arch map table; CDB for result broadcast.
**Why:** Industry-standard OoO model. Validated by EECS470 (Michigan): 4 students built a 3-wide RV32IM OoO in 6 weeks, no AI tools.

**Execute vs. commit (the distinction the ROB exists for):** an instruction has two endings. **Execution finishes** out of order, whenever operands and a functional unit are available — a younger instruction can finish long before an older one. **Commit (= retire)** happens strictly in program order from the ROB head, and is where the instruction's effect becomes irrevocably part of architectural state. The gap between them is what makes speculation safe: a speculatively-executed instruction's result may sit in a physical register (harmless — nothing reads it), but must not *count* until every older instruction has committed. If an older branch mispredicts first, the entry is squashed on the way out and never commits. Precise exceptions are the same mechanism: on a trap, everything younger is still uncommitted and can be discarded, so a clean architectural state at exactly one instruction boundary can be presented.

**Three distinct commit actions** (drives the `reg_write` / `mem_write` / `is_branch` fields in the ROB entry):
| Instruction | Action at commit |
|---|---|
| register-writer (`add`) | update arch map table entry for `rd` → this instruction's tag; return the **old** tag for `rd` to the free list |
| store (`sd`) | release the store-queue entry to memory (deliberately *not* written at execute — memory can't be un-written if speculative) |
| branch (`beq`) | effectively a no-op; the real work (PC redirect, map recovery) already happened at resolve |

**ROB entries are filled from two sources.** Decode supplies everything derivable from the instruction word alone (`rd`, `reg_write`, `mem_write`, `is_branch`). The **old physical tag** for `rd` is *not* available to decode — it requires machine state — so rename reads it out of the map table at the moment it installs the new mapping and writes it into the ROB entry. General principle: decode supplies the word-derivable fields; anything needing machine state is added downstream.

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

*Note: 96 rename tags < 128 ROB entries is intentional — not every in-flight instruction writes a register (stores, branches). Every instruction needs a ROB entry for in-order retire; only register-writers consume a tag. See the Decode Output Bundle reasoning and the `x0`/`p0` design note — `p0` is one of the 32 reserved off-free-list registers.*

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

In both cases the **application entry point** is `0x8000_0000` (RISC-V Linux convention; map stays valid when an OS is added). Reset vector is a parameter — plumbed end-to-end from the Makefile as of Step 6.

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

**Logged exceptions to kebab-case** (both at language-identifier boundaries, neither amends the rule):
1. SV module/interface identifiers can't contain hyphens → filename and identifier will not match for multi-word names (`axi4-interface.sv` / `axi4_if`). `DECLFILENAME` suppressed project-wide.
2. Python **importable** helpers under `tb/common/` use snake_case, because `from x import y` parses `x` as an identifier. cocotb **entry points** stay kebab-case — cocotb loads them via `importlib.import_module()`, which takes a string.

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
├── tb/{common(snake_case helpers),cpu/*,cache/*,interconnect,accelerator,peripherals,system}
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

**Branching — GitHub Flow:** `main` is always working and sim-passing. One feature branch per IP block (`feature/cpu-fetch`, `feature/cpu-decode`, …); PR → peer review → merge. No direct commits to `main`. **Create the branch before the first commit** — `git switch -c <branch>` first, or commits land on `main` (happened at Step 6, recovered with `git switch -c` + `git branch -f main origin/main` before pushing).

**Commits:** `<block>: <imperative>` — e.g. `cpu/fetch: add PC register and next-PC mux`, `cache/l1-icache: implement MSHR for non-blocking misses`. Split fat commits into logical units; `git add` does not unstage anything already staged, and two `git commit` calls back-to-back only produce two commits if something is staged in between.

**`.gitignore` (key):** `vivado/ *.jou *.log`, `sim/verilator/obj_dir/ *.vcd *.fst`, `__pycache__/ *.pyc`, `.DS_Store Thumbs.db`.

**CI (every PR):** (1) Verilator `--lint-only` on all `.sv`; (2) cocotb sim for modified blocks; (3) pass/fail summary on the PR.
**What CI is actually buying** (recorded because it's easy to forget): a clean-machine check independent of local toolchain state (the 5.020-vs-5.048 trap); mechanical enforcement of the always-green `main` rule; regression detection that compounds — near-zero value today, enormous by Phase 3 when a Step 17 CDB change silently breaks Step 10 rename; and a visible portfolio artifact on a public repo.
*Future optimization, not yet worth doing:* cache the built Verilator binary with `actions/cache` keyed on the version string, once the from-source rebuild time becomes annoying.

**GitHub topics:** `risc-v system-on-chip systemverilog computer-architecture fpga out-of-order ai-accelerator cache axi4 verilator`.

---

### Decision 14 — Implementation Order

**Principle:** Aashrith writes every line. Claude explains/reviews/advises. No step is done until its testbench passes *and* every design choice behind it is understood.

#### Phase 1 — Infrastructure (Week 1) — ✅ DONE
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
| 6 | ✅ Fetch — PC reg, PC+4, stall/flush | First in pipeline. *RV64C variable increment deferred — see Step 6 note* |
| 7 | ◀ **HERE** Decode — RV64IMAC opcode/control (combinational) | Test exhaustively before rename |
| 8 | Free list — circular buffer of free phys tags | Rename depends on it; build standalone. *`p0` never enters the free list* |
| 9 | Map table + arch map table | Rename depends on it; standalone first. *Reset-init `x0` → `p0` in both* |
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
| 19 | L1 ICache — 32KB/8-way/64 sets, non-blocking + MSHRs. **+ instruction alignment buffer (RV64C)** — see Step 6 deferred item; separate module between ICache and decode, handles instructions split across fetch words | Read-only, simpler than DCache; the buffer needs a real ICache to be testable |
| 20 | L1 DCache — write-back/write-allocate, store-queue integ, MSHRs | Reuses MSHR pattern |
| 21 | L2 — 256KB exclusive (receives L1 evicts) | Test L1→L2 eviction |
| 22 | LLC — ~1MB shared, on AXI4 | Test full miss L1→L2→LLC→mem |
| 23 | Swap memory stub → real caches in CPU testbench | First full pipeline sim with real memory |

#### Phase 4 — Branch Predictor + Integration (Week 5)
| Step | Task | Why this order |
|------|------|----------------|
| 24 | gshare — 2-bit counters, global history | Placeholder; plug into fetch, measure |
| 25 | Prefetcher — sequential next-line | Cuts cold ICache miss latency |
| 26 | Full CPU integration — run real RV64 asm end-to-end | First true end-to-end CPU. **First point where compressed instructions appear in real compiled code — alignment buffer must exist** |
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
| 37 | `boot.S` + linker script @ `0x8000_0000` | Must run before any C — set SP, zero `.bss`, `jal main` |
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
- OS: boot Linux (**requires MMU + S-mode + SBI** — none of the three are in the 42 steps)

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
| — | `typedef enum logic [N:0] {...}` | Needed for `fu_select` / `alu_op` at Step 7 |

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

---

## Technology Stack
| Layer | Tool |
|-------|------|
| HDL | SystemVerilog |
| Simulation | Verilator 5.048 (built from source, local + CI) + ModelSim/QuestaSim (waveforms) |
| Verification | cocotb → UVM for complex blocks |
| FPGA synth | Vivado (AMD/Xilinx) |
| Tapeout | OpenLane2 + sky130 (Tiny Tapeout) |
| Analog | Xschem + ngspice |
| PCB | KiCad |

*Commercial EDA (Innovus, Calibre) confirmed **not** needed for this project.*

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
| **RISC-V encodings** | **Unprivileged ISA spec, Ch. 24 (instruction listings) + RV32I/RV64I opcode maps — the lookup table for Step 7** |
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
- **`alu_op` encoding (Step 7, decide before writing the enum):** one wide shared enum covering ALU + M-extension ops, or split per functional unit.
- LLC associativity: 8-way assumed; 8-way vs 16-way finalized at Step 22 (no BRAM impact).
- AI accelerator scratchpad size: locked at Step 32, subtracted from BRAM headroom.
- GPU memory budget (RF/L1/shared/L2): owned by the GPU phase on its target FPGA, not the summer board.
- GPU cache line size: 128 B for clean coalescing vs. 64 B SoC-wide — decided in the GPU phase.

---

*Last updated: 2026-08-08 — Step 6 (Fetch) complete and merged: RTL + 8/8 cocotb cases including all three priority tests. Build system reworked (auto-discovery, `.PHONY`, `$(CURDIR)`, `RESET_VECTOR` plumbed end-to-end). Both carried items resolved: `counter.sv` deleted; kebab-case vs. Python identifiers settled (snake_case only for importable helpers in `tb/common/`, discovery keyed on Makefile presence). Step 7 (Decode) output bundle fully derived from consumer requirements — 10 fields, reasoning recorded. New permanent notes added: `x0`/`p0` reset reservation, bare-metal execution model, RV64C deferred items (variable PC increment at Step 6, instruction alignment buffer at Step 19). Schedule reality check added — 7/42 steps at ~4 weeks; the 8-week table is now intended ordering, not calendar.*
