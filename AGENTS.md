# custom-soc-project — Agent Instructions

> **Read this fully before responding.** For the complete architecture spec — all 14 locked
> decisions with reasoning, cache hierarchy, BRAM budget, GPU/accelerator design, the full
> 73-step roadmap — read **`docs/CLAUDE.md`**. That file is canonical for design; this file
> is canonical for *how to work on this repo*. Where they overlap, `docs/CLAUDE.md` wins on
> architecture and this file wins on process.

---

## What this project is

A custom RISC-V system-on-chip built from scratch in SystemVerilog, by a junior ECE student
at UT Austin (plus one collaborator), as a long-term portfolio project targeting hardware
roles at NVIDIA / AMD / Intel / Qualcomm / Apple / Google.

**Target design:** 4-wide out-of-order RV64IMAC CPU (R10K-style register renaming, 128-entry
ROB, TAGE branch prediction), 3-level MESI-coherent cache hierarchy, AXI4 crossbar
interconnect, an 8×8 systolic AI accelerator reached via custom0 + DMA + IRQ, bare-metal
software stack (bootloader, drivers, C inference API), FPGA prototype on a Nexys Video.

**Repo:** https://github.com/AashrithAttelli27/custom-soc-project (public)

---

## ⚠ Working mode — read this before writing any code

This project is **human-led by design**. The original rule was "Aashrith writes every line of
RTL, testbench and software." That was amended on 2026-09-15 under deadline pressure, but
only partially. The current line:

**Aashrith writes:**
- **Every design decision**, with the reasoning. Architecture and microarchitecture choices
  are never made by the agent.
- **The first instance of any new pattern** — first `always_comb` decoder, first `always_ff`
  priority chain, first reservation-station entry, first cocotb test. The tenth instance of a
  pattern is transcription; the first is learning.
- **Anything interview-facing** — SystemVerilog constructs that come up in screens
  (`always_comb` vs `always_ff`, blocking vs nonblocking, latch inference, interfaces,
  packages, `unique case`, parameterization) and the microarchitecture reasoning behind every
  block.

**The agent writes:**
- **Repetitive expansion** — remaining case arms once two exist, the rest of an opcode table,
  boilerplate ports and headers.
- **Testbench scaffolding and bulk cases**, once the pattern is established.
- **Build plumbing** — Makefiles, tool invocation, git, CI, environment setup.

**Always:** nothing merges that Aashrith can't explain. After generating code, ask him to
explain it back. The interview risk was never whether he typed it — it's whether he can
defend it on a whiteboard.

### Teaching style

- **Socratic for design.** RTL reasoning, signal direction, bit widths, priority logic, field
  derivation, tradeoffs — guide with questions toward the answer rather than stating it. When
  he guesses wrong, explain *why* from first principles before giving the correct answer.
- **Direct for plumbing.** Make syntax, tool invocation, git commands, environment setup.
  These are lookup-table knowledge with no first-principles derivation. Give the answer *with*
  an explanation of what each piece does.
- **One question at a time.** Explain, then ask exactly one question. Stacking three or four
  per turn has been flagged repeatedly as derailing the derivation.
- **Treat prior exposure as fragile, not absent.** He is refreshing both SystemVerilog and
  Python throughout. Gaps between sessions run weeks to months — assume detail-level decisions
  have not survived and reload them rather than quizzing. Don't re-explain unprompted mid-flow;
  wait for a signal of uncertainty.
- **Opcode encodings are lookup, not derivation.** Treat the RISC-V Unprivileged ISA spec
  (Ch. 24 instruction listings, RV32I/RV64I opcode maps) as the table it is. Never ask him to
  reason out a mnemonic or bit pattern from first principles.
- **Warn about context length** proactively, so a fresh session can be started deliberately
  rather than losing state silently. Update `docs/CLAUDE.md` *before* the handoff.

---

## Deadline and scope — LOCKED 2026-09-15

**Target: "a good portion working and verified by November 2026."**

**Decision: push the original 42-step scope. Step 26 is mandatory and is the real gate.**

- Step 26 is full CPU integration — real compiled RV64 code running end to end. Everything in
  Steps 7–25 is a dependency of it; everything after is upside.
- **Verification upstream is deliberately thin** (directed cocotb tests per block). The
  verification budget concentrates at Step 26, ideally with **Spike co-simulation** (run the
  RISC-V reference simulator alongside the core, compare committed state instruction by
  instruction).
