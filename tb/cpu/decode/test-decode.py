# ================================================================
# Testbench : test-decode         Project : custom-soc-project
# Description : cocotb testbench for the decode stage. decode is
#               purely combinational -- no clock, no reset. Each
#               case drives an instruction word, lets the logic
#               settle, and checks the control bundle.
# DUT         : rtl/cpu/decode/decode.sv
# ================================================================

import cocotb
from cocotb.triggers import Timer

SETTLE_NS = 1  # let combinational logic settle before reading

# ---------------------------------------------------------------
# Enum values. Verilator exposes enum ports as plain vectors, so
# these must match the DECLARATION ORDER in decode.sv -- members
# auto-number from 0. If an enum is reordered, update this block.
# ---------------------------------------------------------------
FU_ALU, FU_MUL, FU_BRANCH, FU_LSU = range(4)

(ALU_ADD, ALU_SUB, ALU_SLL, ALU_SLT, ALU_SLTU, ALU_XOR, ALU_SRL,
 ALU_SRA, ALU_OR, ALU_AND, ALU_PASS_B, ALU_ADDW, ALU_SUBW,
 ALU_SLLW, ALU_SRLW, ALU_SRAW, ALU_INVALID) = range(17)

MEM_BYTE, MEM_HALF, MEM_WORD, MEM_DOUBLE = range(4)

(MUL_MUL, MUL_MULH, MUL_MULHSU, MUL_MULHU, MUL_DIV, MUL_DIVU,
 MUL_REM, MUL_REMU, MUL_MULW, MUL_DIVW, MUL_DIVUW, MUL_REMW,
 MUL_REMUW, MUL_INVALID) = range(14)

(BR_EQ, BR_NE, BR_LT, BR_GE, BR_LTU, BR_GEU, BR_JAL, BR_JALR,
 BR_INVALID) = range(9)

# Opcodes (RISC-V Unprivileged ISA Ch. 24)
OP_LOAD, OP_IMM, OP_AUIPC, OP_IMM_32 = 0x03, 0x13, 0x17, 0x1B
OP_STORE, OP_REG, OP_LUI, OP_REG_32 = 0x23, 0x33, 0x37, 0x3B
OP_BRANCH, OP_JALR, OP_JAL = 0x63, 0x67, 0x6F

MASK64 = (1 << 64) - 1


# ---------------------------------------------------------------
# Instruction encoders. Each packs fields into the 32-bit word per
# its format. Written independently of the DUT so a shared
# misunderstanding of the encoding can't cancel out.
# ---------------------------------------------------------------
def r_type(opcode, rd, funct3, rs1, rs2, funct7):
    return ((funct7 & 0x7F) << 25 | (rs2 & 0x1F) << 20 | (rs1 & 0x1F) << 15
            | (funct3 & 0x7) << 12 | (rd & 0x1F) << 7 | opcode)


def i_type(opcode, rd, funct3, rs1, imm):
    return ((imm & 0xFFF) << 20 | (rs1 & 0x1F) << 15
            | (funct3 & 0x7) << 12 | (rd & 0x1F) << 7 | opcode)


def s_type(opcode, funct3, rs1, rs2, imm):
    imm &= 0xFFF
    return ((imm >> 5) << 25 | (rs2 & 0x1F) << 20 | (rs1 & 0x1F) << 15
            | (funct3 & 0x7) << 12 | (imm & 0x1F) << 7 | opcode)


def b_type(opcode, funct3, rs1, rs2, imm):
    # imm is a byte offset; bit 0 is not encoded (always even)
    imm &= 0x1FFF
    return (((imm >> 12) & 0x1) << 31 | ((imm >> 5) & 0x3F) << 25
            | (rs2 & 0x1F) << 20 | (rs1 & 0x1F) << 15
            | (funct3 & 0x7) << 12 | ((imm >> 1) & 0xF) << 8
            | ((imm >> 11) & 0x1) << 7 | opcode)


