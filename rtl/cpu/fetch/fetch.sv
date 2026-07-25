// ================================================================
// Module  : fetch            Project : custom-soc-project
// Author  : Aashrith         Date    : 2026-07-16
// Description : Fetch stage — PC register, PC+4 default, stall/
//               branch-redirect/flush handling.
// Dependencies: none
// ================================================================

module fetch #(
    parameter int ADDR_WIDTH = 32, 
    parameter logic [ADDR_WIDTH-1:0] RESET_VECTOR = '0
) (
    input logic clk,
    input logic rst, 
    input logic flush_valid,
    input logic [ADDR_WIDTH-1:0] flush_target,
    input logic branch_redirect_valid,
    input logic [ADDR_WIDTH-1:0] branch_redirect_target,
    input logic stall,
    output logic [ADDR_WIDTH-1:0] pc
);

    always_ff @ (posedge clk) begin
        if (rst)
            pc <= RESET_VECTOR;

        else if (flush_valid)
            pc <= flush_target;

        else if (branch_redirect_valid)
            pc <= branch_redirect_target;

        else if (stall)    
            pc <= pc;
        else 
            pc <= pc + 4;
    end 

endmodule
