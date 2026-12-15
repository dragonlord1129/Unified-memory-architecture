`timescale 1ns/1ps
// Internal probe names belong to the archived precise-mode K24 route.
module gate_tb;
    bit clk=0, reset=1;
    wire busy,done,fault;
    uma_soc dut(.*);
    always #5 clk=!clk;
    reg [31:0] gold[0:15];
    int phase=0, checked=0, edges=0, start_edge=0;
    bit was_x6=0,saw_busy=0;
    initial begin
        $readmemh("gold.hex",gold);
        repeat(20) @(negedge clk);
        #0.25 reset=0;
    end
    always @(posedge dut.clk_IBUF_BUFG) if(!reset) begin
        edges++;
        if(busy===1'b1)saw_busy=1;
        if(dut.cpu_write===1'b1 && dut.cpu_addr===12'h7fc && dut.ram_rsp===1'b1) begin
            if(dut.cpu_wdata[15:0]===1 && phase==0)begin
                phase=1;start_edge=edges;$display("GATE_START %0d",edges);
                if($test$plusargs("TRACE"))$stop;
            end
            if(dut.cpu_wdata[15:0]===2 && phase==1)begin
                if(!saw_busy || done!==1 || fault!==0 || edges-start_edge!=60)
                    $fatal(1,"Incorrect completion or job duration");
                phase=2;$display("GATE_END %0d",edges);
                if($test$plusargs("TRACE"))$stop;
            end
            if(dut.cpu_wdata[15:0]===3 && phase==2)begin
                if(checked!=16 || fault!==0)$fatal(1,"Incomplete readback");
                $display("GATE_PASS 16 verified addition results and 60 marker-to-marker cycles");
                $finish;
            end
        end
        if(phase==2 && dut.cpu.RD_W===5'd6 && !was_x6)begin
            if(checked>=16 || dut.cpu.ResultW!==gold[checked])
                $fatal(1,"Word %0d expected %0d observed %0d",checked,gold[checked],dut.cpu.ResultW);
            checked++;
        end
        was_x6=(dut.cpu.RD_W===5'd6);
    end
    initial #30000 $fatal(1,"Timeout phase=%0d checked=%0d busy=%b done=%b fault=%b",phase,checked,busy,done,fault);
endmodule
