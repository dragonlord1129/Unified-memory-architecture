module memory_scheduler #(
    parameter LINE_WORDS  = 16,
    parameter OFFSET_BITS = 4
) (
    output                        line_valid,
    input                         line_ready, line_rsp_valid,
    input                         clk,
    input                         rst,
    input  [OFFSET_BITS-1:0]      request,
    input  [LINE_WORDS-1:0]       active_mask,
    input  [LINE_WORDS-1:0]       addr_in [0:LINE_WORDS-1],
    input  [31:0]                  sw_out [0:LINE_WORDS-1],
    output reg [31:0]               lw_out [0:LINE_WORDS-1],
    output                          stall,
    output reg                      mem_write,

    input                           mem_req,
    input  [1:0]                    warp_id_from_ws,
    output reg                       mem_done,
    output reg [1:0]                 warp_id_to_ws,
    input  [OFFSET_BITS-1:0]         lw_destination,
    output reg [OFFSET_BITS-1:0]     lw_destination_out,

    input  [31:0]                   lw_line_in [0:LINE_WORDS-1],
    output reg [LINE_WORDS-1:0]      addr_out,
    output reg [31:0]                sw_line_out [0:LINE_WORDS-1],
    output reg [LINE_WORDS-1:0]       sw_word_mask,
    output reg [LINE_WORDS-1:0] read_word_mask,

    output reg [1:0]                 lw_warp_id,
    output reg                        lw_ready
);

    localparam [OFFSET_BITS-1:0] OP_LOAD = 4'b0110;

    // ============================================================
    // REQUEST LATCH
    // ============================================================

    reg req_pending;
    // On the K24 Split+DMA routes, synthesis otherwise maps a shared
    // combinational decode to FDRE.R even though these fields have no reset.
`ifdef K24_DMA_REQUEST_DATA
    (* EXTRACT_RESET = "no" *)
`endif
    reg [OFFSET_BITS-1:0] req_type;
    reg [1:0] req_warp;
    reg [LINE_WORDS-1:0] req_mask;
    reg [LINE_WORDS-1:0] req_addr [0:LINE_WORDS-1];
    reg [31:0] req_sw [0:LINE_WORDS-1];
