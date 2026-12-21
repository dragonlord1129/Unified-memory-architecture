// 4 KiB AXI4-Lite slave for the four-job FIR-128 stream firmware.
// Compile all sources with UMA_AXI_MONITOR. All logic uses the same PL clock.
module uma_axi #(
    parameter CPU_IMAGE = "cpu.hex", GPU_IMAGE = "gpu.hex",
    parameter bit SPLIT = 0
)(
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF S_AXI, ASSOCIATED_RESET s_axi_aresetn" *)
    input wire s_axi_aclk,
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input wire s_axi_aresetn,
    input wire [11:0] s_axi_awaddr, s_axi_araddr,
    input wire [2:0] s_axi_awprot, s_axi_arprot,
    input wire s_axi_awvalid, s_axi_wvalid, s_axi_bready,
    input wire s_axi_arvalid, s_axi_rready,
    input wire [31:0] s_axi_wdata,
    input wire [3:0] s_axi_wstrb,
    output wire s_axi_awready, s_axi_wready, s_axi_arready,
    output reg s_axi_bvalid, s_axi_rvalid,
    output reg [1:0] s_axi_bresp, s_axi_rresp,
    output wire [31:0] s_axi_rdata
);
    wire clk = s_axi_aclk;
    wire reset = !s_axi_aresetn;
    reg running, finished, failed, measuring, collecting;
`ifdef FIR_DUAL
    reg reuse27;
    reg [31:0] batches;
`endif
    wire busy, fault, marker_valid, read_response, dma_active, dma_error, dma_word;
    wire [31:0] marker_value, read_value;
    // Write-only aperture 0x400..0xc6c, independent of the result read port.
    // Prefetch the next word on each accepted initialization store.
`ifdef FIR_INPUT
    reg [15:0] payload, preload;
    reg full_word;
    reg [15:0] stimulus [0:1023];
    wire consume;
    reg [9:0] cursor;
    wire [9:0] next_word = !running ? 10'd256 : cursor + {9'b0,consume};
    wire upload;
    always @(posedge clk) begin
        cursor <= next_word;
        preload <= stimulus[next_word];
    end
`endif
    uma_soc #(.CPU_IMAGE(CPU_IMAGE), .GPU_IMAGE(GPU_IMAGE),
              .SPLIT(SPLIT), .DMA(SPLIT), .BASED_LAUNCH(1)) soc (
`ifdef FIR_DUAL
        .reuse27(reuse27),
`endif
`ifdef FIR_INPUT
        .preload(preload), .consume(consume),
`endif
        .clk(clk), .reset(reset || !running), .busy(busy), .done(), .fault(fault),
        .marker_valid(marker_valid), .marker_value(marker_value),
        .read_response(read_response), .read_value(read_value),
        .dma_active(dma_active), .dma_error(dma_error), .dma_word(dma_word)
    );

    // Buffer AW and W independently, with one outstanding response.
    reg have_addr, have_data;
    reg [11:0] addr;
    reg [7:0] command;
    reg byte_enabled;
    assign s_axi_awready = !reset && !have_addr && !s_axi_bvalid;
    assign s_axi_wready  = !reset && !have_data && !s_axi_bvalid;
    wire commit = have_addr && have_data;
    wire control = commit && addr == 0 && byte_enabled;
`ifdef FIR_DUAL
    // A single AXI command selects the ROM bank and releases the CPU from reset.
    wire start = control && (command == 26 || command == 27) && !running;
    always @(posedge clk) begin
        if (reset) begin
            reuse27 <= 0;
            batches <= 0;
        end else if (start) begin
            reuse27 <= command[0];
            batches <= batches + 1;
        end
    end
`else
    wire start = control && command == 1 && !running;
`endif
`ifdef FIR_INPUT
    assign upload = commit && !running && full_word && addr[1:0]==0 &&
                    addr >= 12'h400 && addr <= 12'hc6c;
    always @(posedge clk) begin
        if (s_axi_wready && s_axi_wvalid) begin
            payload <= s_axi_wdata[15:0];
            full_word <= &s_axi_wstrb;
        end
        if (upload) stimulus[addr[11:2]] <= payload;
    end
