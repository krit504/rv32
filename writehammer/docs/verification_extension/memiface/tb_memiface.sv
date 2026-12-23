`timescale 1ns/1ps
// tb_memiface: drives rtl/mem_model.sv (or a mutated copy) with two protocol-legal masters and logs, every cycle,
// (a) the VISIBLE interface: reset, requests (valid/we/addr) and completions (done, rdata[31:0]) and
// (b) independently recorded GROUND TRUTH: actual acceptance (ready) and the ownership of the transaction in flight.
// The external observer (observer.py) is only ever given (a). Ground truth (b) is used only to validate it.
//
// Sampling: "pre" = value in the cycle that ends at the rising edge (sampled at the edge, before NBA updates);
//           "post" = value just after the edge (sampled at the following falling edge).
// Masters hold valid and fields until their done pulse (no cancellation), then present the next request after GAP
// idle cycles (GAP=0: back-to-back, valid stays high). Scenario file: lines "I gap addr" / "D gap we addr".
module tb_memiface #(
    parameter int LAT = 3, parameter bit RANDOM = 1'b0, parameter int SEED = 5,
    parameter int RST_AT = -1,        // assert reset (async, 2 cycles) at this cycle if >= 0 (reset while busy)
    parameter int NCYC = 200
);
    localparam int LB = 128;
    logic clk = 1'b0, rst_n = 1'b0;
    always #5 clk = ~clk;
    logic i_valid = 0, d_valid = 0, d_we = 0;
    logic [31:0] i_addr = 0, d_addr = 0;
    logic [LB-1:0] d_wdata = 0;
    logic [15:0] d_be = 16'hffff;
    wire i_ready, d_ready, i_done, d_done;
    wire [LB-1:0] i_rdata, d_rdata;
    mem_model #(.WORDS(1024), .LINE_BYTES(16), .LATENCY(LAT), .RANDOM_LATENCY(RANDOM), .SEED(SEED), .INIT_FILE("")) dut (
        .clk(clk), .rst_n(rst_n), .i_valid(i_valid), .i_ready(i_ready), .i_addr(i_addr), .i_done(i_done), .i_rdata(i_rdata),
        .d_valid(d_valid), .d_ready(d_ready), .d_we(d_we), .d_addr(d_addr), .d_wdata(d_wdata), .d_be(d_be),
        .d_done(d_done), .d_rdata(d_rdata));

    int cyc = 0;
    // scenario
    int fd, n_i = 0, n_d = 0;
    int i_gap [0:255]; int i_a [0:255];
    int d_gap [0:255]; int d_w [0:255]; int d_a [0:255];
    string kind; int g, a, w;
    initial begin
        fd = $fopen("scenario.txt", "r");
        if (fd == 0) begin $display("TBFATAL no scenario.txt"); $fatal(1); end
        while (!$feof(fd)) begin
            if ($fscanf(fd, "%s", kind) == 1) begin
                if (kind == "I") begin void'($fscanf(fd, "%d %d", g, a)); i_gap[n_i] = g; i_a[n_i] = a; n_i++; end
                else if (kind == "D") begin void'($fscanf(fd, "%d %d %d", g, w, a)); d_gap[n_d] = g; d_w[n_d] = w; d_a[n_d] = a; n_d++; end
            end
        end
        $fclose(fd);
    end
    initial begin repeat (3) @(posedge clk); rst_n <= 1'b1; end
    initial if (RST_AT >= 0) begin
        wait (cyc == RST_AT); @(negedge clk); rst_n = 1'b0; repeat (2) @(negedge clk); rst_n = 1'b1;
    end

    // masters (NBA updates at the edge, so the edge samples below see the pre-edge values)
    int ip = 0, dp = 0, igc = -1, dgc = -1;   // pointer into script, gap counter (-1: not started)
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin i_valid <= 0; d_valid <= 0; igc = -1; dgc = -1; end
        else begin
            // I master
            if (i_valid && i_done) begin i_valid <= 0; ip = ip + 1; igc = -1; end
            if (!(i_valid && !i_done) && ip < n_i) begin
                if (igc < 0) igc = i_gap[ip];
                if (igc == 0) begin i_valid <= 1; i_addr <= i_a[ip] * 16; igc = -2; end
                else if (igc > 0) igc = igc - 1;
            end
            // D master
            if (d_valid && d_done) begin d_valid <= 0; dp = dp + 1; dgc = -1; end
            if (!(d_valid && !d_done) && dp < n_d) begin
                if (dgc < 0) dgc = d_gap[dp];
                if (dgc == 0) begin d_valid <= 1; d_we <= d_w[dp]; d_addr <= d_a[dp] * 16; d_wdata <= {4{32'(d_a[dp])}} ^ 128'(dp); dgc = -2; end
                else if (dgc > 0) dgc = dgc - 1;
            end
        end
    end

    // logging. Format (one line per cycle):
    // V cyc rst_n | i_valid i_addr d_valid d_we d_addr | i_done d_done d_rdata32 || G i_ready d_ready state sel_d
    always @(posedge clk) begin
        cyc <= cyc + 1;
        $display("V %0d %b | %b %0d %b %b %0d | %b %b %h || G %b %b %0d %b",
                 cyc, rst_n, i_valid, i_addr, d_valid, d_we, d_addr, i_done, d_done, (d_done ? d_rdata[31:0] : 32'(i_done ? i_rdata[31:0] : 0)),
                 i_ready, d_ready, dut.state, dut.sel_d);
        if (cyc >= NCYC) begin $display("END %0d", cyc); $finish; end
    end
endmodule
