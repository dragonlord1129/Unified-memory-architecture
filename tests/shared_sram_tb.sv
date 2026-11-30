module shared_sram_tb;
    reg clk = 0, reset = 1;
    always #5 clk = !clk;
    reg cpu_valid = 0, cpu_write = 0, gpu_valid = 0, gpu_write = 0;
    reg [31:0] cpu_addr = 0, cpu_wdata = 0;
    reg [15:0] gpu_addr = 0, gpu_mask = 0;
    reg [31:0] gpu_wdata [0:15];
    wire [31:0] gpu_rdata [0:15], cpu_rdata;
    wire cpu_ready, cpu_rsp, gpu_ready, gpu_rsp, fault;
    shared_sram dut (.*);

    task cpu_request(input [31:0] addr, data, input wr);
        cpu_addr = addr; cpu_wdata = data; cpu_write = wr; cpu_valid = 1;
        do @(posedge clk); while (!cpu_ready);
        @(negedge clk);
        if (!cpu_rsp || gpu_rsp) $fatal(1, "CPU response routing");
        cpu_valid = 0;
    endtask
    initial begin
        repeat (2) @(negedge clk);
        reset = 0;
        for (integer i=0; i<16; i++) begin
            cpu_request(4*i, i+100, 1);
            gpu_wdata[i] = i+200;
        end
        // Both valid continuously. GPU wins after the preceding CPU grant.
        gpu_write = 1; gpu_mask = 16'ha55a; gpu_valid = 1;
        cpu_valid = 1; cpu_write = 0; cpu_addr = 4;
        for (integer n=0; n<8; n++) begin
            do @(posedge clk); while (!(cpu_ready || gpu_ready));
            if (gpu_ready !== (n%2 == 0) || cpu_ready === gpu_ready)
                $fatal(1, "Round-robin order");
            @(negedge clk);
            if (cpu_rsp && cpu_rdata !== 201) $fatal(1, "Read after GPU store");
        end
        cpu_valid = 0; gpu_valid = 0;
        for (integer i=0; i<16; i++) begin
            cpu_request(4*i, 0, 0);
            if (cpu_rdata !== (gpu_mask[i] ? 200+i : 100+i)) $fatal(1, "Masked bank %0d", i);
        end
        cpu_request(32'h3ffc, 'h89abcdef, 1);
        cpu_request(32'h3ffc, 0, 0);
        if (cpu_rdata !== 32'h89abcdef || fault) $fatal(1, "Last SRAM word");
        cpu_request(32'h4000, 1, 1);
        if (!fault) $fatal(1, "Missing range fault");
        cpu_request(1, 2, 1);
        cpu_request(0, 0, 0);
        if (cpu_rdata !== 100) $fatal(1, "Invalid address aliased SRAM");
        $display("PASS shared SRAM arbitration, masks, ordering and bounds");
        $finish;
    end
    initial #10000 $fatal(1, "SRAM timeout");
endmodule