def u_type(opcode, rd, imm20):
    return ((imm20 & 0xFFFFF) << 12 | (rd & 0x1F) << 7 | opcode)


def j_type(opcode, rd, imm):
    imm &= 0x1FFFFF
    return (((imm >> 20) & 0x1) << 31 | ((imm >> 1) & 0x3FF) << 21
            | ((imm >> 11) & 0x1) << 20 | ((imm >> 12) & 0xFF) << 12
            | (rd & 0x1F) << 7 | opcode)


# ---------------------------------------------------------------
async def check(dut, instr, name, **expected):
    """Drive one instruction word and assert only the named fields."""
    dut.instruction.value = instr
    await Timer(SETTLE_NS, units="ns")

    for field, want in expected.items():
        got = int(getattr(dut, field).value)
        if field == "imm":
            want &= MASK64
        assert got == want, (
            f"{name} (instr=0x{instr:08x}): {field} = {got} "
            f"(0x{got:x}), expected {want} (0x{want:x})"
        )


# ===============================================================
# 1. Harness smoke test -- four representative instructions, one
#    per major format. Proves the encoders, the enum values, and
#    the cocotb plumbing all agree before scaling out.
# ===============================================================
@cocotb.test()
async def test_smoke_four_formats(dut):
    """add / addi / sd / beq -- one per format."""

    # add x5, x6, x7  (R-type)
    await check(dut, r_type(OP_REG, 5, 0b000, 6, 7, 0b0000000), "add",
                rs1=6, rs2=7, rd=5, reg_write=1, mem_write=0, is_branch=0,
                alu_src=0, fu_select=FU_ALU, alu_op=ALU_ADD,
                mul_op=MUL_INVALID, branch_op=BR_INVALID)

    # addi x5, x6, 100  (I-type)
    await check(dut, i_type(OP_IMM, 5, 0b000, 6, 100), "addi",
                rs1=6, rd=5, reg_write=1, alu_src=1, imm=100,
                fu_select=FU_ALU, alu_op=ALU_ADD)

    # sd x7, 24(x6)  (S-type) -- no rd, writes memory
    await check(dut, s_type(OP_STORE, 0b011, 6, 7, 24), "sd",
                rs1=6, rs2=7, reg_write=0, mem_write=1, alu_src=1,
                imm=24, fu_select=FU_LSU, mem_size=MEM_DOUBLE,
                alu_op=ALU_INVALID)

    # beq x5, x6, +16  (B-type) -- no rd, no register write
    await check(dut, b_type(OP_BRANCH, 0b000, 5, 6, 16), "beq",
                rs1=5, rs2=6, reg_write=0, is_branch=1, imm=16,
                fu_select=FU_BRANCH, branch_op=BR_EQ,
                alu_op=ALU_INVALID)


# ===============================================================
# 2. x0 suppression -- add x0, x1, x2 is a compiler-emitted NOP.
#    Asserting reg_write would burn a rename tag and corrupt the
#    map table by pointing x0 at a non-zero physical register.
# ===============================================================
@cocotb.test()
async def test_x0_write_suppressed(dut):
    """reg_write must be low whenever rd == x0."""
    await check(dut, r_type(OP_REG, 0, 0b000, 1, 2, 0), "add x0",
                rd=0, reg_write=0, alu_op=ALU_ADD)
    await check(dut, i_type(OP_IMM, 0, 0b000, 0, 0), "nop (addi x0,x0,0)",
                rd=0, reg_write=0, alu_op=ALU_ADD)
    await check(dut, j_type(OP_JAL, 0, 16), "jal x0 (plain jump)",
                rd=0, reg_write=0, is_branch=1, branch_op=BR_JAL)
    # Contrast: same instruction with a real rd does write.
    await check(dut, r_type(OP_REG, 1, 0b000, 1, 2, 0), "add x1",
                rd=1, reg_write=1)