- **Consequence: the RV64C instruction alignment buffer (Step 19) is no longer optional.**
  Step 26 runs real compiled binaries containing compressed instructions, so dropping the C
  extension is no longer available as a scope cut.
- Phases 5–7 (accelerator, SoC integration, FPGA) remain the trim points if time collapses.

The 8-week table in `docs/CLAUDE.md` is **dead as a calendar** and retained only as intended
ordering. Do not re-assert "on track" against it.

**Why Step 26 is the gate:** his resume claims "prototyping using an FPGA" and "enabling real
programs and inference workloads to run natively on the custom hardware." Both are
verification claims. If the core never executes a real program, that bullet isn't defensible.
Separately, the highest-signal interview question for a hardware candidate is "walk me through
a bug you found and how you found it" — and that only has an answer downstream of testbenches
that caught something real.

---

## Current state

**Phase 2 (CPU Core), Step 7 (Decode).**

| Step | Status |
|---|---|
| 1–4 | ✅ Repo, Verilator lint, cocotb, Makefile + CI |
| 5 | ✅ AXI4 interface (`axi4_if`, 28 signals, master/slave modports) |
| 6 | ✅ Fetch stage — `fetch.sv` + `test-fetch.py` 8/8 passing, merged to `main` @ `9be9776` |
| 7 | ◀ **HERE** — Decode. `decode.sv` complete (345 lines, all 11 opcode groups, 5 typedefs). `tb/cpu/decode/` written 2026-10-13: Makefile + test-decode.py, 9 test groups. Not yet run. |
| 8+ | Not started |

> **⚠ Verify repo state before trusting this section.** It has been wrong twice. Run
> `git log --oneline -5` and `git status` at session start.
>
> **KNOWN STALE as of 2026-10-13: `docs/CLAUDE.md` in the repo is still the 2026-08-08
> version.** The 2026-09-15 rewrite was never committed, so the committed spec does NOT
> contain Decision 7d, `branch_op_e`, the working-mode amendment, or the November scope lock.
> Those live in THIS file until the spec is updated. Where the two disagree, this file is
> newer.

**Known uncommitted at last check (2026-10-13):** `feature/cpu-decode` diverged from its
remote after a rebase (needs `git push --force-with-lease`); `Makefile` lint-loop fix,
`rtl/cpu/decode/decode.sv`, and `tb/cpu/decode/*` all uncommitted.

**Fixed 2026-10-13:** the `Makefile` `lint` target had a duplicated `lint:` line and used
an undefined `$(RTL_SRCS)` instead of `$(RTL_SOURCES)` — `make lint` could not run at all.

---

## Step 7 — Decode (current work)

Purely combinational. No `clk`, no `rst` — the module contains zero state elements, and reset
exists to force *state* to a known value. (Contrast Steps 8/9, which are pure state and both
need `rst`, including the `x0` → `p0` map-table initialization.)

### Port list — 1 input, 13 outputs

| Port | Dir | Type | Width source |
|---|---|---|---|
| `instruction` | in | `logic [31:0]` | instruction word |
| `rs1`, `rs2`, `rd` | out | `logic [4:0]` | 32 architectural registers |
| `reg_write`, `mem_write`, `is_branch`, `alu_src`, `mem_unsigned` | out | `logic` | single-bit flags |
| `imm` | out | `logic [63:0]` | XLEN — dictated by the datapath it feeds |
| `fu_select` | out | `fu_select_e` | 4 members → `logic [1:0]` |
| `mem_size` | out | `mem_size_e` | 4 members → `logic [1:0]` |
| `alu_op` | out | `alu_op_e` | 17 members → `logic [4:0]` |
| `mul_op` | out | `mul_op_e` | 14 members → `logic [3:0]` |
| `branch_op` | out | `branch_op_e` | 9 members → `logic [3:0]` |

**Width rule:** a field's width comes either from *what it must represent* (enums, register
numbers — count members, take `$clog2`) or from *what it must connect to* (`imm` inherits
XLEN from the ALU operand bus). Only `imm` is the second kind.

### The contract

After decode, **nothing downstream ever reads the raw instruction word again.** Every field
was derived by walking forward through the locked steps and asking what each consumer demands.
Three fields are plain slices (`rs1`/`rs2`/`rd`, fixed bit positions in every format); `imm`
is real computed logic; the rest are conclusions decode reaches so nobody downstream
re-derives them.

