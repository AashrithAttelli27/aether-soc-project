// ================================================================
// Module  : axi4_if          Project : custom-soc-project
// Author  : Aashrith         Date    : 2026-07-16
// Description : AXI4 interface bundle — all 5 channels, master/slave modports.
// Dependencies: none
// ================================================================

interface axi4_if #(
    parameter int DATA_WIDTH = 128,
    parameter int ADDR_WIDTH = 32,
    parameter int ID_WIDTH   = 4
);

    // AW channel
    logic [ID_WIDTH-1:0] awid;
    logic [ADDR_WIDTH-1:0] awaddr;
    logic [7:0] awlen;
    logic [2:0] awsize;
    logic [1:0] awburst;
    logic awvalid; 
    logic awready;

    // W channel
    logic [DATA_WIDTH-1:0] wdata;
    logic [(DATA_WIDTH/8)-1:0] wstrb;
    logic wlast;
    logic wvalid;
    logic wready; 

    // B channel
    logic [ID_WIDTH-1:0] bid; 
    logic [1:0] bresp;
    logic bvalid;
    logic bready; 

    // AR channel
    logic [ID_WIDTH-1:0] arid;
    logic [ADDR_WIDTH-1:0] araddr;
    logic [7:0] arlen;
    logic [2:0] arsize;
    logic [1:0] arburst;
    logic arvalid;
    logic arready; 


    // R channel
    logic [ID_WIDTH-1:0] rid; 
    logic [DATA_WIDTH-1:0] rdata;
    logic [1:0] rresp; 
    logic rlast;
    logic rvalid;
    logic rready; 

    modport master (

        output awid, awaddr, awlen, awsize, awburst, awvalid,
               wdata, wstrb, wlast, wvalid,
               bready,
               arid, araddr, arlen, arsize, arburst, arvalid,
               rready, 
               
        input awready, 
              wready, 
              bid, bresp, bvalid,
              arready, 
              rid, rdata, rresp, rlast, rvalid
    );

    modport slave (
        
        output awready,
               wready, 
               bid, bresp, bvalid,
               arready, 
               rid, rdata, rresp, rlast, rvalid,

        input  awid, awaddr, awlen, awsize, awburst, awvalid,
               wdata, wstrb, wlast, wvalid,
               bready,
               arid, araddr, arlen, arsize, arburst, arvalid,
               rready
    );

endinterface