`else
    wire upload = 1'b0;
`endif
    wire clear = control && command == 2;
    always @(posedge clk) begin
        if (reset) begin
            have_addr <= 0;
            have_data <= 0;
            s_axi_bvalid <= 0;
            s_axi_bresp <= 0;
        end else begin
            if (s_axi_awready && s_axi_awvalid) begin
                addr <= s_axi_awaddr;
                have_addr <= 1;
            end
            if (s_axi_wready && s_axi_wvalid) begin
                command <= s_axi_wdata[7:0];
                byte_enabled <= s_axi_wstrb[0];
                have_data <= 1;
            end
            if (s_axi_bready) s_axi_bvalid <= 0;
            if (commit) begin
                have_addr <= 0;
                have_data <= 0;
                s_axi_bvalid <= 1;
                s_axi_bresp <= (upload || (addr == 0 && (!byte_enabled || start || clear))) ? 0 : 2;
            end
        end
    end

    reg [31:0] cycles, gpu_cycles, dma_cycles, overlap_cycles, words, total;
    reg [9:0] count;
    wire bad_marker = marker_valid && !(
        (marker_value == 1 && !measuring && !collecting) ||
        (marker_value == 2 && measuring && !busy && !dma_active) ||
        (marker_value == 3 && collecting && count == 512));
    always @(posedge clk) begin
        if (reset || clear || start) begin
            running <= !reset && start;
            finished <= 0;
            failed <= 0;
            measuring <= 0;
            collecting <= 0;
            cycles <= 0;
            total <= 0;
            gpu_cycles <= 0;
            dma_cycles <= 0;
            overlap_cycles <= 0;
            words <= 0;
            count <= 0;
        end else if (running) begin
            total <= total + 1;
            if (measuring) begin
                cycles <= cycles + 1;
                if (busy) gpu_cycles <= gpu_cycles + 1;
                if (dma_active) dma_cycles <= dma_cycles + 1;
                if (busy && dma_active) overlap_cycles <= overlap_cycles + 1;
                if (dma_word) words <= words + 1;
            end
            if (fault || dma_error || bad_marker || total == 2999999 ||
                (collecting && read_response && count == 512)) begin
                failed <= 1;
                running <= 0;
                measuring <= 0;
                collecting <= 0;
            end else if (marker_valid) begin
                case (marker_value)
                    1: measuring <= 1;
                    2: begin measuring <= 0; collecting <= 1; end
                    3: begin collecting <= 0; running <= 0; finished <= 1; end
                    default: ;
                endcase
            end else if (collecting && read_response) count <= count + 1;
        end
    end

    // Mirror firmware readback without adding a port to the benchmark SRAM.
    reg [31:0] samples [0:511];
    reg [31:0] sample_q, data_q;
    reg sample_selected;
    assign s_axi_arready = !reset && !s_axi_rvalid;
    wire accept_read = s_axi_arvalid && s_axi_arready;
    wire sample_read = s_axi_araddr[11] && s_axi_araddr[1:0] == 0 && finished;
    always @(posedge clk) begin
        if (running && collecting && read_response && count < 512)
            samples[count[8:0]] <= read_value;
        if (accept_read && sample_read)
            sample_q <= samples[s_axi_araddr[10:2]];
    end
    assign s_axi_rdata = sample_selected ? sample_q : data_q;
    always @(posedge clk) begin
        if (reset) begin
            s_axi_rvalid <= 0;
            s_axi_rresp <= 0;
            sample_selected <= 0;
            data_q <= 0;
        end else if (accept_read) begin
            s_axi_rvalid <= 1;
            s_axi_rresp <= 0;
            sample_selected <= sample_read;
            case (s_axi_araddr)
                12'h000: data_q <= 0;
                12'h004: data_q <= {25'b0, dma_active, busy, collecting,
                                    measuring, failed, finished, running};
                12'h008: data_q <= cycles;
                12'h00c: data_q <= gpu_cycles;
                12'h010: data_q <= dma_cycles;
                12'h014: data_q <= overlap_cycles;
                12'h018: data_q <= words;
                12'h01c: data_q <= {22'b0,count};
                12'h020: data_q <= total;
`ifdef FIR_DUAL
`ifdef FIR_INPUT
                12'h024: data_q <= 32'h554d4103;
`else
                12'h024: data_q <= 32'h554d4102;
`endif
                12'h02c: data_q <= {31'b0,reuse27} + 32'd26;
                12'h030: data_q <= batches;
`else
                12'h024: data_q <= 32'h554d4101;
`endif
                12'h028: data_q <= {31'b0,SPLIT};
                default: begin
                    data_q <= 0;
                    if (!sample_read) s_axi_rresp <= 2;
                end
            endcase
        end else if (s_axi_rready) s_axi_rvalid <= 0;
    end
endmodule