# ===============================================================
# 3. Immediates -- the one field that is real computed logic.
#    Negative values are where sign-extension bugs hide, and
#    B/J-type bits are both split and reordered.
# ===============================================================
@cocotb.test()
async def test_immediates_all_formats(dut):
    """Sign extension and bit gathering across all five formats."""

    # I-type, negative. Zero-extending -1 would give 4095.
    await check(dut, i_type(OP_IMM, 5, 0b000, 6, -1), "addi -1", imm=-1)
    await check(dut, i_type(OP_IMM, 5, 0b000, 6, -2048), "addi min", imm=-2048)
    await check(dut, i_type(OP_IMM, 5, 0b000, 6, 2047), "addi max", imm=2047)

    # S-type: split across [31:25] and [11:7]
    await check(dut, s_type(OP_STORE, 0b011, 6, 7, -8), "sd -8", imm=-8)
    await check(dut, s_type(OP_STORE, 0b011, 6, 7, 2047), "sd max", imm=2047)

    # B-type: split AND reordered, bit 0 implicit
    await check(dut, b_type(OP_BRANCH, 0b000, 5, 6, -16), "beq -16", imm=-16)
    await check(dut, b_type(OP_BRANCH, 0b000, 5, 6, 4094), "beq max", imm=4094)
    await check(dut, b_type(OP_BRANCH, 0b000, 5, 6, -4096), "beq min", imm=-4096)

    # U-type: 20 bits shifted up 12, sign-extended to 64 in RV64
    await check(dut, u_type(OP_LUI, 5, 0x12345), "lui +", imm=0x12345000)
    # Top bit set -> negative after sign extension, not a big positive
    await check(dut, u_type(OP_LUI, 5, 0x80000), "lui neg",
                imm=-0x80000000)

    # J-type: the most scrambled encoding
    await check(dut, j_type(OP_JAL, 1, 16), "jal +16", imm=16)
    await check(dut, j_type(OP_JAL, 1, -16), "jal -16", imm=-16)
    await check(dut, j_type(OP_JAL, 1, 0xFFFFE), "jal large", imm=0xFFFFE)
    await check(dut, j_type(OP_JAL, 1, -(1 << 20)), "jal min",
                imm=-(1 << 20))


# ===============================================================
# 4. The RV64 shift-amount asymmetry. 64-bit shifts need a 6-bit
#    shamt, which eats into funct7 from below -- so srai is
#    discriminated by instruction[31:26]. W-form shifts use a
#    5-bit shamt, so sraiw uses all 7 bits of [31:25]. Two lines
#    in the RTL that look identical test different widths.
# ===============================================================
@cocotb.test()
async def test_rv64_shift_asymmetry(dut):
    """srai vs srli (6-bit shamt) and sraiw vs srliw (5-bit)."""

    # srli x5, x6, 1  -- upper bits 0000000
    await check(dut, i_type(OP_IMM, 5, 0b101, 6, 1), "srli", alu_op=ALU_SRL)
    # srai x5, x6, 1  -- instruction[31:26] = 010000
    await check(dut, i_type(OP_IMM, 5, 0b101, 6, (0b010000 << 6) | 1),
                "srai", alu_op=ALU_SRA)
    # srai with shamt 63 -- uses the 6th shamt bit, must still decode SRA
    await check(dut, i_type(OP_IMM, 5, 0b101, 6, (0b010000 << 6) | 63),
                "srai shamt=63", alu_op=ALU_SRA)
    # srli with shamt 63 -- the 6th bit set must NOT look like SRA
    await check(dut, i_type(OP_IMM, 5, 0b101, 6, 63),
                "srli shamt=63", alu_op=ALU_SRL)

    # W-forms: 5-bit shamt, funct7 is the full discriminator
    await check(dut, i_type(OP_IMM_32, 5, 0b101, 6, 1), "srliw",
                alu_op=ALU_SRLW)
    await check(dut, i_type(OP_IMM_32, 5, 0b101, 6, (0b0100000 << 5) | 1),
                "sraiw", alu_op=ALU_SRAW)
    await check(dut, i_type(OP_IMM_32, 5, 0b000, 6, 5), "addiw",
                alu_op=ALU_ADDW, alu_src=1)

    # R-type shifts for contrast
    await check(dut, r_type(OP_REG, 5, 0b101, 6, 7, 0b0000000), "srl",
                alu_op=ALU_SRL)
    await check(dut, r_type(OP_REG, 5, 0b101, 6, 7, 0b0100000), "sra",
                alu_op=ALU_SRA)
    await check(dut, r_type(OP_REG, 5, 0b000, 6, 7, 0b0100000), "sub",
                alu_op=ALU_SUB)
    await check(dut, r_type(OP_REG_32, 5, 0b000, 6, 7, 0b0100000), "subw",
                alu_op=ALU_SUBW)