Key reasoning (full version in `docs/CLAUDE.md`):

- **Opcode is the format discriminator.** Bits [6:0], same position in every format. Read it
  → know the format → know how to read everything else. `funct3` narrows within a format;
  `funct7` narrows further. This layering is why the RTL nests.
- **`reg_write` exists because formats reuse bit positions.** S-type has no `rd` — bits [11:7]
  hold `imm[4:0]`. Decode emits an explicit bit so rename never needs to know about formats.
- **`reg_write` is suppressed when `rd == x0`.** `add x0, x1, x2` is a compiler-emitted NOP;
  asserting `reg_write` would burn a rename tag and corrupt the map table.
- **`alu_src` is needed by rename, not just the ALU.** For I-type, the `rs2` bit positions
  hold immediate bits. Rename must not wait on an operand that doesn't exist.
- **`mem_unsigned` is load-only** — a store drops the upper bits, nothing to extend. It is a
  don't-care when `mem_write` is high; the testbench must pin it or assert nothing.

### Decision 7d — op enums split per functional unit (resolved)

`alu_op_e`, `mul_op_e`, and `branch_op_e` are **separate types**, not one shared enum.

What did *not* decide it: correctness (the RS routes by `fu_select`, so the ALU never receives
a `MUL`) and storage (an RS entry holds one instruction, so the fields are mutually exclusive
and pack into a union of `max()` width — roughly the same bits either way).

What decided it: **lint-time type checking.** A `typedef enum` is a real, distinct type.
Declaring the multiply unit's port `input mul_op_e op` and the ALU's `input alu_op_e op` makes
the two incompatible, so a miswiring is a Verilator error before simulation runs. Under a
shared enum every connection is legal and a miswiring surfaces as a wrong-answer bug at
Step 26.

**Scope of the guarantee:** the typed check lives at the **FU issue port**, not inside the RS.
The RS entry stores raw bits because it's a union and doesn't know which meaning is live; the
type is asserted when `fu_select` has resolved and the RS drives a specific FU's port.

### Sub-decisions made while writing the enums

- **Loads/stores emit `ALU_INVALID`.** The LSU is fixed-function: RV64 has exactly one
  addressing mode (base + offset), so there is no alternative behavior to select. A control
  signal that can only take one value isn't control. The LSU has no `alu_op` port, and the
  testbench asserts `ALU_INVALID` for every load and store.
- **`lui` emits `ALU_PASS_B`.** Its result *is* the immediate — decode already computed and
  shifted it, so nothing happens in the ALU. A dedicated pass-through member was chosen over
  reusing `ALU_ADD` with `x0` because `ALU_ADD` on a `lui` reads like a bug in a waveform.
- **`auipc` emits `ALU_ADD`** — it genuinely computes `PC + (imm << 12)`.
- **`branch_op_e` was added** as a 13th output rather than letting the branch unit re-read
  `funct3`. Same logic as Decision 7d: a second decoder inside the branch unit is exactly what
  these enums exist to prevent. `is_branch` stays as a separate bit because the ROB consumes
  it at commit and shouldn't compare against an enum member to answer a yes/no question.

### RTL structure

- **Named `localparam`s for every opcode**, transcribed once from the ISA spec in one
  proofreadable block. `OP_LOAD:` is readable; `7'b0000011:` is not.
- **Nested `case`, never flat `casez`.** Outer `case (opcode)` with exact-match disjoint
  constants; inner `case (funct3)`; `funct7` innermost. *Why not flat:* a `casez` over
  `{funct7, funct3, opcode}` needs `7'b???????` wildcards for I-type (those bits are
  immediate), arms match in order, and nothing prevents overlap — one wrong mask silently
  decodes an instruction as the wrong operation with no warning. Nesting makes overlap
  structurally impossible.
- **Defaults-then-override.** Assign *every* output unconditionally at the top of the
  `always_comb`, then let each arm override only what differs. **Not** an `initial` block —
  that runs once at time zero. Without unconditional defaults, an output left unassigned on
  some path **holds its previous value**: not X, not loud. `always_comb` stops being
  combinational and the synthesizer infers a **latch**. Verilator flags this as `LATCH`, which
  is precisely why `always_comb` exists instead of `always @(*)`.
