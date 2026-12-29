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
    // Board firmware selection and input injection live entirely on the
    // initiator side of the bus. MMIO and marker stores always pass through.
    wire cpu_valid, cpu_write, cpu_ready, cpu_rsp, bus_control;
    wire launch_accept, gpu_request, gpu_accept;
    wire [31:0] cpu_addr, cpu_wdata, cpu_rdata;
    wire soc_reset = reset || !running;
    pipeline_top #(.MEMFILE(CPU_IMAGE)) cpu (
`ifdef FIR_DUAL
        .reuse27(reuse27),
`endif
        .clk(clk), .rst(!soc_reset), .req_valid(cpu_valid), .req_write(cpu_write),
        .req_addr(cpu_addr), .req_wdata(cpu_wdata), .req_ready(cpu_ready),
        .rsp_valid(cpu_rsp), .rsp_data(cpu_rdata)
    );
`ifdef FIR_INPUT
    wire inject = cpu_write && cpu_addr < 32'h1000;
    assign consume = inject && cpu_valid && cpu_ready;
    wire [31:0] store_data = inject ? {16'b0,preload} : cpu_wdata;
`else
    wire [31:0] store_data = cpu_wdata;
`endif
    assign marker_valid = cpu_valid && cpu_ready && cpu_write && cpu_addr == 32'h1ff0;
    assign marker_value = cpu_wdata;
    reg pending_load;
    always @(posedge clk) begin
        if (soc_reset) pending_load <= 0;
        else if (cpu_valid && cpu_ready) pending_load <= !cpu_write && !bus_control;
        else if (cpu_rsp) pending_load <= 0;
    end
    assign read_response = pending_load && cpu_rsp;
    assign read_value = cpu_rdata;
`ifdef CAL_MONITOR
    wire cal_launch = launch_accept;
    wire cal_cpu_wait = cpu_valid && !bus_control && !cpu_ready;
    wire cal_gpu_wait = gpu_request && !gpu_accept;
    wire cal_joint = cpu_valid && !bus_control && cpu_ready && gpu_accept;
`endif
    uma_soc #(.CPU_IMAGE(CPU_IMAGE), .GPU_IMAGE(GPU_IMAGE),
`ifdef CAL_MONITOR
              .RESIDENT_SWAP(1), .BANK_MODE(SPLIT ? 0 : `CAL_BANK),
              .PORT_GAP(`CAL_GAP), .DMA_GAP(`CAL_PACE),
`endif
              .SPLIT(SPLIT), .DMA(SPLIT), .BASED_LAUNCH(1)) soc (
        .cpu_valid(cpu_valid), .cpu_write(cpu_write), .cpu_addr(cpu_addr),
        .cpu_wdata(store_data), .cpu_rdata(cpu_rdata), .cpu_ready(cpu_ready),
        .cpu_rsp(cpu_rsp), .bus_control(bus_control), .launch_accept(launch_accept),
        .gpu_request(gpu_request), .gpu_accept(gpu_accept),
        .clk(clk), .reset(soc_reset), .busy(busy), .done(), .fault(fault),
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
`ifdef CAL_MONITOR
    // Accumulate only launch-to-launch intervals internal to resident loops.
    // First launch has DMA overlap; job boundaries include fill/drain.
    reg [31:0] cal_previous, cal_period, cal_cpu, cal_gpu, cal_dual, cal_count;
    reg [8:0] cal_index;
    wire [8:0] cal_reuse = reuse27 ? `CAL_HIGH : `CAL_LOW;
    always @(posedge clk) begin
        if (reset || clear || start) begin
            cal_previous <= 0; cal_period <= 0; cal_cpu <= 0; cal_gpu <= 0;
            cal_dual <= 0; cal_count <= 0; cal_index <= 0;
        end else if (running && measuring) begin
            if (cal_cpu_wait) cal_cpu <= cal_cpu + 1;
            if (cal_gpu_wait) cal_gpu <= cal_gpu + 1;
            if (cal_joint) cal_dual <= cal_dual + 1;
            if (cal_launch) begin
`ifndef CAL_NO_INTERVAL
                cal_index <= (cal_index+1'b1 == cal_reuse) ? 0 : cal_index+1'b1;
                cal_previous <= cycles;
                if (cal_index >= 2) cal_period <= cal_period + (cycles-cal_previous);
`endif
                cal_count <= cal_count + 1;
            end
        end
    end
`endif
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
`ifdef CAL_MONITOR
                12'h024: data_q <= 32'h43414c01;
                12'h034: data_q <= cal_period;
                12'h038: data_q <= cal_cpu;
                12'h03c: data_q <= cal_gpu;
                12'h040: data_q <= cal_dual;
                12'h044: data_q <= cal_count;
                12'h048: data_q <= `CAL_ID;
`else
                12'h024: data_q <= 32'h554d4102;
`endif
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
