`timescale 1ns/1ps
module axi_tb #(parameter bit SPLIT=0);
    bit clk, rstn, av, wv, br, arv, rr;
    bit [11:0] aw, ar;
    bit [31:0] wd;
    bit [3:0] st;
    wire awr, wr, bv, arr, rv;
    wire [1:0] b, r;
    wire [31:0] rd;
    always #5 clk = !clk;
    uma_axi #(.SPLIT(SPLIT)) dut (
        .s_axi_aclk(clk), .s_axi_aresetn(rstn),
        .s_axi_awaddr(aw), .s_axi_awvalid(av), .s_axi_awready(awr), .s_axi_awprot(3'b0),
        .s_axi_wdata(wd), .s_axi_wstrb(st), .s_axi_wvalid(wv), .s_axi_wready(wr),
        .s_axi_bready(br), .s_axi_bvalid(bv), .s_axi_bresp(b),
        .s_axi_araddr(ar), .s_axi_arvalid(arv), .s_axi_arready(arr), .s_axi_arprot(3'b0),
        .s_axi_rdata(rd), .s_axi_rresp(r), .s_axi_rvalid(rv), .s_axi_rready(rr));
    task automatic write_cmd(input integer order, input [11:0] a, input [31:0] d,
                             input [3:0] mask, input [1:0] resp);
        begin
            @(negedge clk);
            aw=a; wd=d; st=mask; av=order!=2; wv=order!=1;
            @(posedge clk);
            if (!(awr && wr)) $fatal(1,"not ready");
            @(negedge clk);
            av=0; wv=0; aw='1; wd=0; st=0;
            if (order!=0) begin
                repeat(2) @(negedge clk);
                if (bv) $fatal(1,"early B");
                if(order==1) begin wv=1; wd=d; st=mask; end
                else begin av=1; aw=a; end
                @(negedge clk); av=0; wv=0;
            end
            repeat(3) begin
                @(negedge clk);
                if (!bv || b!==resp || awr || wr) $fatal(1,"B response %h",b);
            end
            br=1; @(negedge clk); br=0;
        end
    endtask
    task automatic check(input [11:0] a, input [31:0] expected, input [1:0] resp);
        begin
            @(negedge clk); ar=a; arv=1;
            @(posedge clk); if (!arr) $fatal(1,"AR stalled");
            @(negedge clk); arv=0; ar='1;
            repeat(2) begin
                if (!rv || r!==resp || rd!==expected || arr)
                    $fatal(1,"offset %h read %h/%h expected %h/%h",a,rd,r,expected,resp);
                @(negedge clk);
            end
            rr=1; @(negedge clk); rr=0;
        end
    endtask
    reg [31:0] gold[0:511], stats[0:6];
`ifdef FIR_INPUT
    reg [31:0] vector[0:539];
    initial begin
        $readmemh("vector.hex",vector);
        $readmemh("gold.hex",gold);
        repeat(5) @(negedge clk); rstn=1;
        check('h24,'h554d4103,0);
        write_cmd(0,'h400,1,1,2);
        write_cmd(0,'hc70,1,15,2);
        for(integer i=0;i<2;i++) begin
            for(integer j=0;j<540;j++)
                write_cmd(j%3,12'(1024+4*j),vector[j],15,0);
            write_cmd(0,0,26+i,15,0);
            write_cmd(0,'h400,0,15,2);
            wait(dut.finished || dut.failed);
            check(4,2,0);
            check('h30,i+1,0);
            check('h08,SPLIT ? (i==0 ? 5143 : 3603) : 2839,0);
            for(integer j=0;j<512;j++) check(12'(2048+4*j),gold[j],0);
            $display("PASS optical split=%d bank=%d",SPLIT,i);
        end
        $finish;
    end
    initial #2000000 $fatal(1,"optical timeout");
`elsif FIR_DUAL
    reg [31:0] stats26[0:6], stats27[0:6];
    initial begin
        $readmemh("gold.hex",gold);
        $readmemh("stats26.hex",stats26);
        $readmemh("stats27.hex",stats27);
        repeat(5) @(negedge clk); rstn=1;
        check('h24,'h554d4102,0);
        check('h28,{31'b0,SPLIT},0);
        check('h30,0,0);
        write_cmd(0,0,1,15,2);
        write_cmd(0,0,27,14,0);
        check('h30,0,0);
        for(integer i=0; i<4; i++) begin
            write_cmd(i%3,0,26+i%2,15,0);
            write_cmd(0,0,27-i%2,15,2);
            wait(dut.finished || dut.failed);
            check(4,2,0);
            check('h2c,26+i%2,0);
            check('h30,i+1,0);
            for(integer j=0;j<7;j++)
                check(12'(8+4*j),i%2==1 ? stats27[j] : stats26[j],0);
            for(integer j=0;j<512;j++) check(12'(2048+4*j),gold[j],0);
            $display("PASS split=%d launches=%d batch=%d",SPLIT,26+i%2,i+1);
        end
        $finish;
    end
    initial #5000000 $fatal(1,"dual timeout");
`else
    initial begin
        $readmemh("gold.hex",gold);
        $readmemh("stats.hex",stats);
        repeat(5) @(negedge clk); rstn=1;
        check('h24,'h554d4101,0);
        check('h28,{31'b0,SPLIT},0);
        check('h800,0,2);
        check(5,0,2);
        write_cmd(0,4,1,15,2);
        write_cmd(1,0,1,14,0);
        check(4,0,0);
        write_cmd(2,0,1,1,0);
        write_cmd(0,0,1,15,2);
        write_cmd(1,0,2,15,0);
        check(4,0,0);
        write_cmd(1,0,1,15,0);
        wait(dut.finished || dut.failed);
        check(4,2,0);
        for(integer i=0;i<7;i++) check(12'(8+4*i),stats[i],0);
        for(integer i=0;i<512;i++) check(12'(2048+4*i),gold[i],0);
        $display("PASS cycles=%0d total=%0d checked=512",stats[0],stats[6]);
        $finish;
    end
    initial #2000000 $fatal(1,"timeout");
`endif
endmodule