`ifdef K24_DMA_REQUEST_DATA
    (* EXTRACT_RESET = "no" *)
`endif
    reg [OFFSET_BITS-1:0] req_dst;

    // ============================================================
    // QUEUE
    // Queue depth = OFFSET_BITS
    // ============================================================

    reg [LINE_WORDS-1:0] ADDR
        [0:OFFSET_BITS-1][0:LINE_WORDS-1];

    reg [31:0] SW_DATA
        [0:OFFSET_BITS-1][0:LINE_WORDS-1];

    reg [LINE_WORDS-1:0] ACTIVE_MASK
        [0:OFFSET_BITS-1];

    reg [1:0] WARP_NUMBER
        [0:OFFSET_BITS-1];

    reg REQ_DONE
        [0:OFFSET_BITS-1];

    reg OCCUPIED
        [0:OFFSET_BITS-1];

    reg REQ_TYPE
        [0:OFFSET_BITS-1];

    reg [OFFSET_BITS-1:0] DESTINATION
        [0:OFFSET_BITS-1];

    // ============================================================
    // QUEUE STATUS
    // ============================================================

    reg queue_full;
    reg occupied_any;

    integer q_scan;

    always @(*) begin
        queue_full   = 1'b1;
        occupied_any = 1'b0;

        for (q_scan = 0; q_scan < OFFSET_BITS; q_scan = q_scan + 1) begin
            queue_full   = queue_full & OCCUPIED[q_scan];
            occupied_any = occupied_any | OCCUPIED[q_scan];
        end
    end

    wire enqueue_fire = req_pending && !queue_full;

    assign stall = queue_full || req_pending;

    // ============================================================
    // FSM
    // ============================================================

    localparam [2:0]
        IDLE      = 3'b000,
        WARP      = 3'b001,
        REQ_CHECK = 3'b010,
        REQ       = 3'b011,
        WAIT      = 3'b100,
        CAPTURE   = 3'b101,
        DONE      = 3'b110,
        PACK      = 3'b111;

    reg [2:0] state_curr;

    localparam SLOT_BITS = OFFSET_BITS > 1 ? $clog2(OFFSET_BITS) : 1;
    reg [SLOT_BITS-1:0] queue_pointer;

    // Register the selected queue entry before coalescing. This isolates
    // queue-slot selection from lane priority and store-data steering.
    reg [LINE_WORDS-1:0] current_mask;
    reg [LINE_WORDS-1:0] current_addr [0:LINE_WORDS-1];
    reg [31:0] current_data [0:LINE_WORDS-1];
    assign line_valid = state_curr == WAIT;

    reg request_reg;    // 1 = load, 0 = store

    reg [LINE_WORDS-1:0] lane_serviced;
    reg [LINE_WORDS-1:0] block_members;

    // ============================================================
    // REQUEST LATCH BLOCK
    // ============================================================

    integer i_lat;

    always @(posedge clk) begin
        if (rst) begin
            req_pending <= 1'b0;
        end else begin

            if (enqueue_fire) begin
                req_pending <= 1'b0;
            end

            else if (mem_req && !req_pending) begin
                req_pending <= 1'b1;

                req_type <= request;
                req_warp <= warp_id_from_ws;
                req_mask <= active_mask;
                req_dst  <= lw_destination;

                for (i_lat = 0; i_lat < LINE_WORDS; i_lat = i_lat + 1) begin
                    req_addr[i_lat] <= addr_in[i_lat];
                    req_sw[i_lat]   <= sw_out[i_lat];
                end
            end
        end
    end

    // ============================================================
    // MAIN FSM
    // ============================================================

    integer i_fsm;
    integer j_fsm;

    always @(posedge clk) begin

        if (rst) begin

            state_curr         <= IDLE;
            addr_out           <= {LINE_WORDS{1'b0}};
            mem_write          <= 1'b0;
            request_reg        <= 1'b0;
            lw_warp_id         <= 2'b00;
            lw_ready           <= 1'b0;
            mem_done           <= 1'b0;
            warp_id_to_ws      <= 2'b00;
            queue_pointer      <= 0;
            lw_destination_out <= {OFFSET_BITS{1'b0}};
            lane_serviced      <= {LINE_WORDS{1'b0}};
            block_members      <= {LINE_WORDS{1'b0}};
            read_word_mask <= 0;
            sw_word_mask       <= {LINE_WORDS{1'b0}};

            for (i_fsm = 0; i_fsm < LINE_WORDS; i_fsm = i_fsm + 1) begin
                lw_out[i_fsm]     <= 32'b0;
                sw_line_out[i_fsm] <= 32'b0;
            end

            for (i_fsm = 0; i_fsm < OFFSET_BITS; i_fsm = i_fsm + 1) begin
                WARP_NUMBER[i_fsm] <= 2'b00;
                REQ_DONE[i_fsm]    <= 1'b1;
                OCCUPIED[i_fsm]    <= 1'b0;
                REQ_TYPE[i_fsm]    <= 1'b0;
                DESTINATION[i_fsm] <= {OFFSET_BITS{1'b0}};
                ACTIVE_MASK[i_fsm] <= {LINE_WORDS{1'b0}};

                for (j_fsm = 0; j_fsm < LINE_WORDS; j_fsm = j_fsm + 1) begin
                    ADDR[i_fsm][j_fsm]    <= {LINE_WORDS{1'b0}};
                    SW_DATA[i_fsm][j_fsm] <= 32'b0;
                end
            end

        end else begin

            // ----------------------------------------------------
            // Default pulse outputs
            // ----------------------------------------------------

            mem_done  <= 1'b0;
            lw_ready  <= 1'b0;

            // ----------------------------------------------------
            // ENQUEUE
            // ----------------------------------------------------

            if (enqueue_fire) begin : enq

                integer slot;
                integer n;
                reg found;

                found = 1'b0;

                for (slot = 0; slot < OFFSET_BITS; slot = slot + 1) begin

                    if (!OCCUPIED[slot] && !found) begin

                        OCCUPIED[slot]    <= 1'b1;
                        REQ_DONE[slot]    <= 1'b0;
                        WARP_NUMBER[slot] <= req_warp;
                        REQ_TYPE[slot]    <= (req_type == OP_LOAD);
                        ACTIVE_MASK[slot] <= req_mask;

                        if (req_type == OP_LOAD)
                            DESTINATION[slot] <= req_dst;

                        for (n = 0; n < LINE_WORDS; n = n + 1) begin
                            ADDR[slot][n]    <= req_addr[n];
                            SW_DATA[slot][n] <= req_sw[n];
                        end

                        found = 1'b1;
                    end
                end
            end

            // ----------------------------------------------------
            // FSM
            // ----------------------------------------------------

            case (state_curr)

                // =================================================
                // IDLE
                // =================================================

                IDLE: begin

                    addr_out     <= {LINE_WORDS{1'b0}};
                    sw_word_mask <= {LINE_WORDS{1'b0}};

                    if (occupied_any) begin
                        lane_serviced <= {LINE_WORDS{1'b0}};
                        state_curr    <= WARP;
                    end
                end

                // =================================================
                // SELECT QUEUED REQUEST
                // =================================================

                WARP: begin : warp_sel

                    integer k;
                    reg found_warp;

                    found_warp = 1'b0;

                    for (k = 0; k < OFFSET_BITS; k = k + 1) begin

                        if (OCCUPIED[k] && !REQ_DONE[k] && !found_warp) begin

                            queue_pointer <= k[SLOT_BITS-1:0];
                            request_reg   <= REQ_TYPE[k];
                            found_warp    = 1'b1;

                        end
                    end

                    if (found_warp)
                        state_curr <= REQ_CHECK;
                    else
                        state_curr <= IDLE;

                end

                // =================================================
                // PREPARE REQUEST
                // =================================================

                REQ_CHECK: begin
                    current_mask <= ACTIVE_MASK[queue_pointer];
                    for (i_fsm = 0; i_fsm < LINE_WORDS; i_fsm = i_fsm + 1) begin
                        current_addr[i_fsm] <= ADDR[queue_pointer][i_fsm];
                        current_data[i_fsm] <= SW_DATA[queue_pointer][i_fsm];
                    end

                    lane_serviced <= {LINE_WORDS{1'b0}};
                    state_curr    <= REQ;

                end

                // =================================================
                // COALESCE MEMORY BLOCK
                // =================================================

                REQ: begin : coalesce

                    reg found_leader;
                    integer leader;
                    integer l;

                    reg [LINE_WORDS-OFFSET_BITS-1:0] target_seg;
                    reg [LINE_WORDS-1:0] members, offsets;


                    offsets = 0;
                    found_leader = 1'b0;
                    leader       = 0;
                    members      = {LINE_WORDS{1'b0}};


                    // Find first active, unserviced lane

                    for (l = 0; l < LINE_WORDS; l = l + 1) begin

                        if (current_mask[l] &&
                            !lane_serviced[l] &&
                            !found_leader) begin

                            found_leader = 1'b1;
                            leader       = l;

                        end
                    end

                    // ---------------------------------------------
                    // No remaining active lanes
                    // ---------------------------------------------

                    if (!found_leader) begin

                        REQ_DONE[queue_pointer] <= 1'b1;

                        if (request_reg) begin
                            lw_destination_out <= DESTINATION[queue_pointer];
                            lw_warp_id         <= WARP_NUMBER[queue_pointer];
                        end

                        state_curr <= DONE;

                    end else begin

                        // -----------------------------------------
                        // Identify memory line of leader
                        // -----------------------------------------

                        target_seg =
                            current_addr[leader]
                            [LINE_WORDS-1:OFFSET_BITS];

                        // -----------------------------------------
                        // Collect lanes accessing same line
                        // -----------------------------------------

                        for (l = 0; l < LINE_WORDS; l = l + 1) begin

                            if (current_mask[l] &&
                                !lane_serviced[l] &&
                                (current_addr[l]
                                 [LINE_WORDS-1:OFFSET_BITS] == target_seg)) begin

                                members[l] = 1'b1;
                                offsets[current_addr[l][OFFSET_BITS-1:0]] = 1'b1;

                            end
                        end

                        addr_out <= {
                            target_seg,
                            {OFFSET_BITS{1'b0}}
                        };

                        mem_write <= !request_reg;
                        read_word_mask <= offsets;
                        block_members <= members;
                        lane_serviced <= lane_serviced | members;

                        // -----------------------------------------
                        state_curr <= request_reg ? WAIT : PACK;
                    end
                end

                // Register membership before the lane-to-word crossbar.
                PACK: begin : pack_store
                    reg [LINE_WORDS-1:0] mask;
                    mask = '0;
                    for (int lane = 0; lane < LINE_WORDS; lane++) begin
                        if (block_members[lane]) begin
                            sw_line_out[current_addr[lane][OFFSET_BITS-1:0]] <= current_data[lane];
                            mask[current_addr[lane][OFFSET_BITS-1:0]] = 1'b1;
                        end
                    end
                    sw_word_mask <= mask;
                    state_curr <= WAIT;
                end

                // MEMORY WAIT
                // =================================================

                WAIT: begin

                    if (line_ready) state_curr <= CAPTURE;

                end

                // =================================================
                // LOAD CAPTURE
                // =================================================

                CAPTURE: if (line_rsp_valid) begin : capture

                    integer l;

                    if (request_reg) begin

                        for (l = 0; l < LINE_WORDS; l = l + 1) begin

                            if (block_members[l]) begin

                                lw_out[l] <= lw_line_in[
                                    current_addr[l]
                                    [OFFSET_BITS-1:0]
                                ];

                            end

                        end

                    end

                    state_curr <= REQ;

                end

                // =================================================
                // FINISH QUEUED REQUEST
                // =================================================

                DONE: begin

                    lw_ready           <= request_reg;
                    mem_done           <= 1'b1;
                    warp_id_to_ws      <= WARP_NUMBER[queue_pointer];
                    OCCUPIED[queue_pointer] <= 1'b0;
                    REQ_DONE[queue_pointer]  <= 1'b1;

                    state_curr <= IDLE;

                end

                // =================================================
                // DEFAULT
                // =================================================

                default: begin

                    state_curr <= IDLE;

                end

            endcase

        end
    end

endmodule
