`timescale 1ns/1ps
// ============================================================================
// No-hazard integration test for rv32_top_pipelined.
//
// Loads program.hex (must sit in the simulator's run directory, since imem
// itself does $readmemh("program.hex", mem) internally) and runs the program
// listed below. Every register write in this program is spaced at least 3
// instructions from any earlier write to the same register, which is the
// minimum gap this design's regfile (falling-edge write, per spec) supports
// without forwarding — see the x19/x22 pair for the exact 3-instruction
// boundary case, deliberately included to exercise it.
//
// No branch is taken and neither jal nor jalr appears, since this design has
// no flush logic yet (out of scope per the pipelined spec, Note 5) and a
// taken redirect would corrupt the two already-fetched instructions behind it.
//
// Program (see encode.py for the exact encoder used to produce program.hex):
//   0  addi x1,  x0, 5
//   1  addi x2,  x0, 10
//   2  addi x3,  x0, -3
//   3  lui  x4,  0x12345
//   4  auipc x5, 0x1
//   5  add  x6,  x1, x2
//   6  sub  x7,  x2, x1
//   7  and  x8,  x1, x2
//   8  or   x9,  x1, x2
//   9  xor  x10, x1, x2
//  10  slt  x11, x3, x1
//  11  sltu x12, x3, x1
//  12  sll  x13, x1, x2
//  13  srl  x14, x3, x1
//  14  sra  x15, x3, x1
//  15  addi x16, x1, 100
//  16  beq  x1,  x3, 40      (not taken: x1 != x3)
//  17  sw   x6,  0(x0)
//  18  lw   x17, 0(x0)
//  19  addi x19, x0, 42      (writer for the 3-gap test)
//  20  addi x20, x0, 1
//  21  addi x21, x0, 2
//  22  add  x22, x19, x0     (reader, gap = 3: same-cycle W/D falling-edge case)
//  23..26  addi x0, x0, 0    (drain)
// ============================================================================

module tb_rv32_top_pipelined #(
    parameter int FORWARDING  = 1,
    parameter bit CACHES_ON   = 1'b1,
    parameter int MEM_LATENCY = 10,
    // Watchdog bound in cycles after reset release. Documented in README: must
    // exceed the worst legal completion time, roughly
    //   (N + 4) + (N/4 + 2) * (MEM_LATENCY + 3) + 2 * (MEM_LATENCY + 3)
    // cycles (N = program length); 20000 covers MEM_LATENCY up to ~500.
    // Override with -Ptb_rv32_top_pipelined.WATCHDOG=<cycles>.
    parameter int WATCHDOG    = 20000,
    parameter int EXPECTED_INSTR = 27   // length of the program encode.py emits
);

    logic clk;
    logic rst_n;

    rv32_top_pipelined #(.FORWARDING(FORWARDING), .CACHES_ON(CACHES_ON),
                         .MEM_LATENCY(MEM_LATENCY)) dut (
        .clk(clk),
        .rst_n(rst_n)
    );

    // 100 MHz clock
    initial clk = 1'b0;
    always #5 clk = ~clk;

    // async active-low reset, held for 3 cycles
    initial begin
        rst_n = 1'b0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;
    end

    // ---- expected final register values (computed by encode.py's reference model) ----
    localparam int NUM_CHECKS = 21;
    localparam int EXPECTED_CHECKS = 21;   // original acceptance count; a shrunken check list must fail
    int          check_reg [NUM_CHECKS];
    logic [31:0] check_val [NUM_CHECKS];

    initial begin
        check_reg[0]=1;  check_val[0]=32'h00000005;
        check_reg[1]=2;  check_val[1]=32'h0000000a;
        check_reg[2]=3;  check_val[2]=32'hfffffffd;
        check_reg[3]=4;  check_val[3]=32'h12345000;
        check_reg[4]=5;  check_val[4]=32'h00001010;
        check_reg[5]=6;  check_val[5]=32'h0000000f;
        check_reg[6]=7;  check_val[6]=32'h00000005;
        check_reg[7]=8;  check_val[7]=32'h00000000;
        check_reg[8]=9;  check_val[8]=32'h0000000f;
        check_reg[9]=10; check_val[9]=32'h0000000f;
        check_reg[10]=11; check_val[10]=32'h00000001;
        check_reg[11]=12; check_val[11]=32'h00000000;
        check_reg[12]=13; check_val[12]=32'h00001400;
        check_reg[13]=14; check_val[13]=32'h07ffffff;
        check_reg[14]=15; check_val[14]=32'hffffffff;
        check_reg[15]=16; check_val[15]=32'h00000069;
        check_reg[16]=17; check_val[16]=32'h0000000f;
        check_reg[17]=19; check_val[17]=32'h0000002a;
        check_reg[18]=20; check_val[18]=32'h00000001;
        check_reg[19]=21; check_val[19]=32'h00000002;
        check_reg[20]=22; check_val[20]=32'h0000002a;
    end

    // ---- per-cycle trace (only with +TRACE) ----
    bit trace_on;
    initial trace_on = $test$plusargs("TRACE");
    always @(posedge clk) begin
        if (rst_n && trace_on) begin
            $display("t=%0t  InstrD=%h  RD1E=%h RD2E=%h  ALUResultM=%h  ReadDataW=%h  ResultW=%h  RdW=%0d RegWriteW=%b  StallF=%b StallD=%b StallE=%b imiss=%b dmiss=%b PCPlus4W=%h",
                $time, dut.InstrD_from_FETCH, dut.RD1E, dut.RD2E, dut.ALUResultM,
                dut.ReadDataW, dut.ResultW, dut.RdW, dut.RegWriteW,
                dut.StallF, dut.StallD, dut.StallE, dut.imiss, dut.dmiss, dut.PCPlus4W);
        end
    end

    // ---- program length, derived from the image the DUT actually loads ----
    // imem / backing_mem both $readmemh("program.hex") from the run directory.
    int n_instr;
    int fd;
    reg [8*80-1:0] line;
    int nchar;
    initial begin
        n_instr = 0;
        fd = $fopen("program.hex", "r");
        if (fd == 0) begin
            $display("DEMO_RESULT FAIL reason=missing_image (program.hex not readable in run directory)");
            $fatal(1, "missing program.hex");
        end
        while (!$feof(fd)) begin
            nchar = $fgets(line, fd);
            if (nchar > 1) n_instr = n_instr + 1;   // blank lines (just "\n") are not instructions
        end
        $fclose(fd);
    end

    // ---- retirement tracker (Writeback sampled at negedge, same edge as the regfile write) ----
    // Bubbles carry PCPlus4W == 0 (f_d_reg / d_e_reg flush to zero); a real instruction at
    // PC p carries p+4. A frozen W stage repeats the same value and is de-duplicated.
    // Retirement must be strictly sequential (the program has no taken redirect).
    int          retired;
    int          retired_at_marker; // retirements up to and including the final program instruction
    logic [31:0] last_w;
    bit          marker_seen;      // final program instruction has reached W
    int          unknown_cnt;      // X/Z in required state after reset release
    int          order_err;
    time         last_wr_time;
    int          last_wr_reg;
    logic [31:0] last_wr_val;
    logic [31:0] last_wr_pc;
    int          cycles;
    initial begin
        retired = 0; retired_at_marker = 0; last_w = 0; marker_seen = 0; unknown_cnt = 0; order_err = 0;
        last_wr_time = 0; last_wr_reg = -1; last_wr_val = 0; last_wr_pc = 0; cycles = 0;
    end

    // X/Z is policed only up to the marker: words past the program end are uninitialised in imem
    // (caches-off) and legitimately unknown; they reach W only after the sample point.
    always @(negedge clk) if (rst_n === 1'b1) begin
        cycles = cycles + 1;
        if (!marker_seen && ((^{dut.PCPlus4W, dut.RegWriteW, dut.RdW, dut.StallF, dut.StallD, dut.StallE,
               dut.FlushD, dut.FlushE}) === 1'bx
            || (dut.RegWriteW === 1'b1 && dut.RdW !== 5'd0 && (^dut.ResultW) === 1'bx))) begin
            if (unknown_cnt == 0)
                $display("UNKNOWN_STATE t=%0t PCPlus4W=%h RegWriteW=%b RdW=%0d ResultW=%h", $time,
                         dut.PCPlus4W, dut.RegWriteW, dut.RdW, dut.ResultW);
            unknown_cnt = unknown_cnt + 1;
        end
        if (dut.RegWriteW === 1'b1 && dut.RdW !== 5'd0) begin
            last_wr_time = $time; last_wr_reg = dut.RdW; last_wr_val = dut.ResultW;
            last_wr_pc = dut.PCPlus4W - 4;
        end
        if (dut.PCPlus4W !== 32'd0 && dut.PCPlus4W !== last_w && (^dut.PCPlus4W) !== 1'bx) begin
            if (dut.PCPlus4W !== last_w + 32'd4) begin
                order_err = order_err + 1;
                $display("RETIRE_ORDER t=%0t PCPlus4W=%h after %h", $time, dut.PCPlus4W, last_w);
            end
            last_w = dut.PCPlus4W;
            retired = retired + 1;
            if (trace_on) $display("RETIRE t=%0t pc=%h #%0d", $time, dut.PCPlus4W - 4, retired);
            if (n_instr > 0 && dut.PCPlus4W == 32'(4 * n_instr)) begin
                marker_seen = 1;
                retired_at_marker = retired;
                if (trace_on) $display("MARKER t=%0t final program instruction in W", $time);
            end
        end
    end

    // ---- run: wait for the program-derived terminal retirement, then check ----
    int pass_count, fail_count;
    logic [31:0] actual;
    task automatic fail_now(input string why);
        $display("DEMO_RESULT FAIL reason=%0s cycles=%0d retired=%0d", why, cycles, retired);
        $fatal(1, "%0s", why);
    endtask

    initial begin
        pass_count = 0;
        fail_count = 0;

        // wait for completion or the watchdog
        wait (rst_n === 1'b1);
        while (!marker_seen && cycles < WATCHDOG) @(negedge clk);
        if (!marker_seen)
            fail_now($sformatf("watchdog_expired(bound=%0d cycles, retired=%0d/%0d)", WATCHDOG, retired, n_instr));

        // Marker negedge: the final W-stage write (if any) is committed by the regfile's
        // negedge NBA at this edge. Sample one full posedge later, after it has settled.
        @(posedge clk); #1;

        $display("\n===== Register File Check =====");
        for (int i = 0; i < NUM_CHECKS; i++) begin
            actual = dut.u_regfile.regs[check_reg[i]];
            if (actual === check_val[i]) begin
                $display("PASS  x%0d = %h", check_reg[i], actual);
                pass_count = pass_count + 1;
            end else begin
                $display("FAIL  x%0d = %h  (expected %h)", check_reg[i], actual, check_val[i]);
                fail_count = fail_count + 1;
            end
        end

        $display("\n%0d PASS, %0d FAIL", pass_count, fail_count);
        $display("COMPLETION cycles=%0d retired_at_marker=%0d/%0d last_arch_write: x%0d=%h pc=%h at t=%0t; sampled t=%0t",
                 cycles, retired_at_marker, n_instr, last_wr_reg, last_wr_val, last_wr_pc, last_wr_time, $time);
        if (fail_count == 0)
            $display("ALL CHECKS PASSED");
        else
            $display("SOME CHECKS FAILED");

        if (NUM_CHECKS != EXPECTED_CHECKS || pass_count + fail_count != EXPECTED_CHECKS) fail_now("missing_checks");
        if (n_instr != EXPECTED_INSTR) fail_now($sformatf("image_length_mismatch(%0d != %0d)", n_instr, EXPECTED_INSTR));
        if (retired_at_marker != n_instr) fail_now($sformatf("retired_count_mismatch(%0d != %0d)", retired_at_marker, n_instr));
        if (order_err != 0) fail_now("retirement_order_violation");
        if (unknown_cnt != 0) fail_now($sformatf("unknown_state(%0d cycles with X/Z)", unknown_cnt));
        if (fail_count != 0) fail_now($sformatf("register_mismatch(%0d of %0d)", fail_count, NUM_CHECKS));
        $display("DEMO_RESULT PASS checks=%0d/%0d retired=%0d cycles=%0d", pass_count, NUM_CHECKS, retired_at_marker, cycles);
        $finish;
    end

endmodule
