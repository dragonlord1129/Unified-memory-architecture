`timescale 1ns/1ps
module benchmark_tb #(parameter MODE=0);
    bit clk=0, reset=1;
    wire busy,done,fault;
    always #5 clk=!clk;
    uma_soc #(.CPU_IMAGE("cpu.hex"), .GPU_IMAGE("gpu.hex"),
              .SPLIT(MODE==1), .CPU_ONLY(MODE==2)) dut(.*);
    integer first_word,words;
    reg [31:0] expected[0:2047];
    initial begin
        if (!$value$plusargs("FIRST=%d",first_word) || !$value$plusargs("WORDS=%d",words))
            $fatal(1,"missing buffer bounds");
        $readmemh("gold.hex",expected,0,words-1);
        repeat(3) @(negedge clk);
        reset=0;
    end
    wire issue;
    wire [15:0] active;
    if (MODE!=2) begin
        assign issue = dut.simt.gpu.warp_running && !dut.simt.gpu.hold && !dut.simt.gpu.Halt;
        assign active = dut.simt.gpu.warp_ready_mask;
    end else begin
        assign issue=0; assign active=0;
    end
    integer cycle=0,start_cycle=-1,stop_cycle=-1,checked=0;
    integer lane_slots=0, enabled_lanes=0, stores=0, enabled_words=0;
    integer gpu_busy_cycles=0;
    integer cpu_denied=0,gpu_denied=0,cpu_copy_words=0;
    integer cpu_lost=0,gpu_lost=0;
    bit pending=0;
    wire scalar_fire=dut.cpu_valid && dut.cpu_ready;
    wire gpu_req=busy && dut.line_valid;
    wire ram_req=dut.cpu_valid && !dut.control;
    always @(posedge clk) if(!reset) begin
        cycle++;
        if(cycle>3000000 || fault) $fatal(1,"timeout or memory fault");
        if(start_cycle>=0 && stop_cycle<0) begin
            if(busy) gpu_busy_cycles++;
            if(busy && issue) begin lane_slots+=16; enabled_lanes+=$countones(active); end
            if(gpu_req && dut.line_ready && dut.line_write) begin
                stores++; enabled_words+=$countones(dut.line_mask);
            end
            if(ram_req && !dut.ram_ready) cpu_denied++;
            if(gpu_req && !dut.line_ready) gpu_denied++;
            if(ram_req && gpu_req && (MODE==0 || dut.cpu_addr>=32'h2000)) begin
                if(dut.line_ready && !dut.ram_ready) cpu_lost++;
                if(dut.ram_ready && !dut.line_ready) gpu_lost++;
            end
            if(MODE==1 && scalar_fire && dut.cpu_addr>=32'h2000 && dut.cpu_addr<32'h4000)
                cpu_copy_words++;
        end
        if(pending && dut.cpu_rsp) begin
            if(dut.cpu_rdata !== expected[checked])
                $fatal(1,"output %0d expected %0d observed %0d",checked,expected[checked],dut.cpu_rdata);
            checked++;pending=0;
        end
        if(scalar_fire && stop_cycle>=0 && !dut.cpu_write) begin
            if(dut.cpu_addr !== (first_word+checked)*4 || pending || checked>=words)
                $fatal(1,"unexpected readback address");
            pending=1;
        end
        if(scalar_fire && dut.cpu_write && dut.cpu_addr=='h1ff0) begin
            case(dut.cpu_wdata)
                1:start_cycle=cycle;
                2:stop_cycle=cycle;
                3:begin
                    if(checked!=words || start_cycle<0 || stop_cycle<=start_cycle) $fatal(1,"incomplete");
                    $display("BENCH %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",stop_cycle-start_cycle,
                         checked,enabled_lanes,lane_slots,gpu_busy_cycles,enabled_words,stores,cpu_denied,gpu_denied,cpu_lost,gpu_lost,cpu_copy_words);
                    $finish;
                end
                default:$fatal(1,"invalid marker");
            endcase
        end
    end
endmodule
