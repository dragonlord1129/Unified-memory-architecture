    reg [31:0] gold[0:511], stats[0:12];
    initial begin
        repeat(5) @(negedge clk); rstn=1;
        check('h24,'h43414c01,0);
        check('h28,{31'b0,SPLIT},0);
        check('h800,0,2);
        for(integer i=0;i<2;i++) begin
            $readmemh($sformatf("gold%0d.hex",26+i),gold);
            $readmemh($sformatf("stats%0d_%0d.hex",SPLIT,26+i),stats);
            write_cmd(i+1,0,26+i,15,0);
            write_cmd(0,0,27-i,15,2);
            wait(dut.finished || dut.failed);
            check(4,2,0);
            check('h2c,26+i,0);
            check('h30,i+1,0);
            for(integer j=0;j<13;j++)
                check(12'(j<7 ? 8+4*j : 52+4*(j-7)),stats[j],0);
            for(integer j=0;j<512;j++) check(12'(2048+4*j),gold[j],0);
            $display("CAL_AXI_PASS split=%d bank=%d cycles=%d",SPLIT,26+i,stats[0]);
        end
        $finish;
    end
    initial #60000000 $fatal(1,"timeout");
endmodule
