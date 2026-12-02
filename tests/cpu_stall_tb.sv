module cpu_stall_tb;
    reg clk = 0, rst = 0, req_ready = 0, rsp_valid = 0;
    always #5 clk = !clk;
    wire req_valid, req_write;
    wire [31:0] req_addr, req_wdata;
    reg [31:0] rsp_data;
    pipeline_top #(.MEMFILE("tests/cpu_stall.hex")) dut (.*);
    task transaction(input wr, input [31:0] addr, data, input integer delay_cycles);
        // Observe settled requests between clock edges before applying backpressure.
        while (req_valid !== 1'b1) @(negedge clk);
        repeat (delay_cycles) begin
            @(negedge clk);
            if (req_valid !== 1 || req_write !== wr || req_addr !== addr ||
                (wr && req_wdata !== data)) $fatal(1, "Unexpected/stalled request");
        end
        req_ready = 1;
        @(negedge clk);
        req_ready = 0;
        repeat (delay_cycles) begin
            if (req_valid !== 0) $fatal(1, "Repeated request before response");
            @(negedge clk);
        end
        rsp_data = data;
        rsp_valid = 1;
        @(negedge clk);
        rsp_valid = 0;
        rsp_data = 'x;
    endtask
    initial begin
        repeat (3) @(negedge clk);
        rst = 1;
        transaction(1, 0, 7, 2);
        transaction(0, 0, 7, 5);
        transaction(1, 4, 7, 3);
        transaction(0, 4, 7, 4);
        transaction(1, 12, 14, 2);
        repeat (12) begin
            @(negedge clk);
            if (req_valid) $fatal(1, "Unexpected trailing access");
        end
        $display("PASS CPU stalls, load forwarding, and wrong-path store flush");
        $finish;
    end
    initial #10000 $fatal(1, "CPU stall timeout");
endmodule
