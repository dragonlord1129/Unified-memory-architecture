`timescale 1ns/1ps
// For this firmware, retirement of the ADDI that sets x30 coincides with
// acceptance of the immediately following marker store. Check the independent
// RTL marker timestamps as well as all 16 values returned to x6.
module job_gate_tb;
    bit clk=0,reset=1;
    wire busy,done,fault;
    uma_soc dut(.*);
    always #5 clk=!clk;
    reg [31:0] gold[0:15];
    int edge_num=0,start_edge,expected_start,expected_cycles,scalar,checked=0,phase=0;
    bit saw_busy=0,was_mark=0,was_x6=0;
    initial begin
        if(!$value$plusargs("START=%d",expected_start) || !$value$plusargs("CYCLES=%d",expected_cycles) ||
           !$value$plusargs("SCALAR=%d",scalar)) $fatal(1,"Missing trace interval");
        $readmemh("gold.hex",gold);
        repeat(20)@(negedge clk);#0.25 reset=0;
    end
    always @(posedge clk) if(!reset)begin
        edge_num++;
        if(busy===1)saw_busy=1;
        if(dut.cpu.RD_W===30 && !was_mark)begin
            if(dut.cpu.ResultW!==phase+1)$fatal(1,"Unexpected marker data %h",dut.cpu.ResultW);
            phase++;
            if(phase==1)begin
                if(edge_num!=expected_start)$fatal(1,"Start %d expected %d",edge_num,expected_start);
                start_edge=edge_num;$display("GATE_START %0d",edge_num);$stop;
            end
            if(phase==2)begin
                if(edge_num-start_edge!=expected_cycles || fault!==0 ||
                   (!scalar && (!saw_busy || done!==1)))$fatal(1,"Incorrect completion");
                $display("GATE_END %0d",edge_num);$stop;
            end
            if(phase==3)begin
                if(checked!=16 || fault!==0)$fatal(1,"Readback incomplete");
                $display("GATE_PASS %0d verified outputs, %0d cycles",checked,expected_cycles);$finish;
            end
        end
        if(phase==2 && dut.cpu.RD_W===6 && !was_x6)begin
            if(checked>=16 || dut.cpu.ResultW!==gold[checked])$fatal(1,"Incorrect output %0d",checked);
            checked++;
        end
        was_mark=(dut.cpu.RD_W===30);was_x6=(dut.cpu.RD_W===6);
    end
    initial #50000 $fatal(1,"Timed out at marker %d after %d outputs",phase,checked);
endmodule
