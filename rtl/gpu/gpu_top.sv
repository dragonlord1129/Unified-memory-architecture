module gpu_top #(parameter MEMFILE = "programs/gpu_add.hex") (
    input  wire clk,
    input  wire rst,
    output wire line_valid, line_write,
    output wire [15:0] line_addr, line_mask, line_read_mask,
    output wire [31:0] line_wdata [0:15],
    input wire line_ready, line_rsp_valid,
    input wire [31:0] line_rdata [0:15],
    output wire done
);

    localparam DATA_WIDTH      = 16;
    localparam NUM_REGS        = 16;
    localparam LANES           = 16;
    localparam LINE_WORDS      = 16;
    localparam OFFSET_BITS     = 4;
    localparam ADDR_WIDTH      = 12;
    localparam NUMBER_OF_WARPS = 4;
    localparam WARP_BITS       = 2;

    genvar i;

    //=====================================================================
    // 1. WARP SCHEDULER
    //=====================================================================
    wire [LINE_WORDS-1:0]          warp_ready_pc;
    wire [LINE_WORDS-1:0]          warp_ready_mask;
    wire [WARP_BITS-1:0] current_warp_id;
    wire [WARP_BITS-1:0] warp_id_to_ms;
    wire                 warp_running;
    wire                 warp_done_all;

    wire [WARP_BITS-1:0] ms_warp_id_to_ws;
    wire                 mem_req_pulse;
    wire                 mem_done;
    wire                 halt_d;
    wire                 ms_stall;
    wire                 hold;
    wire                 redirect;
    wire [LINE_WORDS-1:0]          pc_target;

    warp_scheduler #(.NUMBER_OF_WARPS(4), .WARP_BITS(2)) u_warp_scheduler (
        .clk(clk), .rst(rst),
        .mem_req(mem_req_pulse), .mem_done(mem_done), .warp_id_from_ms(ms_warp_id_to_ws),
        .halt(halt_d), .hold(hold), .redirect(redirect), .pc_target(pc_target),
        .warp_id_to_ms(warp_id_to_ms), .warp_ready(warp_ready_pc),
        .warp_ready_mask(warp_ready_mask), .current_warp_id(current_warp_id),
        .running(warp_running), .done(warp_done_all)
    );
    assign done = warp_done_all;

    //=====================================================================
    // 2. INSTRUCTION FETCH & DECODE
    //=====================================================================
    wire [31:0] instr;
    gpu_instruction_memory #(.MEMFILE(MEMFILE)) u_imem (.A(warp_ready_pc), .RD(instr));

    wire [3:0]  opcode, rd_field, rs1_field, rs2_field;
    wire [LINE_WORDS-1:0] imm_field;
    instruction_decoder u_idecode (
        .instruction(instr), .opcode(opcode), .rd(rd_field), .rs1(rs1_field),
        .rs2(rs2_field), .imm(imm_field)
    );

    wire        RegWrite, MemRead, MemWrite, ALUSrc, Branch, Jump, Halt;
    wire [3:0]  ALUControl;
    wire [1:0]  ResultSrc;
    gpu_main_decoder u_main_decoder (
        .opcode(opcode), .RegWrite(RegWrite), .MemRead(MemRead), .MemWrite(MemWrite),
        .ALUSrc(ALUSrc), .Branch(Branch), .Jump(Jump), .Halt(Halt),
        .ALUControl(ALUControl), .ResultSrc(ResultSrc)
    );
    assign halt_d = Halt;

    //=====================================================================
    // 3. IMMEDIATE & REGISTER FILE (DUAL WRITE PORT)
    //=====================================================================
    wire [LINE_WORDS-1:0] imm_out;
    imm_gen #(.DATA_WIDTH(16)) u_imm_gen (.imm(imm_field), .imm_out(imm_out));

    wire [LINE_WORDS-1:0] rs1_data [0:LINE_WORDS-1], rs2_data [0:LINE_WORDS-1];
    wire [3:0]  wb_rd_addr;
    wire [LINE_WORDS-1:0] wb_active_mask;
    wire        wb_reg_write;
    wire [LINE_WORDS-1:0] wbmux_out [0:LINE_WORDS-1];

    // Which warp is reading the register file right now?
    wire [1:0] read_warp_id = current_warp_id;
    // ALU write port always writes to the current warp (loads use second port)
    wire [1:0] write_warp_id = current_warp_id;

    wire [31:0] lw_out [0:LINE_WORDS-1];
    wire [OFFSET_BITS-1:0]  lw_destination_out;
    wire [WARP_BITS-1:0] lw_warp_id;
    wire        lw_ready;

    reg [15:0] warp_mask_reg [0:NUMBER_OF_WARPS-1];
    wire [255:0] load_data;
    reg_file_simt #(
        .DATA_WIDTH(16), .NUM_REGS(16), .LANES(16), .NUMBER_OF_WARPS(4)
    ) u_regfile (
        .clk(clk), .rst(rst),
        .rs1_addr(rs1_field), .rs2_addr(rs2_field), .rd_addr(wb_rd_addr),
        .read_warp_id(read_warp_id), .write_warp_id(write_warp_id),
        .active_mask(wb_active_mask), .write_data(wbmux_out), .reg_write(wb_reg_write),

        // ---- Second write port for load writeback ----
        .wb2_rd_addr     (lw_destination_out),
        .wb2_warp_id     (lw_warp_id),
        .wb2_active_mask (warp_mask_reg[lw_warp_id]),
        .wb2_write_data  (load_data),
        .wb2_reg_write   (lw_ready),

        .rs1_data(rs1_data), .rs2_data(rs2_data)
    );

    //=====================================================================
    // 4. ALU
    //=====================================================================
    wire [LINE_WORDS-1:0] alu_b [0:LINE_WORDS-1];
    generate for (i=0;i<16;i=i+1) begin : gen_alu_b
        assign alu_b[i] = ALUSrc ? imm_out : rs2_data[i];
    end endgenerate

    wire [LINE_WORDS-1:0] alu_result [0:LINE_WORDS-1];
    simt_alu #(.LANES(16), .WIDTH(16), .DECODED_ISA(1)) u_simt_alu (
        .A(rs1_data), .B(alu_b), .ALUControl(ALUControl), .Result(alu_result)
    );

    //=====================================================================
    // 5. MEMORY SUBSYSTEM
    //=====================================================================
    // For aligned R15-relative accesses, lane ID occupies the low nibble.
    // Keep the general ALU path for every other base or displacement.
    wire [15:0] effective_addr [0:15];
    wire aligned_lane_base = rs1_field == 4'hf && imm_out[3:0] == 0;
    generate for (i=0;i<16;i=i+1) begin : gen_effective_addr
        assign effective_addr[i] = aligned_lane_base ? {imm_out[15:4], i[3:0]} : alu_result[i];
    end endgenerate

    wire [31:0] sw_out_ext [0:LINE_WORDS-1];
    generate for (i=0;i<16;i=i+1) begin : gen_sw_ext
        assign sw_out_ext[i] = {16'b0, rs2_data[i]};
    end endgenerate

    memory_scheduler #(.LINE_WORDS(16), .OFFSET_BITS(4)) u_mem_sched (
        .clk(clk), .rst(rst),
        .line_valid(line_valid), .line_ready(line_ready), .line_rsp_valid(line_rsp_valid),
        .lw_line_in(line_rdata),
        .addr_out(line_addr), .mem_write(line_write),
        .sw_line_out(line_wdata), .sw_word_mask(line_mask), .read_word_mask(line_read_mask),
        .request(opcode), .active_mask(warp_ready_mask),
        .addr_in(effective_addr), .sw_out(sw_out_ext),
        .mem_req(mem_req_pulse), .warp_id_from_ws(warp_id_to_ms),
        .lw_destination(rd_field),
        .lw_out(lw_out), .stall(ms_stall), .mem_done(mem_done),
        .warp_id_to_ws(ms_warp_id_to_ws), .lw_destination_out(lw_destination_out),
        .lw_warp_id(lw_warp_id), .lw_ready(lw_ready)
    );


    always @(posedge clk)
        if (mem_req_pulse) warp_mask_reg[warp_id_to_ms] <= warp_ready_mask;

    assign mem_req_pulse = warp_running && (MemRead || MemWrite) && !ms_stall;
    assign hold = ms_stall;

    for (i=0; i<16; i=i+1) begin : load_lanes
        assign load_data[i*16 +: 16] = lw_out[i][15:0];
    end

    // 8. WRITE‑BACK (ALU port only – loads use the second register port)
    //=====================================================================
    // ALU write data is always alu_result (no load muxing)
    generate for (i=0;i<16;i=i+1) begin : gen_wb_mux
        assign wbmux_out[i] = alu_result[i];
    end endgenerate

    assign wb_rd_addr     = rd_field;
    assign wb_active_mask = warp_ready_mask;
    assign wb_reg_write   = warp_running & RegWrite & ~MemRead & ~MemWrite & ~hold;

    //=====================================================================
    // 9. BRANCH / JUMP RESOLUTION
    //=====================================================================
    wire [LINE_WORDS-1:0] lane_ok;
    generate for (i=0;i<16;i=i+1) begin : gen_lane_ok
        assign lane_ok[i] = (rs1_data[i] == rs2_data[i]) | ~warp_ready_mask[i];
    end endgenerate
    assign redirect = (Branch & &lane_ok) | Jump;
    wire signed [LINE_WORDS-1:0] imm_signed = imm_field;
    assign pc_target = Jump ? imm_out : (warp_ready_pc + 16'd1 + imm_signed);

endmodule
