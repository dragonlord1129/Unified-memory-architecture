// Independent non-pipelined controller for the six firmware instructions.
// Fetch and execute never overlap. Every memory operation waits for its reply.
module serial_cpu #(parameter MEMFILE="cpu.hex")(
 input wire clk,rst,req_ready,rsp_valid,
 input wire [31:0] rsp_data,
 output wire req_valid,req_write,
 output wire [31:0] req_addr,req_wdata);
 reg [31:0] rom [0:1023], x [0:31], pc, ins;
 initial $readmemh(MEMFILE,rom);
 typedef enum logic [1:0] {FETCH, EXEC, WAIT_RSP} phase_t;
 phase_t state;
 wire [6:0] op=ins[6:0];
 wire [4:0] rd=ins[11:7];
 wire [31:0] a=x[ins[19:15]], b=x[ins[24:20]];
 wire [31:0] imm={{20{ins[31]}},ins[31:20]};
 wire [31:0] offset={{20{ins[31]}},ins[31:25],ins[11:7]};
 wire [31:0] disp={{19{ins[31]}},ins[31],ins[7],ins[30:25],ins[11:8],1'b0};
 assign req_write=op==7'h23;
 assign req_valid=rst && state==EXEC && (req_write || op==7'h03);
 assign req_addr=a+(req_write ? offset : imm);
 assign req_wdata=b;
 always @(posedge clk) begin
   if(!rst) begin
     pc<=0; state<=FETCH;
     for(integer i=0;i<32;i++) x[i]<=0;
   end else case(state)
     FETCH: begin
       if(pc[1:0]!=0 || pc>=4096) $fatal(1,"bad PC");
       ins<=rom[pc[11:2]]; state<=EXEC;
     end
     EXEC: begin
       if(req_valid) begin
         if(ins[14:12]!=2 || req_addr[1:0]!=0) $fatal(1,"bad data access");
         if(req_ready) state<=WAIT_RSP;
       end else begin
         if(ins[14:12]!=0) $fatal(1,"unsupported function");
         pc<=pc+4; state<=FETCH;
         case(op)
           7'h13: if(rd!=0) x[rd]<=a+imm;
           7'h33: begin
             if(ins[31:25]!=0 && ins[31:25]!=7'h20) $fatal(1,"bad ALU");
             if(rd!=0) x[rd]<=ins[30] ? a-b : a+b;
           end
           7'h63: if(a==b) pc<=pc+disp;
           default: $fatal(1,"bad instruction %h",ins);
         endcase
       end
     end
     WAIT_RSP: if(rsp_valid) begin
       if(!req_write && rd!=0) x[rd]<=rsp_data;
       state<=FETCH; pc<=pc+4;
     end
     default: $fatal(1,"bad state");
   endcase
 end
endmodule
