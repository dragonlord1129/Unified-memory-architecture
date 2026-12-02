`timescale 1ns/1ps
module timing_tb;
    reg clk=0, reset=1;
    wire busy, done, fault;
    always #10 clk = !clk; // 50 MHz for the activity and timing-simulation experiment
    uma_soc dut(.clk(clk), .reset(reset), .busy(busy), .done(done), .fault(fault));
    realtime started;
    initial begin
        repeat (12) @(negedge clk);
        reset = 0;
        wait (busy === 1'b1);
        started=$realtime;
        $display("ACTIVITY_BEGIN %0.3f ns",started);
        $stop;
        wait (done === 1'b1);
        $display("ACTIVITY_END %0.3f ns duration_ns=%0.3f",$realtime,$realtime-started);
        $stop;
        // Firmware branches to FAIL on any wrong output. Reaching START #2
        // is external evidence that all 16 first-launch comparisons succeeded.
        wait (busy === 1'b0);
        wait (busy === 1'b1);
        wait (done === 1'b0);
        wait (done === 1'b1);
        if (fault !== 1'b0) $fatal(1,"fault asserted");
        $display("TIMING_PASS second launch completed after first 16 CPU comparisons");
        $finish;
    end
    initial #50000 $fatal(1,"timing simulation timed out");
endmodule
