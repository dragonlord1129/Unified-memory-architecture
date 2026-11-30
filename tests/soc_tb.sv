module soc_tb;
    parameter CPU_IMAGE = "programs/cpu_add.hex";
    parameter GPU_IMAGE = "programs/gpu_add.hex";
    reg clk = 0, reset = 1;
    always #5 clk = !clk;
    wire busy, done, fault;
    uma_soc #(.CPU_IMAGE(CPU_IMAGE), .GPU_IMAGE(GPU_IMAGE)) dut (.*);
    integer launches = 0, stores = 0, checks = 0;
    initial begin
        repeat (3) @(negedge clk);
        reset = 0;
        repeat (30000) @(negedge clk);
        $fatal(1, "CPU timeout");
    end
    always @(posedge clk) if (!reset) begin
        if (fault) $fatal(1, "Invalid memory access");
        if (dut.cpu_valid && dut.cpu_ready) begin
            if (dut.cpu_write && dut.cpu_addr < 192) stores <= stores + 1;
            if (dut.cpu_write && dut.cpu_addr == 'h4000) begin
                if (busy || stores != 48*(launches+1)) $fatal(1, "CPU initialization/launch order");
                launches <= launches + 1;
            end
            if (!dut.cpu_write && dut.cpu_addr >= 128 && dut.cpu_addr < 192) begin
                if (!done || busy) $fatal(1, "Early CPU readback");
                checks <= checks + 1;
            end
            if (dut.cpu_write && dut.cpu_addr == 'h100) begin
                if (dut.cpu_wdata !== 1 || launches != 2 || checks != 32)
                    $fatal(1, "CPU result check failed after %0d reads", checks);
                $display("PASS %s: two launches, 96 CPU initialization stores, 32 verified results", GPU_IMAGE);
                $finish;
            end
        end
    end
endmodule
