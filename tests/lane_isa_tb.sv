`timescale 1ns/1ps
module lane_isa_tb;
    reg [15:0] a,b;
    reg [3:0] opcode;
    wire [3:0] ctrl;
    wire [15:0] ref_y,y;
    gpu_main_decoder dec(.opcode(opcode),.ALUControl(ctrl));
    gpu_alu #(.WIDTH(16)) ref_alu(.A(a),.B(b),.ALUControl(ctrl),.result(ref_y));
    gpu_lane_isa compact(.A(a),.B(b),.ALUControl(ctrl),.result(y));
    integer i,j;
    reg [15:0] edge_values[0:5];
    initial begin
        edge_values[0]=0; edge_values[1]=1; edge_values[2]=16'h7fff;
        edge_values[3]=16'h8000; edge_values[4]=16'hffff; edge_values[5]=16'hfffe;
        for(i=0;i<1060;i=i+1) begin
            a=i<36 ? edge_values[i/6] : $urandom;
            b=i<36 ? edge_values[i%6] : $urandom;
            for(j=0;j<16;j=j+1) begin
                opcode=j; #1;
                if(ctrl>5 || ^y===1'bx || y!==ref_y)
                    $fatal(1,"opcode=%h ctrl=%h A=%h B=%h got=%h expected=%h",opcode,ctrl,a,b,y,ref_y);
            end
        end
        $display("PASS 16960 decoded lane comparisons");
        $finish;
    end
endmodule
