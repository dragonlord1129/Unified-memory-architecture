// Simulation-only probe. Sample the values seen by synchronous logic at each edge.
module activity_monitor;
    `define SOC soc_tb.dut
    `define GPU soc_tb.dut.simt.gpu
    integer fd, job = 0, tick = 0;
    bit previous_busy = 0;
    string filename;
    initial begin
        if (!$value$plusargs("TRACE=%s", filename)) $fatal(1, "Missing trace path");
        fd = $fopen(filename, "w");
        if (!fd) $fatal(1, "Cannot open trace");
        $fdisplay(fd, "job,tick,cpu_hold,cpu_ram_grant,cpu_status_read,issue,warp,alu_wb,load_wb,mem_enqueue,mem_state,line_wait,line_read,line_write");
    end
    wire cpu_fire = `SOC.cpu_valid && `SOC.cpu_ready;
    wire line_fire = `SOC.line_valid && `SOC.line_ready;
    wire issue = `GPU.warp_running && !`GPU.hold && !`GPU.Halt;
    always @(posedge soc_tb.clk) begin
        if (`SOC.busy && !soc_tb.reset) begin
            if (!previous_busy) begin job = job + 1; tick = 0; end
            $fdisplay(fd,"%0d,%0d,%b,%b,%b,%b,%0d,%b,%b,%b,%0d,%b,%b,%b",
                job, tick, !`SOC.cpu.advance, cpu_fire && !`SOC.control,
                cpu_fire && !`SOC.cpu_write && `SOC.cpu_addr == 'h4004,
                issue, `GPU.current_warp_id, `GPU.wb_reg_write, `GPU.lw_ready,
                `GPU.mem_req_pulse, `GPU.u_mem_sched.state_curr,
                `SOC.line_valid && !`SOC.line_ready,
                line_fire && !`SOC.line_write, line_fire && `SOC.line_write);
            tick = tick + 1;
        end
        previous_busy = `SOC.busy;
    end
    final $fclose(fd);
    `undef GPU
    `undef SOC
endmodule
