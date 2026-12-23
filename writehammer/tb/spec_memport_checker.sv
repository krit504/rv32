`timescale 1ns/1ps
// spec_memport_checker: independent protocol checker for one request port of the shared memory (mem_model),
// written from the port protocol text in rtl/mem_model.sv ("the master holds valid and the request fields until
// done; ready pulses in the cycle the request is accepted (valid && ready is the handshake); done is high for
// exactly one cycle, LATENCY cycles after acceptance (acceptance cycle = cycle 0); with RANDOM_LATENCY a value in
// 1 .. 2*LATENCY-1; line transfers use line-aligned addresses") and rtl/icache.sv / dcache.sv ("mem_valid is held
// (with mem_addr, the line-aligned address) until mem_done").
// Obligations (SPECFAIL memport cycle=<n> <port> <id> ...):
//   H1 ready only while valid, at most one acceptance per request
//   H2 done only for an accepted request, exactly once, d = (done cycle - acceptance cycle) within [MINLAT, MAXLAT]
//   H3 valid and the address are held until done (valid must still be 1 in the done cycle)
//   H4 the address is line aligned
//   P1 progress (priority D port only, CHECK_P1=1): an offered request is accepted and completed within 2*MAXLAT+3
//      cycles of valid rising: the memory serves one request at a time and the D port has priority, so it waits for at most
//      the one in-flight (I) request. The I port is not bounded: with D priority it can wait behind consecutive D requests
//      (starvation freedom is not promised by the documentation); once accepted its done is bounded by H2.
module spec_memport_checker #(
    parameter string NAME = "port",
    parameter int LINE_BYTES = 16,
    parameter int MINLAT = 1,
    parameter int MAXLAT = 1,
    parameter bit CHECK_P1 = 1'b0   // 1 only for the priority (D) port: it waits for at most one in-flight request
)(
    input  logic        clk,
    input  logic        rst_n,
    input  logic        valid,
    input  logic        ready,
    input  logic        done,
    input  logic [31:0] addr,
    output int          fails
);
    localparam int LB = $clog2(LINE_BYTES);
    int cyc = 0, t0 = 0, acc = 0;
    logic open = 1'b0, accepted = 1'b0, reported = 1'b0;
    logic [31:0] a0;
    initial fails = 0;
    task automatic fail(input string id, input string msg);
        fails = fails + 1;
        $display("SPECFAIL memport cycle=%0d %s %s %s", cyc, NAME, id, msg);
    endtask
    always @(posedge clk) if (rst_n) begin
        cyc = cyc + 1;
        if (ready && !valid) fail("H1", "ready without valid");
        if (valid) begin
            if (!open) begin
                open = 1'b1; accepted = 1'b0; reported = 1'b0; t0 = cyc; a0 = addr;
                if (addr[LB-1:0] !== '0) fail("H4", $sformatf("address %h not line aligned", addr));
            end else if (addr !== a0) fail("H3", $sformatf("address changed %h -> %h before done", a0, addr));
            if (ready) begin
                if (accepted) fail("H1", "second acceptance of one request");
                accepted = 1'b1; acc = cyc;
            end
            if (CHECK_P1 && cyc - t0 > 2 * MAXLAT + 3 && !reported) begin
                reported = 1'b1;
                fail("P1", $sformatf("request offered for %0d cycles without completing (bound %0d, MAXLAT %0d)", cyc - t0, 2 * MAXLAT + 3, MAXLAT));
            end
        end else if (open && !done) begin
            fail("H3", "valid dropped before done");
            open = 1'b0;
        end
        if (done) begin
            if (!open || !accepted) fail("H2", "done without an accepted request");
            else begin
                if (!valid) fail("H3", "valid low in the done cycle");
                if (cyc - acc < MINLAT || cyc - acc > MAXLAT)
                    fail("H2", $sformatf("done %0d cycles after acceptance, documented %0d..%0d", cyc - acc, MINLAT, MAXLAT));
            end
            open = 1'b0;
        end
    end
endmodule
