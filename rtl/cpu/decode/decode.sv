// ================================================================
// Module  : decode                Project : custom-soc-project
// Author  : Aashrith Attelli      Date    : 2026-08-10
// Description : Purely combinational RV64IM instruction decoder.
//               Emits the full control bundle so no downstream
//               stage re-reads the raw instruction word.
// Dependencies: none
// ================================================================

typedef enum logic [1:0] {
        FU_ALU,
        FU_MUL, 
        FU_BRANCH,
        FU_LSU
    } fu_select_e;

// ALU operations. One member per distinct hardware behavior,
// add/addi collapse to ALU_ADD; alu_src carries the register-vs-immediate difference.
// ALU_INVALID means "the ALU is not involved": an undecodable instruction, or a
// load/store/branch whose FU is fixed-function and needs no op code.
typedef enum logic [4:0] {
    ALU_ADD,
    ALU_SUB,
    ALU_SLL,
    ALU_SLT,
    ALU_SLTU,
    ALU_XOR,
    ALU_SRL,
    ALU_SRA,
    ALU_OR,
    ALU_AND,
    ALU_PASS_B,   // lui — immediate passes through untouched
    // RV64 W variants: operate on low 32 bits, sign-extend the result back to 64.
    // different hardware behavior, so not collapsible with the 64-bit forms.
    ALU_ADDW,
    ALU_SUBW,
    ALU_SLLW,
    ALU_SRLW,
    ALU_SRAW,
    ALU_INVALID
} alu_op_e;

typedef enum logic [1:0] {
    MEM_BYTE,
    MEM_HALF,
    MEM_WORD,
    MEM_DOUBLE
} mem_size_e;

typedef enum logic [3:0] {
    MUL_MUL,
    MUL_MULH,
    MUL_MULHSU,
    MUL_MULHU,
    MUL_DIV,
    MUL_DIVU,
    MUL_REM,
    MUL_REMU,
    MUL_MULW,
    MUL_DIVW,
    MUL_DIVUW,
    MUL_REMW,
    MUL_REMUW,
    MUL_INVALID
} mul_op_e;

// Branch/jump operation. BR_INVALID means the "branch unit is not involved".
// JAL and JALR are unconditional; the six conditional forms map to funct3.
typedef enum logic [3:0] {
    BR_EQ,
    BR_NE,
    BR_LT,
    BR_GE,
    BR_LTU,
    BR_GEU,
    BR_JAL,
    BR_JALR,
    BR_INVALID
} branch_op_e;