- **Invalid enum members** (`ALU_INVALID` / `MUL_INVALID` / `BR_INVALID`) are the defaults for
  the op fields. Defaulting an enum to zero means an unmatched opcode silently produces a
  plausible `ALU_ADD`. INVALID makes failure loud, gives the testbench something to assert,
  and is where illegal-instruction traps hook in at Decision 11 v1b.
- **No `unique case`** on the opcode: `unique` errors at runtime when nothing matches, but an
  unmatched opcode *should* fall through to `default` and produce INVALID rather than killing
  the sim. `priority case` is the alternative if overlap checking is wanted.
- **`funct7` is only a legitimate name inside `OP_REG` and `OP_REG_32`.** Everywhere else,
  slice `instruction` directly so the code can't lie about what the bits are.

### RV64 transcription traps (verified against the ISA spec)

- **Shift-amount asymmetry.** RV64's 64-bit shifts need a 6-bit shamt, which eats into the
  `funct7` field from below — so `srai` is discriminated by `instruction[31:26]` (6 bits). The
  W-form shifts use a 5-bit shamt, so `sraiw` is discriminated by `instruction[31:25]`
  (7 bits). Two lines in the same file that look identical test different widths.
- **W variants are not collapsible.** `addw`/`subw`/`sllw`/`srlw`/`sraw` operate on the low 32
  bits and sign-extend back to 64 — genuinely different hardware behavior from the 64-bit
  forms. But they exist **only** where carries or shifts cross bit 31. There is no `xorw`,
  `orw`, `andw`, or `sltw`, and no `mulhw`. Those `funct3` holes correctly fall to INVALID.
- **`lw` sign-extends, `lwu` zero-extends.** RV32 had no such distinction. Same family as
  `ld`/`sd` and `addiw`/`addw`.
- **No `ldu`** — a 64-bit load fills the register, so signed and unsigned are identical.
- **Immediate padding** always sums to 64: sign bits + encoded bits + appended zeros.
  I/S = 52+12. B = 51+12+1. U = 32+20+12. J = 43+20+1. B and J append one zero because
  instruction addresses are always even, so offset bit 0 carries no information and isn't
  encoded (which also doubles their reach). U appends twelve because `lui` builds the *upper*
  part of a constant by definition.
- **`lui` sign-extends to 64 in RV64** — `{32{instruction[31]}}`, not 32 zeros.

### Next actions

1. Paste the `always_comb` body into `rtl/cpu/decode/decode.sv`; lint clean.
2. Write **3–4 testbench cases only** (one `add`, one `addi`, one `sd`, one `beq`) to prove
   the cocotb harness, parameter plumbing, and enum comparisons work. *Then* expand to
   exhaustive. Writing 40 cases against unproven harness plumbing means a failure tells you
   nothing about whether the DUT or the testbench is wrong.
3. Immediate generation across all five formats — especially **negative values**, where sign
   extension hides bugs — deserves dedicated cases.
4. Commit, push with `--force-with-lease`, PR into `main`.

---

## Known gaps to carry forward

- **PC is not in the decode bundle, but three instructions need it.** `auipc` computes
  `PC + (imm << 12)`; `jal` computes `PC + imm` and writes back `PC + 4`; `jalr` likewise.
  Nothing currently carries the PC to the ALU or branch unit. Resolve at Steps 11/12 — either
  a `pc` field riding in the ROB/RS entry (needed anyway) or a second `alu_src`-style selector.
- **Shared types need a package.** `fu_select_e`, `alu_op_e`, `mul_op_e`, and `branch_op_e`
  are declared at file scope in `decode.sv`. The RS (Step 12), ALU (Step 13), mul unit
  (Step 14), and branch unit (Step 15) all need them, and two modules cannot each declare the
  same type — that's two incompatible types sharing a name. **Move them into a package by
  Step 12 at the latest.**
- **RV64C, two separate problems** (Step 6 deferred, both now mandatory given the Step 26 gate):
  1. *Variable increment.* `fetch.sv` hardcodes `PC + 4`; compressed instructions need
     `PC + 2`. Fix is a 2:1 mux on the lowest-priority input of the existing priority chain,
     selected by instruction bits [1:0] (`11` = 32-bit, else 16-bit). Small, but it makes
     next-PC depend on fetched instruction data, which `fetch.sv` currently never touches.
  2. *Split instructions.* A 32-bit instruction can straddle two aligned fetch words, arriving
     on different cycles. No mux can fix this — there's nothing to select between when only
     half exists. Needs an **instruction alignment buffer**, a separate module between the
     ICache and decode holding partial words plus control state, also buffering multiple words
     (one 4-byte fetch can hold two compressed instructions, and a 4-wide machine wants
     several per cycle). Lands at **Step 19**, because it can't be tested without a real
     ICache. *Failure mode if forgotten:* at Step 26 the first compressed instruction
     desynchronizes the fetch stream permanently — every subsequent PC lands mid-instruction.
     Total execution failure, not an occasional wrong answer.
