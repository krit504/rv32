// miter.sv: paired formal harness. Model A = unmodified rtl/mem_model.sv (module renamed mem_model_a); model B = variant
// (mem_model_b). Both get IDENTICAL input histories. Observation boundary = the six port outputs (i_/d_ ready, done, rdata);
// dbg_accept (the internal "request latched" edge) is an extra observation used only by PROP_ACCEPT.
// Exactly one PROP_* define selects the asserted property per run. LEGAL (default) constrains the environment.
module miter #(parameter int L = 2, parameter int LB = 16, parameter int W = 8) (
    input logic clk, input logic rst_n_free,
    input logic i_valid, input logic [31:0] i_addr,
    input logic d_valid, input logic d_we, input logic [31:0] d_addr, input logic [8*LB-1:0] d_wdata, input logic [LB-1:0] d_be);
    // ---- matched initial state: both models start in reset; reset is released after cycle 0 and never reasserted
    logic init = 1'b1;
    always_ff @(posedge clk) init <= 1'b0;
    wire rst_n = !init;
    wire iv = init ? 1'b0 : i_valid;     // no request in the reset cycle
    wire dv = init ? 1'b0 : d_valid;

    logic a_i_ready, a_i_done, a_d_ready, a_d_done, a_dbg, b_i_ready, b_i_done, b_d_ready, b_d_done, b_dbg;
    logic [8*LB-1:0] a_i_rdata, a_d_rdata, b_i_rdata, b_d_rdata;
    mem_model_a #(.WORDS(W), .LINE_BYTES(LB), .LATENCY(L)) A(.clk(clk), .rst_n(rst_n), .i_valid(iv), .i_ready(a_i_ready), .i_addr(i_addr), .i_done(a_i_done), .i_rdata(a_i_rdata),
        .d_valid(dv), .d_ready(a_d_ready), .d_we(d_we), .d_addr(d_addr), .d_wdata(d_wdata), .d_be(d_be), .d_done(a_d_done), .d_rdata(a_d_rdata), .dbg_accept(a_dbg));
    mem_model_b #(.WORDS(W), .LINE_BYTES(LB), .LATENCY(L)) B(.clk(clk), .rst_n(rst_n), .i_valid(iv), .i_ready(b_i_ready), .i_addr(i_addr), .i_done(b_i_done), .i_rdata(b_i_rdata),
        .d_valid(dv), .d_ready(b_d_ready), .d_we(d_we), .d_addr(d_addr), .d_wdata(d_wdata), .d_be(d_be), .d_done(b_d_done), .d_rdata(b_d_rdata), .dbg_accept(b_dbg));

`ifndef ILLEGAL
    // ---- legal environment (documented port protocol): a master holds valid and its request fields until done; addresses are
    // line aligned and inside the array. "done" here is model A's (the reference); for a variant whose done differs the
    // histories are still legal for A, and the pair/contract properties say whether they are also legal for B.
    logic ip = 1'b0, dp = 1'b0;                       // a request is outstanding (registered view)
    logic [31:0] ia_q, da_q; logic dwe_q; logic [8*LB-1:0] dw_q; logic [LB-1:0] db_q;
    always_ff @(posedge clk) begin
        ip <= iv && !a_i_done;  ia_q <= i_addr;
        dp <= dv && !a_d_done;  da_q <= d_addr; dwe_q <= d_we; dw_q <= d_wdata; db_q <= d_be;
    end
    always @* begin
        assume (i_addr % LB == 0 && i_addr < W*4);
        assume (d_addr % LB == 0 && d_addr < W*4);
        if (ip) assume (iv && i_addr == ia_q);
        if (dp) assume (dv && d_addr == da_q && d_we == dwe_q && d_wdata == dw_q && d_be == db_q);
    end
`endif

    // ---- per-model documented obligations (OB1 accept in the idle cycle, OB2 done exactly L cycles after acceptance)
    // inf/age are computed from the PORT PINS only (external view): acceptance = valid && ready.
    logic a_inf = 1'b0, b_inf = 1'b0; logic [4:0] a_age = '0, b_age = '0;
    wire a_acc = (iv && a_i_ready) || (dv && a_d_ready);
    wire b_acc = (iv && b_i_ready) || (dv && b_d_ready);
    wire a_done = a_i_done || a_d_done, b_done = b_i_done || b_d_done;
    always_ff @(posedge clk) begin
        if (!init) begin
            if (a_acc) begin a_inf <= 1'b1; a_age <= 5'd1; end else if (a_inf) begin if (a_done) a_inf <= 1'b0; a_age <= a_age + 5'd1; end
            if (b_acc) begin b_inf <= 1'b1; b_age <= 5'd1; end else if (b_inf) begin if (b_done) b_inf <= 1'b0; b_age <= b_age + 5'd1; end
        end
    end

    always @* if (!init) begin
`ifdef PROP_OB1_B
        assert ((b_inf || !(iv || dv) || b_i_ready || b_d_ready));
`endif
`ifdef PROP_OB2_B
        assert (b_acc || !b_inf || (b_done == (b_age == 5'(L))));
`endif
`ifdef PROP_OB1_A
        assert ((a_inf || !(iv || dv) || a_i_ready || a_d_ready));
`endif
`ifdef PROP_OB2_A
        assert (a_acc || !a_inf || (a_done == (a_age == 5'(L))));
`endif
`ifdef PROP_NOREADY       // done + rdata (valid only in its done cycle): identical histories
        assert (a_i_done == b_i_done && a_d_done == b_d_done);
        assert (!a_i_done || a_i_rdata == b_i_rdata);
        assert (!a_d_done || a_d_rdata == b_d_rdata);
`endif
`ifdef PROP_NOREADY_WRONGBIND   // control: B's done outputs bound to the wrong port
        assert (a_i_done == b_d_done && a_d_done == b_i_done);
`endif
`ifdef PROP_FULL          // adds the ready pins
        assert (a_i_ready == b_i_ready && a_d_ready == b_d_ready);
        assert (a_i_done == b_i_done && a_d_done == b_d_done);
        assert (!a_i_done || a_i_rdata == b_i_rdata);
        assert (!a_d_done || a_d_rdata == b_d_rdata);
`endif
`ifdef PROP_ACCEPT        // the internal acceptance event
        assert (a_dbg == b_dbg);
`endif
`ifdef COVER_DONE
        cover (!init && a_d_done && !d_we && b_d_done);
`endif
    end
`ifdef COVER_DONE
    always @* cover (!init && a_i_done && b_i_done);
`endif
endmodule
