module pipeline_top #(parameter MEMFILE = "programs/cpu_add.hex") (
    input clk, rst,
`ifdef FIR_DUAL
    input reuse27,
`endif

    output req_valid, req_write,
    output [31:0] req_addr, req_wdata,
    input req_ready, rsp_valid,
    input [31:0] rsp_data
);
    // Internal wire declarations
    wire PCSrcE, RegWriteW, RegWriteE, RegWriteM, ALUSrcE, MemWriteE, MemWriteM, BranchE, JumpE;
    wire [1:0] ResultSrcE, ResultSrcW, ResultSrcM, ForwardAE, ForwardBE;
    wire [2:0] ALUControlE;
    wire [4:0] RDW, RD_E, RD_M, RD_W, RS1_E, RS2_E, RS1_E_H, RS2_E_H, RD_W_W;
    wire [31:0] PCTargetE, InstrD, PCD, PCPlus4D, PCPlus4E, PCPlus4M, PCPlus4W, ResultW, RD1_E, RD2_E, Imm_Ext_E, PCE;
    wire [31:0] ALUResultM, ALUResultM_E, ALUResultW, WriteDataM, ReadDataW;

    wire loadM = ResultSrcM == 2'b01;
    // Capture a load before forwarding it into EX. The SRAM bank mux and the
    // execute-stage adder then belong to different timing paths.
    reg load_returned;
    reg [31:0] load_value;
    always @(posedge clk) begin
        load_returned <= rst && loadM && rsp_valid;
        if (loadM && rsp_valid) load_value <= rsp_data;
    end
    wire advance = !(loadM || MemWriteM) || (MemWriteM && rsp_valid) || load_returned;
    // Advance is combinational. Keep it off the FDRE synchronous reset pins.
    (* EXTRACT_RESET = "no" *) reg issued, wb_retired;
    wire jalrE;
    assign req_valid = rst && (loadM || MemWriteM) && !issued;
    assign req_write = MemWriteM;
    assign req_addr = ALUResultM;
    assign req_wdata = WriteDataM;
    // Keep the WB value available for forwarding during a stall, retire it once.
    always @(posedge clk) begin
        if (!rst || advance) begin
            issued <= 0;
            wb_retired <= 0;
        end else begin
            if (req_valid && req_ready) issued <= 1;
            wb_retired <= 1;
        end
    end
    wire [31:0] forwardM = loadM ? load_value :
                            ResultSrcM == 2'b10 ? PCPlus4M : ALUResultM;

    // Instantiate pipeline stages
    fetch_cycle #(.MEMFILE(MEMFILE)) fetch (
`ifdef FIR_DUAL
        .reuse27(reuse27),
`endif

        .enable(advance),
        .clk(clk), 
        .rst(rst), 
        .PCSrcE(PCSrcE), 
        .PCTargetE(PCTargetE), 
        .InstrD(InstrD), 
        .PCD(PCD), 
        .PCPlus4D(PCPlus4D)
    );

    decode_cycle decode (
        .enable(advance), .jalrE(jalrE),
        .clk(clk), 
        .rst(rst),  
        .InstrD(PCSrcE ? 32'b0 : InstrD),
        .PCD(PCD),
        .PCPlus4D(PCPlus4D), 
        .RegWriteW(RegWriteW && !wb_retired), 
        .RDW(RD_W), 
        .ResultW(ResultW), 
        .RegWriteE(RegWriteE), 
        .ALUSrcE(ALUSrcE), 
        .MemWriteE(MemWriteE), 
        .ResultSrcE(ResultSrcE), 
        .BranchE(BranchE), 
        .ALUControlE(ALUControlE), 
        .RD1_E(RD1_E), 
        .RD2_E(RD2_E), 
        .Imm_Ext_E(Imm_Ext_E), 
        .RD_E(RD_E), 
        .PCE(PCE), 
        .RS1_E(RS1_E), 
        .RS2_E(RS2_E),
        .PCPlus4E(PCPlus4E),
        .JumpE(JumpE)
    );

    execute_cycle execute (
        .enable(advance), .jalrE(jalrE),
        .clk(clk), 
        .rst(rst), 
        .ALUSrcE(ALUSrcE), 
        .MemWriteE(MemWriteE), 
        .MemWriteM(MemWriteM),
        .RegWriteE(RegWriteE),
        .RegWriteM(RegWriteM),
        .BranchE(BranchE), 
        .JumpE(JumpE),
        .ALUControlE(ALUControlE), 
        .RD1_E(RD1_E), 
        .RD2_E(RD2_E), 
        .RD_M(RD_M),
        .Imm_Ext_E(Imm_Ext_E), 
        .RD_E(RD_E), 
        .RS1_E(RS1_E), 
        .RS2_E(RS2_E),
        .ForwardAE(ForwardAE), 
        .ForwardBE(ForwardBE), 
        .PCTargetE(PCTargetE), 
        .PCSrcE(PCSrcE),
        .ALUResultM(ALUResultM),
        .ALUResultM_E(forwardM), 
        .WriteDataM(WriteDataM),
        .PCE(PCE),
        .PCPlus4E(PCPlus4E),
        .PCPlus4M(PCPlus4M),
        .ResultSrcE(ResultSrcE),
        .ResultSrcM(ResultSrcM),
        .ResultW(ResultW),
        .RS1_E_H(RS1_E_H),
        .RS2_E_H(RS2_E_H)
    );

    memory_cycle memory (
        .advance(advance), .read_data(load_value),
        .clk(clk), 
        .rst(rst), 
        .MemWriteM(MemWriteM), 
        .RegWriteM(RegWriteM),
        .RegWriteW(RegWriteW),
        .ResultSrcM(ResultSrcM),
        .ResultSrcW(ResultSrcW),
        .ALUResultM(ALUResultM),
        .ALUResultW(ALUResultW),
        .WriteDataM(WriteDataM), 
        .ReadDataW(ReadDataW),
        .RD_M(RD_M),
        .RD_W(RD_W),
        .PCPlus4M(PCPlus4M),
        .PCPlus4W(PCPlus4W)
    );

    writeback_cycle writeback (
        .clk(clk), 
        .rst(rst), 
        .ReadDataW(ReadDataW), 
        .ResultW(ResultW), 
        .RegWriteW(RegWriteW),
        .ALUResultW(ALUResultW),
        .PCPlus4W(PCPlus4W),
        .RD_W(RD_W),
        .ResultSrcW(ResultSrcW)
    );

    hazard_unit hazard (
        .rst(rst),
        .RS1_E(RS1_E_H), 
        .RS2_E(RS2_E_H), 
        .ForwardAE(ForwardAE), 
        .ForwardBE(ForwardBE), 
        .RD_M(RD_M), 
        .RegWriteW(RegWriteW),
        .RegWriteM(RegWriteM),
        .RD_W(RD_W)
    );
endmodule