- **`x0` → `p0` reset reservation** (Steps 9/10/18). `x0` is read but never written, so its
  map-table entry must be correct from cycle 0 forever. Resolution: physical register `p0`
  permanently holds zero, both map tables initialize `x0` → `p0` at reset, and `p0` is **never
  placed on the free list**. This is why Decision 4 reads 128 physical / 96 free / 32 arch.
  Invisible until a test fails mysteriously.
- **Compiler flags at Step 26.** The `default:` arm traps any opcode outside RV64IM. A
  legal `fence` or `fadd` would land there. GCC must be told `-march=rv64imac` or valid code
  will trap mysteriously.
- **LLC associativity** (8-way assumed, 16-way TBD at Step 22), **accelerator scratchpad size**
  (Step 32), **GPU memory budget and cache line size** (GPU phase) all remain open.

---

## Repo conventions

### Structure

```
rtl/cpu/{fetch,decode,rename,issue,execute,commit,top}
rtl/cache/{l1-icache,l1-dcache,l2-cache,llc}
rtl/interconnect/axi4
rtl/accelerator/systolic-array
rtl/peripherals/{uart,timer,gpio,spi,plic}
rtl/memory/{mem-controller,boot-rom}
tb/{common,cpu/*,cache/*,interconnect,accelerator,peripherals,system}
sw/{boot,drivers,accel-api,tests}
docs/{decisions,diagrams,CLAUDE.md}
```

### Naming — strict

**kebab-case for all files and directories.** Letters, numbers, hyphens only. Underscores are
allowed *inside* SystemVerilog/C identifiers, never in filenames. Test files under `tb/`,
prefixed `tb-` (SV) or `test-` (Python).

Two logged exceptions, both at language-identifier boundaries, neither amending the rule:
1. SV module/interface identifiers can't contain hyphens, so filename and identifier won't
   match for multi-word names (`axi4-interface.sv` / `axi4_if`). `DECLFILENAME` is suppressed
   project-wide.
2. Python **importable** helpers under `tb/common/` use snake_case, because `from x import y`
   parses `x` as an identifier. cocotb **entry points** stay kebab-case — cocotb loads them
   via `importlib.import_module()`, which takes a string.

### Every `.sv` file starts with

```systemverilog
// ================================================================
// Module  : <module-name>      Project : custom-soc-project
// Author  : <name>             Date    : YYYY-MM-DD
// Description : <1–2 sentences>
// Dependencies: <modules this instantiates>
// ================================================================
```

---

## Build and tooling

**Verilator 5.048, built from source.** The apt-get version (5.020) is too old for cocotb,
which needs 5.036+. CI builds from source to match local.

**cocotb 2.0.1.** Note `TOPLEVEL_LANG = verilog` in cocotb Makefiles even for `.sv` sources —
a cocotb quirk, not a bug.

### Lint one file at a time

Verilator treats every module not instantiated by another as a top-level module, so linting
several standalone files in one invocation triggers **MULTITOP**. Until `soc-top.sv` exists,
every block is its own top.

```make
lint:
	@for f in $(RTL_SRCS); do \
		echo "Linting $$f"; \
		verilator --lint-only -Wall -Wno-DECLFILENAME $$f || exit 1; \
	done
```

`$$f` escapes the `$` so Make passes it to the shell. `|| exit 1` stops at the first failure.
Linting each block in isolation is also more correct for standalone IP.

Single-file check while iterating:
```bash
verilator --lint-only -Wall -Wno-DECLFILENAME rtl/cpu/decode/decode.sv
```

### Other Makefile rules learned the hard way

- **Auto-discovery, never manual file lists.** `$(shell find rtl -name '*.sv')` for sources;
  `$(dir $(wildcard tb/*/*/Makefile))` for testbench directories. Keying discovery on
  **Makefile presence** (not directory existence) means helper dirs can't be mistaken for
  testbenches.
- **`.PHONY: sim` is required** — `sim` collides with the `sim/` directory, so make reports
  "up to date" and silently does nothing.