module decode (
    input logic [31:0] instruction,
    output logic [4:0] rs1,
    output logic [4:0] rs2, 
    output logic [4:0] rd, 
    output logic reg_write,
    output logic mem_write, 
    output logic is_branch, 
    output logic alu_src, 
    output logic mem_unsigned,
    output logic [63:0] imm, 
    output fu_select_e fu_select,
    output mem_size_e mem_size,
    output alu_op_e alu_op,
    output mul_op_e mul_op,
    output branch_op_e branch_op
);

    // ---- Opcode constants (RISC-V Unprivileged ISA, Ch. 24) ----
    localparam logic [6:0] OP_LOAD    = 7'b0000011;  // I-type: lb lh lw ld lbu lhu lwu
    localparam logic [6:0] OP_IMM     = 7'b0010011;  // I-type: addi slti sltiu xori ori andi slli srli srai
    localparam logic [6:0] OP_AUIPC   = 7'b0010111;  // U-type
    localparam logic [6:0] OP_IMM_32  = 7'b0011011;  // I-type RV64: addiw slliw srliw sraiw
    localparam logic [6:0] OP_STORE   = 7'b0100011;  // S-type: sb sh sw sd
    localparam logic [6:0] OP_REG     = 7'b0110011;  // R-type: add sub sll slt sltu xor srl sra or and + M
    localparam logic [6:0] OP_LUI     = 7'b0110111;  // U-type
    localparam logic [6:0] OP_REG_32  = 7'b0111011;  // R-type RV64: addw subw sllw srlw sraw + M W-variants
    localparam logic [6:0] OP_BRANCH  = 7'b1100011;  // B-type
    localparam logic [6:0] OP_JALR    = 7'b1100111;  // I-type
    localparam logic [6:0] OP_JAL     = 7'b1101111;  // J-type

    logic [6:0] opcode, funct7;
    logic [2:0] funct3;

    assign opcode = instruction[6:0];
    assign funct3 = instruction[14:12];
    assign funct7 = instruction[31:25];

    // Immediates, gathered per format and sign-extended to XLEN.
    logic signed [63:0] imm_i, imm_s, imm_b, imm_u, imm_j;

    assign imm_i = {{52{instruction[31]}}, instruction[31:20]};
    assign imm_s = {{52{instruction[31]}}, instruction[31:25], instruction[11:7]};
    assign imm_b = {{51{instruction[31]}}, instruction[31], instruction[7],
                    instruction[30:25], instruction[11:8], 1'b0};
    assign imm_u = {{32{instruction[31]}}, instruction[31:12], 12'b0};
    assign imm_j = {{43{instruction[31]}}, instruction[31], instruction[19:12],
                    instruction[20], instruction[30:21], 1'b0};

    always_comb begin
        // ---- Unconditional defaults. Every output assigned on every path,
        // ---- or always_comb stops being combinational and infers a latch.
        rs1          = instruction[19:15];
        rs2          = instruction[24:20];
        rd           = instruction[11:7];
        reg_write    = 1'b0;
        mem_write    = 1'b0;
        is_branch    = 1'b0;
        alu_src      = 1'b0;
        mem_unsigned = 1'b0;
        imm          = '0;
        fu_select    = FU_ALU;
        mem_size     = MEM_DOUBLE;
        alu_op       = ALU_INVALID;
        mul_op       = MUL_INVALID;
        branch_op    = BR_INVALID;

        case (opcode)

            // ---------------- R-type, 64-bit ----------------
            OP_REG: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b0;
                if (funct7 == 7'b0000001) begin   // M extension
                    fu_select = FU_MUL;
                    case (funct3)
                        3'b000: mul_op = MUL_MUL;
                        3'b001: mul_op = MUL_MULH;
                        3'b010: mul_op = MUL_MULHSU;
                        3'b011: mul_op = MUL_MULHU;
                        3'b100: mul_op = MUL_DIV;
                        3'b101: mul_op = MUL_DIVU;
                        3'b110: mul_op = MUL_REM;
                        3'b111: mul_op = MUL_REMU;
                        default: mul_op = MUL_INVALID;
                    endcase
                end else begin
                    fu_select = FU_ALU;
                    case (funct3)
                        3'b000: alu_op = (funct7 == 7'b0100000) ? ALU_SUB : ALU_ADD;
                        3'b001: alu_op = ALU_SLL;
                        3'b010: alu_op = ALU_SLT;
                        3'b011: alu_op = ALU_SLTU;
                        3'b100: alu_op = ALU_XOR;
                        3'b101: alu_op = (funct7 == 7'b0100000) ? ALU_SRA : ALU_SRL;
                        3'b110: alu_op = ALU_OR;
                        3'b111: alu_op = ALU_AND;
                        default: alu_op = ALU_INVALID;
                    endcase
                end
            end

            // ---------------- R-type, 32-bit W variants ----------------
            OP_REG_32: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b0;
                if (funct7 == 7'b0000001) begin   // M extension, W forms
                    fu_select = FU_MUL;
                    case (funct3)
                        3'b000: mul_op = MUL_MULW;
                        3'b100: mul_op = MUL_DIVW;
                        3'b101: mul_op = MUL_DIVUW;
                        3'b110: mul_op = MUL_REMW;
                        3'b111: mul_op = MUL_REMUW;
                        default: mul_op = MUL_INVALID;
                    endcase
                end else begin
                    fu_select = FU_ALU;
                    case (funct3)
                        3'b000: alu_op = (funct7 == 7'b0100000) ? ALU_SUBW : ALU_ADDW;
                        3'b001: alu_op = ALU_SLLW;
                        3'b101: alu_op = (funct7 == 7'b0100000) ? ALU_SRAW : ALU_SRLW;
                        default: alu_op = ALU_INVALID;
                    endcase
                end
            end

            // ---------------- I-type ALU ----------------
            OP_IMM: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b1;
                fu_select = FU_ALU;
                imm       = imm_i;
                case (funct3)
                    3'b000: alu_op = ALU_ADD;
                    3'b010: alu_op = ALU_SLT;
                    3'b011: alu_op = ALU_SLTU;
                    3'b100: alu_op = ALU_XOR;
                    3'b110: alu_op = ALU_OR;
                    3'b111: alu_op = ALU_AND;
                    // Shift-immediates: RV64 shamt is 6 bits, so the discriminator
                    // is instruction[31:26], NOT funct7. imm carries shamt in [5:0].
                    3'b001: alu_op = ALU_SLL;
                    3'b101: alu_op = (instruction[31:26] == 6'b010000) ? ALU_SRA : ALU_SRL;
                    default: alu_op = ALU_INVALID;
                endcase
            end

            // ---------------- I-type ALU, 32-bit W variants ----------------
            OP_IMM_32: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b1;
                fu_select = FU_ALU;
                imm       = imm_i;
                case (funct3)
                    3'b000: alu_op = ALU_ADDW;
                    // W-form shifts use a 5-bit shamt, so funct7 is the discriminator here.
                    3'b001: alu_op = ALU_SLLW;
                    3'b101: alu_op = (instruction[31:25] == 7'b0100000) ? ALU_SRAW : ALU_SRLW;
                    default: alu_op = ALU_INVALID;
                endcase
            end

            // ---------------- Loads ----------------
            OP_LOAD: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b1;
                fu_select = FU_LSU;
                imm       = imm_i;
                alu_op    = ALU_INVALID;   // LSU is fixed-function: always base + offset
                case (funct3)
                    3'b000: begin mem_size = MEM_BYTE;   mem_unsigned = 1'b0; end  // lb
                    3'b001: begin mem_size = MEM_HALF;   mem_unsigned = 1'b0; end  // lh
                    3'b010: begin mem_size = MEM_WORD;   mem_unsigned = 1'b0; end  // lw
                    3'b011: begin mem_size = MEM_DOUBLE; mem_unsigned = 1'b0; end  // ld
                    3'b100: begin mem_size = MEM_BYTE;   mem_unsigned = 1'b1; end  // lbu
                    3'b101: begin mem_size = MEM_HALF;   mem_unsigned = 1'b1; end  // lhu
                    3'b110: begin mem_size = MEM_WORD;   mem_unsigned = 1'b1; end  // lwu
                    default: begin mem_size = MEM_DOUBLE; mem_unsigned = 1'b0; end
                endcase
            end

            // ---------------- Stores ----------------
            OP_STORE: begin
                reg_write = 1'b0;          // no rd — bits [11:7] are imm[4:0]
                mem_write = 1'b1;
                alu_src   = 1'b1;
                fu_select = FU_LSU;
                imm       = imm_s;
                alu_op    = ALU_INVALID;
                case (funct3)
                    3'b000: mem_size = MEM_BYTE;
                    3'b001: mem_size = MEM_HALF;
                    3'b010: mem_size = MEM_WORD;
                    3'b011: mem_size = MEM_DOUBLE;
                    default: mem_size = MEM_DOUBLE;
                endcase
            end

            // ---------------- Conditional branches ----------------
            OP_BRANCH: begin
                reg_write = 1'b0;          // no rd
                is_branch = 1'b1;
                fu_select = FU_BRANCH;
                imm       = imm_b;
                case (funct3)
                    3'b000: branch_op = BR_EQ;
                    3'b001: branch_op = BR_NE;
                    3'b100: branch_op = BR_LT;
                    3'b101: branch_op = BR_GE;
                    3'b110: branch_op = BR_LTU;
                    3'b111: branch_op = BR_GEU;
                    default: branch_op = BR_INVALID;
                endcase
            end

            // ---------------- Jumps ----------------
            OP_JAL: begin
                reg_write = (rd != 5'd0);  // writes PC+4; jal x0 is a plain jump
                is_branch = 1'b1;
                fu_select = FU_BRANCH;
                branch_op = BR_JAL;
                imm       = imm_j;
            end

            OP_JALR: begin
                reg_write = (rd != 5'd0);
                is_branch = 1'b1;
                alu_src   = 1'b1;
                fu_select = FU_BRANCH;
                branch_op = BR_JALR;
                imm       = imm_i;
            end

            // ---------------- Upper immediates ----------------
            OP_LUI: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b1;
                fu_select = FU_ALU;
                alu_op    = ALU_PASS_B;
                imm       = imm_u;
            end

            OP_AUIPC: begin
                reg_write = (rd != 5'd0);
                alu_src   = 1'b1;
                fu_select = FU_ALU;
                alu_op    = ALU_ADD;       // PC + (imm << 12) — PC plumbing is a known gap
                imm       = imm_u;
            end

            default: begin
                // Unrecognized opcode — every field stays at its default,
                // alu_op/mul_op/branch_op all INVALID. Illegal-instruction trap
                // hooks in here at Decision 11 v1b.
            end

        endcase
    end



endmodule 
