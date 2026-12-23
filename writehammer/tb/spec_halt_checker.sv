`timescale 1ns/1ps
// spec_halt_checker: independent behavioural checker for the HALT report, written from the documented
// requirement (tb/sys_monitor.sv header and spec T1.3): "The HALT report is printed one cycle after the
// HALT store so the counters include the cycle that store spent in Memory."
// It reads only the MMIO store port (mmio_we/addr/wdata) and the monitor's outputs (halted, exit_code);
// it shares no code and no internal state with sys_monitor.
// Time base: cyc counts clock edges with rst_n high, 1-based. The HALT store is sampled at edge k.
//   edge k+1: the report event happens (the monitor prints HALT and PERF here and sets halted)
//   edge k+2: halted must read 1 (pre-edge sample) and exit_code must equal the store's data
// Checked here (assertion-style, FAIL lines carry the cycle): accepted HALT store -> halted at k+2 and
// not earlier; exit_code == stored value; halted never falls; halted never rises without an accepted
// HALT store; a second HALT store after the first is ignored (exit_code unchanged).
// Printed for the Python side (tests/spec_checks.py), which checks the stdout lines against them:
//   "SPEC store k=<k> code=<c>"  at k (1 ns after the edge), "SPEC tick <n>" 1 ns after each edge from k
//   to k+4 (so a line printed AT edge k+1 sits between tick k and tick k+1), "SPEC expect_cycles=<n>".
// Window model, from the monitor header text: counting is on from reset; START (+0x04) restarts it, the
// window holds the cycles after the START store up to and including the STOP (+0x08) store's cycle.
// Does not check: instret / stall / flush / miss columns (tests/perf_tests.py owns them).
module spec_halt_checker (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        mmio_we,
    input  logic [31:0] mmio_addr,
    input  logic [31:0] mmio_wdata,
    input  logic        halted,
    input  logic [31:0] exit_code,
    output int          fails,
    output logic        finished        // 1 once the post-HALT observation window (k+4) has passed
);
    int cyc = 0;
    int k = -1;
    logic [31:0] code;
    logic [31:0] first_code;
    int start_edge = 0;      // last START edge (0 = counting since reset)
    int stop_edge = -1;      // first STOP edge after the last START (-1 = none)
    int expect_cycles = 0;
    logic prev_halted = 1'b0;
    logic seen = 1'b0;

    initial begin fails = 0; finished = 1'b0; end

    task automatic fail(input string msg);
        fails = fails + 1;
        $display("SPECFAIL halt cycle=%0d %s", cyc, msg);
    endtask

    always @(posedge clk) if (rst_n) begin
        cyc = cyc + 1;
        // sample (pre-edge) values
        if (seen) begin
            if (cyc == k + 1 && halted) fail($sformatf("premature HALT report: halted already 1 at the sample of edge k+1 (k=%0d)", k));
            if (cyc == k + 2 && !halted) fail($sformatf("HALT report missing or late: HALT store at cycle %0d, halted must read 1 at cycle %0d", k, k + 2));
            if (cyc == k + 2 && halted && exit_code !== code) fail($sformatf("wrong exit code: stored %0d, reported %0d", code, exit_code));
            if (cyc > k + 2 && halted && exit_code !== code) fail($sformatf("exit code changed after the report: %0d -> %0d", code, exit_code));
        end else if (halted) begin
            fail("unsolicited HALT report: halted is 1 but no HALT store was accepted");
        end
        if (prev_halted && !halted) fail("halted fell after the report");
        prev_halted = halted;
        // MMIO stores (sampled this edge)
        if (mmio_we) begin
            case (mmio_addr[7:0])
                8'h00: if (!seen) begin
                    seen = 1'b1; k = cyc; code = mmio_wdata; first_code = mmio_wdata;
                    expect_cycles = ((stop_edge >= 0 && stop_edge <= k) ? stop_edge : k) - start_edge;
                    $display("SPEC expect_cycles=%0d", expect_cycles);
                    #1 $display("SPEC store k=%0d code=%0d", k, code);
                end
                8'h04: if (!seen) begin start_edge = cyc; stop_edge = -1; end
                8'h08: if (!seen && stop_edge < 0) stop_edge = cyc;
                default: ;
            endcase
        end
    end

    // tick lines, 1 ns after each edge, from the store edge to k+4
    always @(posedge clk) if (rst_n) begin
        #1;
        if (seen && cyc >= k && cyc <= k + 4) $display("SPEC tick %0d", cyc);
        if (seen && cyc >= k + 4) finished = 1'b1;
    end
endmodule
