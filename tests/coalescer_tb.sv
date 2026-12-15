module coalescer_tb;
    reg clk = 0, rst = 1, mem_req = 0, line_ready = 0, line_rsp_valid = 0;
    always #5 clk = !clk;
    reg [15:0] addr_in [0:15];
    reg [31:0] sw_out [0:15], lw_line_in [0:15];
    reg [3:0] request = 7;
    wire [31:0] lw_out [0:15], sw_line_out [0:15];
    wire [15:0] addr_out, sw_word_mask, read_word_mask;
    wire line_valid, mem_write, mem_done, lw_ready;
    wire [1:0] warp_id_to_ws;
    wire [3:0] lw_destination_out;
    memory_scheduler dut (.clk(clk), .rst(rst), .mem_req(mem_req),
        .request(request), .active_mask(16'h0085), .addr_in(addr_in), .sw_out(sw_out),
        .warp_id_from_ws(2'd2), .lw_destination(4'd9), .lw_line_in(lw_line_in),
        .line_valid(line_valid), .line_ready(line_ready), .line_rsp_valid(line_rsp_valid),
        .lw_out(lw_out), .sw_line_out(sw_line_out), .addr_out(addr_out),
        .read_word_mask(read_word_mask), .sw_word_mask(sw_word_mask), .mem_write(mem_write), .mem_done(mem_done),
        .lw_ready(lw_ready), .lw_destination_out(lw_destination_out), .warp_id_to_ws(warp_id_to_ws));
    task serve(input [15:0] base, mask);
        do @(negedge clk); while (!line_valid);
        repeat (4) begin
            if (!line_valid || addr_out !== base || mem_write !== (request == 7))
                $fatal(1, "Unstable request");
            if (!mem_write && read_word_mask !== mask) $fatal(1, "Load mask");
            if (mem_write && sw_word_mask !== mask) $fatal(1, "Store mask");
            if (mem_write && base == 0 && (sw_line_out[1] !== 70 || sw_line_out[14] !== 77))
                $fatal(1, "Store payload");
            if (mem_write && base == 16 && sw_line_out[3] !== 72) $fatal(1, "Second line payload");
            @(negedge clk);
        end
        line_ready = 1;
        @(negedge clk);
        line_ready = 0;
        repeat (5) begin
            if (line_valid || mem_done) $fatal(1, "Advanced before response");
            @(negedge clk);
        end
        for (integer i=0; i<16; i++) lw_line_in[i] = 100 + base + i;
        line_rsp_valid = 1;
        @(negedge clk);
        line_rsp_valid = 0;
    endtask
    initial begin
        repeat (2) @(negedge clk);
        rst = 0;
        addr_in[0] = 1; addr_in[2] = 19; addr_in[7] = 14;
        for (integer i=0; i<16; i++) sw_out[i] = 70+i;
        for (integer sample=0; sample<3; sample++) begin
            integer op;
            op = sample==0 ? 7 : 6;
            if (sample==2) addr_in[7]=1;
            request = op; mem_req = 1;
            @(negedge clk);
            mem_req = 0;
            serve(0, sample==2 ? 16'h0002 : 16'h4002);
            serve(16, 16'h0008);
            do @(negedge clk); while (!mem_done);
            if (warp_id_to_ws !== 2 || lw_ready !== (op == 6)) $fatal(1, "Completion metadata");
            if (lw_ready && (lw_destination_out !== 9 || lw_out[0] !== 101 ||
                lw_out[2] !== 119 || lw_out[7] !== (sample==2 ? 101 : 114))) $fatal(1, "Load scatter");
        end
        $display("PASS sparse two-line GPU requests under backpressure");
        $finish;
    end
    initial #10000 $fatal(1, "Coalescer timeout");
endmodule