# ===============================================================
# 5. M extension -- same opcode as add/sub; only funct7 == 1
#    routes to the multiply unit. Must set fu_select AND leave
#    alu_op INVALID, or the ALU would see a stale operation.
# ===============================================================
@cocotb.test()
async def test_m_extension_routing(dut):
    """funct7 == 0000001 routes OP_REG to FU_MUL."""
    muls = [(0b000, MUL_MUL), (0b001, MUL_MULH), (0b010, MUL_MULHSU),
            (0b011, MUL_MULHU), (0b100, MUL_DIV), (0b101, MUL_DIVU),
            (0b110, MUL_REM), (0b111, MUL_REMU)]
    for funct3, want in muls:
        await check(dut, r_type(OP_REG, 5, funct3, 6, 7, 0b0000001),
                    f"M funct3={funct3:03b}",
                    fu_select=FU_MUL, mul_op=want, alu_op=ALU_INVALID,
                    reg_write=1, alu_src=0)

    # W-form M instructions. Note 001/010/011 do NOT exist (no mulhw).
    for funct3, want in [(0b000, MUL_MULW), (0b100, MUL_DIVW),
                         (0b101, MUL_DIVUW), (0b110, MUL_REMW),
                         (0b111, MUL_REMUW)]:
        await check(dut, r_type(OP_REG_32, 5, funct3, 6, 7, 0b0000001),
                    f"MW funct3={funct3:03b}",
                    fu_select=FU_MUL, mul_op=want, alu_op=ALU_INVALID)

    # mulhw does not exist -- must fall through to INVALID
    await check(dut, r_type(OP_REG_32, 5, 0b001, 6, 7, 0b0000001),
                "mulhw (illegal)", mul_op=MUL_INVALID)


# ===============================================================
# 6. Loads and stores. The LSU is fixed-function (base + offset is
#    RV64's only addressing mode), so alu_op stays INVALID -- that
#    is an assertion, not a don't-care. mem_unsigned is load-only.
# ===============================================================
@cocotb.test()
async def test_loads_and_stores(dut):
    """mem_size / mem_unsigned decode, and ALU_INVALID on the LSU."""
    loads = [(0b000, MEM_BYTE, 0), (0b001, MEM_HALF, 0),
             (0b010, MEM_WORD, 0), (0b011, MEM_DOUBLE, 0),
             (0b100, MEM_BYTE, 1), (0b101, MEM_HALF, 1),
             (0b110, MEM_WORD, 1)]
    for funct3, size, unsigned in loads:
        await check(dut, i_type(OP_LOAD, 5, funct3, 6, 8),
                    f"load funct3={funct3:03b}",
                    rd=5, rs1=6, reg_write=1, mem_write=0, alu_src=1,
                    imm=8, fu_select=FU_LSU, mem_size=size,
                    mem_unsigned=unsigned, alu_op=ALU_INVALID)

    # ldu does not exist -- a 64-bit load fills the register, so
    # signed and unsigned are the same operation.
    await check(dut, i_type(OP_LOAD, 5, 0b111, 6, 8), "ldu (illegal)",
                mem_size=MEM_DOUBLE)

    for funct3, size in [(0b000, MEM_BYTE), (0b001, MEM_HALF),
                         (0b010, MEM_WORD), (0b011, MEM_DOUBLE)]:
        await check(dut, s_type(OP_STORE, funct3, 6, 7, 16),
                    f"store funct3={funct3:03b}",
                    reg_write=0, mem_write=1, fu_select=FU_LSU,
                    mem_size=size, alu_op=ALU_INVALID,
                    mem_unsigned=0)  # don't-care: pinned to its default