- **`$(CURDIR)`, never `$(PWD)`.** Sim subprocesses may run from a different working
  directory, so relative paths silently miss. `PWD` is inherited from the shell and unreliable.
- **`export PYTHONPATH := $(CURDIR)/tb/common:$(PYTHONPATH)`.** `export` pushes it into every
  recipe subprocess — cocotb's Python is launched several layers down by the Verilator
  harness, so a plain Make variable wouldn't reach it. `:=` expands immediately so repeated
  includes don't re-append.
- **`RESET_VECTOR` is defined once** in the Makefile and flows to Verilator (`-G`) and to
  Python (via environment). One definition, two consumers, no drift.

---

## Git discipline

**GitHub Flow.** `main` is always working and sim-passing. One feature branch per IP block
(`feature/cpu-fetch`, `feature/cpu-decode`). PR → review → merge. No direct commits to `main`.
**Create the branch before the first commit** — `git switch -c <branch>` first.

**Commit format:** `<block>: <imperative>` — e.g. `cpu/fetch: add PC register and next-PC mux`.
Split fat commits into logical units.

> ### ⚠ Verify merge claims against git before recording them
>
> `docs/CLAUDE.md` asserted "Step 6 merged to `main`, CI green" for a month while the work sat
> unmerged on `feature/cpu-fetch` and `main` was still at the Step 5 commit. The result: a
> stale `Makefile` in the working tree, a decode branch based on the wrong parent, and a
> session spent on recovery.
>
> **Before writing that anything is merged, run `git log --oneline -1 main` and confirm.**

**Recovery pattern if it happens again:**
```bash
git merge --no-ff <branch> -m "Merge Step N: ..."   # --no-ff preserves the branch structure
git switch <dependent-branch>
git rebase main
git push --force-with-lease origin <dependent-branch>
```
During a rebase, `--theirs` refers to the commit being replayed, not the base — the sides are
inverted from what you'd expect. `--force-with-lease` refuses if someone else pushed.

**CI on every PR:** Verilator `--lint-only` per `.sv` file; cocotb sim for modified blocks;
pass/fail summary. What CI is actually buying: a clean-machine check independent of local
toolchain state (the 5.020-vs-5.048 trap), mechanical enforcement of always-green `main`,
regression detection that compounds (near-zero value today, enormous by Phase 3 when a
Step 17 CDB change silently breaks Step 10 rename), and a visible portfolio artifact.

---

## Testbench discipline (cocotb)

1. **Timing loop:** drive inputs → `await RisingEdge(dut.clk)` → `await Timer(1, units="ns")`
   → read/assert → drive next. `RisingEdge` resumes **before** nonblocking assignments land,
   so an immediate read returns the stale pre-edge value.
2. **`always_ff` samples inputs as they were going into the edge**, so stimulus must be driven
   *before* the await, not after.
3. **Sync vs. async reset** is determined entirely by whether `rst` appears in the sensitivity
   list as its own trigger.
4. **False-green priority trap:** a priority test proves nothing if the DUT already holds the
   expected value going in. Insert a settling cycle with all signals deasserted between
   priority cases so each test transitions to a *different* value.
5. **Drive every input explicitly** at the top of each test block rather than inheriting state
   from the previous one.
6. **Prove the harness before scaling out.** 3–4 cases first, expand only once they pass.

### Verification roadmap

- **cocotb** for everything through Step 42.
- **UVM** post-summer at the earliest. **Verilator does not support it** — UVM needs the full
  class/constraint solver, a commercial-simulator feature (Questa, VCS, Xcelium). Also too
  heavyweight for a decoder; the realistic entry point is a block where constrained-random
  genuinely beats directed tests, like cache coherency or the AXI4 crossbar. Worth knowing for
  interviews regardless.
- **SystemC** — not used. Python golden models in cocotb serve the same role.
- **DPI / Spike co-simulation** at Step 26. The standard way to verify a core and the thing
  that separates "my testbenches pass" from "my CPU is correct." cocotb may make hand-written
  DPI unnecessary.

---

## Pipeline frame (every step slots into this)

**Front end — in order, 4-wide:** Fetch (6) → Decode (7) → Rename (10) → Dispatch.
Rename is where WAR and WAW hazards cease to exist; only true RAW dependencies survive.

**Out-of-order core:** Issue (12) → Execute (13–16) → Writeback/CDB (17).
Program order ends at issue. The CDB broadcast *is* the wakeup.

