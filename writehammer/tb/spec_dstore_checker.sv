`timescale 1ns/1ps
// spec_dstore_checker: independent transaction-level checker for the D$ requests, written from the
// documented requirements, not from the RTL's state machine:
//   spec docs/writehammer.md (Section 4 "Restricted (bypassed) store", T5.10 "a restricted store causes zero
//   data-array writes and memory receives the correct data (checked against a golden memory model)") and the
//   header of rtl/dcache.sv (interface text: stable request fields while dmiss, "the cache holds mem_valid
//   (and the request fields) until mem_done", line-aligned addresses, a bypassed store is a write of one word's
//   bytes (mem_be) at the word's lane, dirty line written back first, tr_* "one pulse per completed request:
//   type, address, size (1/2/4 from the byte enables), tr_bypass"; loads count the word = 4).
// Observation boundary: the core-side request pins of the D$ (addr, wdata, be, we, re, bypass, dmiss), the
// memory-side request pins (valid, we, addr, wdata, be, done, ready) and the trace outputs; plus a read-only
// view of the backing-memory word for the golden-memory comparison. It does not look at the D$ state.
// Obligations (each failure prints "SPECFAIL dstore cycle=<n> <id> <details>"):
//   S1  bypassed store: at most one full-line write-back (be all ones, same line) BEFORE exactly one store write
//   S2  the store write: line-aligned address of the store, mem_be == be at the word's lane (nothing else),
//       the enabled bytes of mem_wdata at that lane equal wdata (so a dropped store, a read instead of a write, a
//       wrong address, wrong byte enables, wrong or inverted data are all caught at the transaction)
//   S3  the request completes in the cycle of the final write's done (not before, not without a write)
//   S4  zero data-array writes (aw_valid) while a bypassed store is live
//   S5  golden memory: the cycle after completion, the stored bytes are in the backing memory word and the other
//       bytes of that word are unchanged
//   T1  tr_valid is high exactly in the completion cycle of a request (no missing, no duplicate pulse)
//   T2  tr_size == size of the byte enables for stores (1/2/4, legal patterns only); loads report 4
//   T3  tr_we == we, tr_addr == addr, tr_bypass == (we && bypass)
//   M1  memory request fields are held until done; mem_valid is not dropped before done
//   M2  every memory transaction is line aligned and belongs to a live core request (no unsolicited transaction)
//   M3  core-side request fields stay stable while the request is live
//   P1  progress, derived from the environment assumption: the memory completes an accepted request within
//       MAXLAT cycles and serves one request at a time; a D request therefore waits at most MAXLAT for an
//       in-flight I request and MAXLAT for itself, plus handshake slack, per transaction (<= 2 transactions per
//       request): bound = 2*(2*MAXLAT+3)+2 cycles. Not an arbitrary deadline.
module spec_dstore_checker #(
    parameter int LINE_BYTES = 16,
    parameter int MAXLAT = 10,
    parameter int MEMW = 256
)(
    input  logic                    clk,
    input  logic                    rst_n,
    input  logic [31:0]             addr,
    input  logic [31:0]             wdata,
    input  logic [3:0]              be,
    input  logic                    we,
    input  logic                    re,
    input  logic                    bypass,
    input  logic                    dmiss,
    input  logic                    aw_valid,
    input  logic                    tr_valid,
    input  logic                    tr_we,
    input  logic [31:0]             tr_addr,
    input  logic [2:0]              tr_size,
    input  logic                    tr_bypass,
    input  logic                    m_valid,
    input  logic                    m_we,
    input  logic [31:0]             m_addr,
    input  logic [8*LINE_BYTES-1:0] m_wdata,
    input  logic [LINE_BYTES-1:0]   m_be,
    input  logic                    m_done,
    input  logic                    m_ready,
    output logic [31:0]             memidx,     // word index whose content the tb returns in memword
    input  logic [31:0]             memword,
    output int                      fails,
    output int                      n_req, n_bypass_store, n_wb_before_store, n_backpressure_cycles, n_tr
);
    localparam int LB = $clog2(LINE_BYTES);
    localparam int BOUND = 2 * (2 * MAXLAT + 3) + 2;

    int cyc = 0;
    // request tracking
    logic in_req = 1'b0;
    int   req_cycles = 0;
    logic r_we, r_re, r_byp;
    logic [31:0] r_addr, r_wdata; logic [3:0] r_be;
    int   n_store_wr, n_wb, n_other;
    logic progress_reported;
    // transaction tracking
    logic tx_open = 1'b0, tx_accepted = 1'b0;
    logic t_we; logic [31:0] t_addr; logic [8*LINE_BYTES-1:0] t_wdata; logic [LINE_BYTES-1:0] t_be;
    // golden memory check scheduled for the next edge
    logic chk_pending = 1'b0;
    logic [31:0] chk_idx, chk_old; logic [3:0] chk_be; logic [31:0] chk_data;
    assign memidx = chk_pending ? chk_idx : r_addr[31:2] % MEMW;

    initial begin fails = 0; n_req = 0; n_bypass_store = 0; n_wb_before_store = 0; n_backpressure_cycles = 0; n_tr = 0; end

    task automatic fail(input string id, input string msg);
        fails = fails + 1;
        $display("SPECFAIL dstore cycle=%0d %s %s", cyc, id, msg);
    endtask

    function automatic int szof(input logic [3:0] b);
        case (b)
            4'b0001, 4'b0010, 4'b0100, 4'b1000: return 1;
            4'b0011, 4'b1100:                   return 2;
            4'b1111:                            return 4;
            default:                            return 0;
        endcase
    endfunction

    always @(posedge clk) if (rst_n) begin
        logic req_live, completing, closed_store_write;
        int wsel;
        logic [LINE_BYTES-1:0] exp_be;
        logic [8*LINE_BYTES-1:0] lane_mask;
        logic [31:0] line_addr;
        cyc = cyc + 1;
        req_live = we || re;
        completing = req_live && !dmiss;
        closed_store_write = 1'b0;

        // golden memory comparison scheduled by the previous completion
        if (chk_pending) begin
            for (int b = 0; b < 4; b++) begin
                if (chk_be[b] && memword[8*b +: 8] !== chk_data[8*b +: 8])
                    fail("S5", $sformatf("backing memory word %0d byte %0d = %h, stored %h", chk_idx, b, memword[8*b +: 8], chk_data[8*b +: 8]));
                if (!chk_be[b] && memword[8*b +: 8] !== chk_old[8*b +: 8])
                    fail("S5", $sformatf("backing memory word %0d byte %0d changed %h -> %h though not enabled", chk_idx, b, chk_old[8*b +: 8], memword[8*b +: 8]));
            end
            chk_pending = 1'b0;
        end

        // ---- trace pulse and field checks (T1..T3)
        if (tr_valid !== completing) fail("T1", $sformatf("tr_valid=%b but request completion=%b (we=%b re=%b dmiss=%b)", tr_valid, completing, we, re, dmiss));
        if (tr_valid === 1'b1 && completing) begin
            n_tr = n_tr + 1;
            if (we) begin
                if (szof(be) == 0) fail("T2", $sformatf("illegal byte-enable pattern %b from the core", be));
                else if (tr_size !== 3'(szof(be))) fail("T2", $sformatf("tr_size=%0d but byte enables %b give %0d (addr %h)", tr_size, be, szof(be), addr));
            end else if (tr_size !== 3'd4) fail("T2", $sformatf("load reported tr_size=%0d, documented 4", tr_size));
            if (tr_we !== we) fail("T3", $sformatf("tr_we=%b but we=%b", tr_we, we));
            if (tr_addr[31:2] !== addr[31:2]) fail("T3", $sformatf("tr_addr=%h but addr=%h", tr_addr, addr));
            if (tr_bypass !== (we && bypass)) fail("T3", $sformatf("tr_bypass=%b but we&&bypass=%b", tr_bypass, we && bypass));
        end

        // ---- core-side request tracking
        if (req_live) begin
            if (!in_req) begin
                in_req = 1'b1; req_cycles = 0; n_req = n_req + 1;
                r_we = we; r_re = re; r_byp = bypass; r_addr = addr; r_wdata = wdata; r_be = be;
                n_store_wr = 0; n_wb = 0; n_other = 0; progress_reported = 1'b0;
                if (we && bypass) n_bypass_store = n_bypass_store + 1;
            end else if (dmiss && (addr !== r_addr || wdata !== r_wdata || be !== r_be || we !== r_we || bypass !== r_byp))
                fail("M3", "core-side request fields changed while the request is live");
            req_cycles = req_cycles + 1;
            if (req_cycles > BOUND && !progress_reported) begin
                progress_reported = 1'b1;
                fail("P1", $sformatf("request live for %0d cycles, bound %0d (MAXLAT=%0d) derived from one-request-at-a-time memory", req_cycles, BOUND, MAXLAT));
            end
            if (we && bypass && aw_valid) fail("S4", "data-array write during a bypassed store");
        end

        wsel = (r_addr[LB-1:2]);
        line_addr = {r_addr[31:LB], {LB{1'b0}}};
        // ---- memory-side transaction tracking
        if (m_valid) begin
            if (!tx_open) begin
                tx_open = 1'b1; tx_accepted = 1'b0;
                t_we = m_we; t_addr = m_addr; t_wdata = m_wdata; t_be = m_be;
                if (!in_req) fail("M2", $sformatf("memory transaction with no live core request (we=%b addr=%h)", m_we, m_addr));
                if (m_addr[LB-1:0] !== '0) fail("M2", $sformatf("memory address %h not line aligned", m_addr));
            end else if (m_we !== t_we || m_addr !== t_addr || m_be !== t_be || (m_we && m_wdata !== t_wdata))
                fail("M1", "memory request fields changed before done");
            if (m_ready) tx_accepted = 1'b1;
            if (!tx_accepted) n_backpressure_cycles = n_backpressure_cycles + 1;
            if (m_done) begin
                // classify the transaction that just finished (bypassed stores only)
                if (in_req && r_we && r_byp) begin
                    exp_be = '0;
                    exp_be[4*wsel +: 4] = r_be;
                    if (!t_we) begin
                        fail("S2", $sformatf("bypassed store issued a memory READ (mem_we=0) at %h: the store is dropped", t_addr));
                        n_other = n_other + 1;
                    end else if (t_be == {LINE_BYTES{1'b1}}) begin
                        if (n_store_wr != 0) fail("S1", "line write-back after the store write");
                        else if (n_wb != 0) fail("S1", "second write-back before the store write");
                        else if (t_addr[31:LB] !== r_addr[31:LB]) fail("S1", $sformatf("write-back to another line %h", t_addr));
                        else begin n_wb = n_wb + 1; n_wb_before_store = n_wb_before_store + 1; end
                    end else begin
                        if (n_store_wr != 0) fail("S2", "second store write for one store (duplicate)");
                        if (t_addr[31:LB] !== r_addr[31:LB]) fail("S2", $sformatf("store write address %h, store address %h", t_addr, r_addr));
                        if (t_be !== exp_be) fail("S2", $sformatf("store write mem_be=%b, expected %b (be=%b lane %0d)", t_be, exp_be, r_be, wsel));
                        for (int b = 0; b < 4; b++)
                            if (r_be[b] && t_wdata[8*(4*wsel + b) +: 8] !== r_wdata[8*b +: 8])
                                fail("S2", $sformatf("store write data byte %0d = %h, store data %h", b, t_wdata[8*(4*wsel + b) +: 8], r_wdata[8*b +: 8]));
                        n_store_wr = n_store_wr + 1;
                        closed_store_write = 1'b1;
                    end
                end
                tx_open = 1'b0;
            end
        end else if (tx_open) begin
            fail("M1", "mem_valid dropped before mem_done");
            tx_open = 1'b0;
        end

        // ---- completion
        if (completing && in_req) begin
            if (r_we && r_byp) begin
                if (n_store_wr != 1) fail("S3", $sformatf("bypassed store completed with %0d store write(s)", n_store_wr));
                else if (!closed_store_write) fail("S3", "bypassed store completed in a cycle other than the final write's done");
                chk_pending = 1'b1; chk_idx = r_addr[31:2] % MEMW; chk_old = memword; chk_be = r_be; chk_data = r_wdata;
            end
            in_req = 1'b0;
        end
    end
endmodule