# ===============================================================
# 7. Branches and jumps -- all six conditions plus JAL/JALR.
# ===============================================================
@cocotb.test()
async def test_branches_and_jumps(dut):
    """branch_op for every conditional form, plus the two jumps."""
    for funct3, want in [(0b000, BR_EQ), (0b001, BR_NE), (0b100, BR_LT),
                         (0b101, BR_GE), (0b110, BR_LTU), (0b111, BR_GEU)]:
        await check(dut, b_type(OP_BRANCH, funct3, 5, 6, 32),
                    f"branch funct3={funct3:03b}",
                    is_branch=1, reg_write=0, fu_select=FU_BRANCH,
                    branch_op=want, alu_op=ALU_INVALID)

    # funct3 010/011 are not branch conditions
    await check(dut, b_type(OP_BRANCH, 0b010, 5, 6, 32), "branch illegal",
                branch_op=BR_INVALID)

    # jal x1, +32 -- writes the return address, so reg_write is high
    await check(dut, j_type(OP_JAL, 1, 32), "jal",
                rd=1, reg_write=1, is_branch=1, fu_select=FU_BRANCH,
                branch_op=BR_JAL, imm=32)

    # jalr x1, 0(x6)
    await check(dut, i_type(OP_JALR, 1, 0b000, 6, 0), "jalr",
                rd=1, rs1=6, reg_write=1, is_branch=1, alu_src=1,
                fu_select=FU_BRANCH, branch_op=BR_JALR)


# ===============================================================
# 8. Upper immediates. lui's result IS the immediate, so the ALU
#    passes operand B through untouched. auipc is a real add.
# ===============================================================
@cocotb.test()
async def test_upper_immediates(dut):
    """lui -> ALU_PASS_B, auipc -> ALU_ADD."""
    await check(dut, u_type(OP_LUI, 5, 0x12345), "lui",
                rd=5, reg_write=1, alu_src=1, fu_select=FU_ALU,
                alu_op=ALU_PASS_B, imm=0x12345000, is_branch=0,
                mem_write=0)
    await check(dut, u_type(OP_AUIPC, 5, 0x12345), "auipc",
                rd=5, reg_write=1, alu_src=1, fu_select=FU_ALU,
                alu_op=ALU_ADD, imm=0x12345000)


# ===============================================================
# 9. Illegal instructions. Every op field must read INVALID so the
#    illegal-instruction trap (Decision 11 v1b) has a signal to
#    hook into. A zero default would have produced ALU_ADD here.
# ===============================================================
@cocotb.test()
async def test_illegal_instructions(dut):
    """Unrecognized opcodes produce INVALID on every op field."""
    for instr, name in [(0x00000000, "all zeros"),
                        (0xFFFFFFFF, "all ones"),
                        (0x0000000F, "unused opcode 0x0F"),
                        (0x00000073, "ecall (SYSTEM, not implemented)"),
                        (0x00000053, "OP-FP (F extension, deferred)")]:
        await check(dut, instr, name,
                    alu_op=ALU_INVALID, mul_op=MUL_INVALID,
                    branch_op=BR_INVALID, reg_write=0, mem_write=0,
                    is_branch=0)
