`timescale 1ns/1ps
// The routed DMA and shared-memory buses differ. Use the x30 writeback
// coincident with each marker store in the matched addition and FIR firmware.
`ifndef JOB_CYCLES
`define JOB_CYCLES 60
`endif
`ifndef JOB_WORDS
`define JOB_WORDS 16
`endif
module gate_tb;
    localparam integer words = `JOB_WORDS;
    bit clk=0, reset=1;
    wire busy,done,fault;
    uma_soc dut(.*);
    always #5 clk=!clk;
    reg [31:0] gold[0:words-1];
    int phase=0, checked=0, edges=0, start_edge=0;
    bit was_x6=0,saw_busy=0,was_marker=0;
    localparam integer expected_cycles = `JOB_CYCLES;
    initial begin
        $readmemh("gold.hex",gold);
        repeat(20) @(negedge clk);
        #0.25 reset=0;
    end
    always @(posedge dut.clk_IBUF_BUFG) if(!reset) begin
        edges++;
        if(busy===1'b1)saw_busy=1;
        was_marker <= (dut.cpu.RD_W===5'd30);
        if(dut.cpu.RD_W===5'd30 && !was_marker) begin
            if(dut.cpu.ResultW!==phase+1)$fatal(1,"Unexpected marker");
            if(dut.cpu.ResultW===1 && phase==0)begin
                phase=1;start_edge=edges;$display("GATE_START %0d",edges);
                if($test$plusargs("TRACE"))$stop;
            end
            if(dut.cpu.ResultW===2 && phase==1)begin
                if(!saw_busy || done!==1 || fault!==0 || edges-start_edge!=expected_cycles)
                    $fatal(1,"Incorrect completion or job duration");
                phase=2;$display("GATE_END %0d",edges);
                if($test$plusargs("TRACE"))$stop;
            end
            if(dut.cpu.ResultW===3 && phase==2)begin
                if(checked!=words || fault!==0)$fatal(1,"Incomplete readback");
                $display("GATE_PASS %0d verified outputs and %0d marker-to-marker cycles",words,expected_cycles);
                $finish;
            end
        end
        if(phase==2 && dut.cpu.RD_W===5'd6 && !was_x6)begin
            if(checked>=words || dut.cpu.ResultW!==gold[checked])
                $fatal(1,"Word %0d expected %0d observed %0d",checked,gold[checked],dut.cpu.ResultW);
            checked++;
        end
        was_x6=(dut.cpu.RD_W===5'd6);
    end
    initial #(words==16 ? 60000 : 200000) $fatal(1,"Timeout phase=%0d checked=%0d busy=%b done=%b fault=%b",phase,checked,busy,done,fault);
endmodule