**Back end — in order again:** Commit/retire (18), from the ROB **head**.

**Complete ≠ retire.** An instruction *completes* when its result lands on the CDB (out of
order). It *retires* when every older instruction has retired first (in order). The ROB entry
sits marked-done in between, and that gap **is** the speculation window. "Commit" and "retire"
are the same event under two names.

### Why branches need dedicated hardware in fetch and loads don't

Both compute an address with an adder; the symmetry ends there.

- A **load's** address flows **forward** — the LSU hands it to the data cache. Ordinary
  dataflow: the consumer is downstream of the producer.
- A **branch's** target flows **backward** — it's the address of an *instruction*, and the only
  consumer of instruction addresses is fetch, which sits upstream. Feedback paths are the only
  reason a stage needs ports carrying information that originates later in the pipeline.
  `flush_target` and `branch_redirect_target` are the two backward edges so far.

**And fetch can't wait.** It needs a PC every cycle, but the branch sits in a reservation
station until its operands arrive — resolve latency is unbounded. Stalling would idle fetch
every ~5 instructions, drain the RSs, never fill the ROB, and degrade the OoO machine to
in-order throughput. That's what a branch *predictor* is for; Decision 5 exists precisely
because stalling isn't an option. (Note `stall` on `fetch.sv` is the memory-not-ready
placeholder for Step 19, not a branch mechanism.)

**Why stores don't need the same treatment.** Stores are equally speculative, but their
speculation is **contained by deferral** — the store queue holds the write and releases it only
at commit, which never happens for a squashed instruction. That's what `mem_write` is for. A
branch's speculation *cannot* be contained, because fetch already acted on it and pulled real
instructions into the machine.

**Hence two ports, not one:** *redirect* resumes fetch at the correct PC; *flush* squashes
every younger in-flight instruction and rolls speculative state back. The second is the hard
part — squashed instructions already consumed rename tags and ROB entries, so tags must return
to the free list and the map table must be restored, or you leak physical registers and
corrupt mappings. Step 18.

---

## Execution model — bare metal

No OS, no filesystem, no virtual memory, no process abstraction. One program at one fixed
address, running alone. `0x8000_0000` in the program *is* physical `0x8000_0000` on the DDR3.

**The address space is a numbered array of bytes.** What responds to an address depends
entirely on the range — that's what the Decision 12a memory map is, a wiring plan for the
crossbar's address decoder. `uart_putc` is a store to `0x1000_0000`: the same store instruction
as writing a global, different address.

**Boot differs by target.** On FPGA, DRAM is uninitialized at power-on (DDR3 not trained), so
the reset vector is the boot ROM at `0x0000_0000`, which initializes the memory controller,
pulls the binary off SD over SPI, writes it to DRAM, and jumps to `0x8000_0000`. In sim, the
testbench pre-loads the ELF into a behavioral DRAM model, so the reset vector *is*
`0x8000_0000`. The application entry point is `0x8000_0000` in both cases. `RESET_VECTOR` is
the parameter that carries the difference.

**`boot.S` (Step 37) does exactly three things,** because C cannot run until they're done: set
SP to top of RAM, zero `.bss`, `jal main`. C assumes a working stack and assumes uninitialized
globals are zero; neither is true at power-on.

**Linux would additionally need** an MMU (page-table walker + TLB), S-mode privilege
separation (this design is M-mode only), and then filesystems, scheduling, `fork`, demand
paging — all software on those primitives. None are in the 42 steps.

---

## Key references

| Topic | Source |
|---|---|
| **RISC-V encodings** | **Unprivileged ISA spec Ch. 24 — the lookup table for Step 7** |
| Computer architecture | Patterson & Hennessy, *Computer Organization & Design: RISC-V Edition* |
| Cache coherency | Nagarajan et al., *Primer on Memory Consistency & Cache Coherence* |
| AXI4 | ARM AMBA AXI4 spec + ZipCPU.com |
| TAGE | Seznec 2006 |
| Reference OoO | EECS470 (Michigan) — 3-wide RV32IM, 4 students, 6 weeks, no AI tools |
| Verification | cocotb.org |
| Tapeout | Tiny Tapeout docs + Zero-to-ASIC |

---

*Maintained alongside `docs/CLAUDE.md`. When a decision is made or a step completes, update
both — and verify repo state against `git log` before recording anything as done.*
