`timescale 1ns/1ps
// tb_spec: runs program.hex on rv32_top_pipelined with the MMIO monitor and the independent specification
// checkers (spec_halt_checker, spec_dstore_checker). Same stimulus plumbing as tb_prog (parameters, plusargs).
// Output: the monitor's lines (HALT, PERF, ...), the checkers' SPEC*/SPECFAIL lines, and at the end
//   SPEC_SUMMARY halt_fails=<n> dstore_fails=<n> halted=<0|1> req=<n> bypass_stores=<n> wb_before_store=<n> backpressure=<n> tr=<n>
// or "TIMEOUT after <n> cycles" (hung simulation guard; a timeout is never a pass).
// Checks: via the two checker modules. The Python side (tests/spec_checks.py) judges the stdout.
module tb_spec #(
    parameter bit CACHES = 1'b1,
    parameter int LAT = 2,
    parameter int FWD = 1,
    parameter int MAXCYC = 20000,
    parameter int MEMW = 256,
    parameter bit IMAGE = 1'b0,
    parameter bit RANDLAT = 1'b0,
    parameter int MEM_SEED = 1,
    parameter int DCB = 2048,
    parameter int LINEB = 16,
    parameter int DETECTOR = 0,
    parameter int WG_MODE = 0,
    parameter int WG_WINDOW = 10000,
    parameter int WG_THRESHOLD = 1000,
    parameter int WG_M = 16
);
    logic clk = 1'b0, rst_n = 1'b0;
    always #5 clk = ~clk;
    initial begin repeat (3) @(posedge clk); #1 rst_n = 1'b1; end

    logic        mmio_we;
    logic [31:0] mmio_addr, mmio_wdata;
    logic        dc_tr_valid, dc_tr_we, dc_tr_bypass, dc_aw_valid;
    logic [31:0] dc_tr_addr;
    logic [2:0]  dc_tr_size;
    rv32_top_pipelined #(.FORWARDING(FWD), .CACHES_ON(CACHES), .MEM_LATENCY(LAT), .MEM_WORDS(MEMW),
                         .DMEM_FROM_IMAGE(IMAGE), .MEM_RANDOM_LATENCY(RANDLAT), .MEM_SEED(MEM_SEED),
                         .DCACHE_BYTES(DCB), .LINE_BYTES(LINEB),
                         .DETECTOR(DETECTOR), .WG_MODE(WG_MODE), .WG_WINDOW(WG_WINDOW), .WG_THRESHOLD(WG_THRESHOLD),
                         .WG_M(WG_M)) dut (
        .clk(clk), .rst_n(rst_n),
        .mmio_we(mmio_we), .mmio_addr(mmio_addr), .mmio_wdata(mmio_wdata),
        .dc_tr_valid(dc_tr_valid), .dc_tr_we(dc_tr_we), .dc_tr_addr(dc_tr_addr), .dc_tr_size(dc_tr_size),
        .dc_tr_bypass(dc_tr_bypass), .dc_aw_valid(dc_aw_valid)
    );

    logic halted;
    logic [31:0] exit_code;
    sys_monitor mon (
        .clk(clk), .rst_n(rst_n),
        .mmio_we(mmio_we), .mmio_addr(mmio_addr), .mmio_wdata(mmio_wdata),
        .imiss(dut.imiss), .dmiss(dut.dmiss),
        .StallD(dut.StallD), .StallE(dut.StallE), .StallM(dut.StallM), .StallW(dut.StallW),
        .FlushD(dut.FlushD), .FlushE(dut.FlushE),
        .stallCond(dut.u_hazard_unit.stallCond), .redirectE(dut.u_hazard_unit.redirectE),
        .halted(halted), .exit_code(exit_code)
    );

    int halt_fails;
    logic halt_finished;
    spec_halt_checker hchk (.clk(clk), .rst_n(rst_n), .mmio_we(mmio_we), .mmio_addr(mmio_addr), .mmio_wdata(mmio_wdata),
                            .halted(halted), .exit_code(exit_code), .fails(halt_fails), .finished(halt_finished));

    int ds_fails = 0, n_req = 0, n_byp = 0, n_wb = 0, n_bp = 0, n_tr = 0;
    generate if (CACHES) begin : g_ds
        logic [31:0] memidx, memword;
        assign memword = dut.g_dcache.u_mem.mem[memidx[$clog2(MEMW)-1:0]];
        int f, a, b, c, d, e;
        spec_dstore_checker #(.LINE_BYTES(LINEB), .MAXLAT(RANDLAT ? 2 * LAT - 1 : LAT), .MEMW(MEMW)) dchk (
            .clk(clk), .rst_n(rst_n),
            .addr(dut.g_dcache.u_caches.u_dcache.addr), .wdata(dut.g_dcache.u_caches.u_dcache.wdata),
            .be(dut.g_dcache.u_caches.u_dcache.be), .we(dut.g_dcache.u_caches.u_dcache.we),
            .re(dut.g_dcache.u_caches.u_dcache.re), .bypass(dut.g_dcache.u_caches.u_dcache.bypass),
            .dmiss(dut.g_dcache.u_caches.u_dcache.dmiss), .aw_valid(dc_aw_valid),
            .tr_valid(dc_tr_valid), .tr_we(dc_tr_we), .tr_addr(dc_tr_addr), .tr_size(dc_tr_size), .tr_bypass(dc_tr_bypass),
            .m_valid(dut.dc_mem_valid), .m_we(dut.dc_mem_we), .m_addr(dut.dc_mem_addr), .m_wdata(dut.dc_mem_wdata),
            .m_be(dut.dc_mem_be), .m_done(dut.dc_mem_done), .m_ready(dut.g_dcache.u_mem.d_ready),
            .memidx(memidx), .memword(memword), .fails(f),
            .n_req(a), .n_bypass_store(b), .n_wb_before_store(c), .n_backpressure_cycles(d), .n_tr(e));
        always_comb begin ds_fails = f; n_req = a; n_byp = b; n_wb = c; n_bp = d; n_tr = e; end
    end endgenerate

    // memory-port protocol checks on both ports, and the documented I$ counter relations at the end
    int ip_fails = 0, dp_fails = 0, ic_cnt_fails = 0;
    generate if (CACHES) begin : g_ports
        int fi, fd;
        spec_memport_checker #(.NAME("I"), .LINE_BYTES(LINEB), .MINLAT(RANDLAT ? 1 : LAT), .MAXLAT(RANDLAT ? 2 * LAT - 1 : LAT)) ichk (
            .clk(clk), .rst_n(rst_n), .valid(dut.ic_mem_valid), .ready(dut.g_dcache.u_mem.i_ready), .done(dut.ic_mem_done),
            .addr(dut.ic_mem_addr), .fails(fi));
        spec_memport_checker #(.NAME("D"), .CHECK_P1(1'b1), .LINE_BYTES(LINEB), .MINLAT(RANDLAT ? 1 : LAT), .MAXLAT(RANDLAT ? 2 * LAT - 1 : LAT)) dpchk (
            .clk(clk), .rst_n(rst_n), .valid(dut.dc_mem_valid), .ready(dut.g_dcache.u_mem.d_ready), .done(dut.dc_mem_done),
            .addr(dut.dc_mem_addr), .fails(fd));
        always_comb begin ip_fails = fi; dp_fails = fd; end
        // icache.sv: cnt_miss = misses = fills started (refill_cnt is the same number); cnt_stall = cycles with imiss = 1
        int imiss_cycles = 0;
        // C2 counts the I$'s OWN miss (imiss_c). dut.imiss additionally ORs in injected fetch bubbles when INJECT_STALL_SEED != 0, which the cache
// counter correctly does not count (2026-12-22: the earlier version counted dut.imiss and failed on the unmutated core under injection). Identical without injection.
always @(posedge clk) if (rst_n && dut.imiss_c) imiss_cycles <= imiss_cycles + 1;
        task automatic check_ic_counters;
            if (dut.ic_cnt_miss !== dut.ic_refill_cnt) begin
                ic_cnt_fails++; $display("SPECFAIL iccnt cycle=%0d C1 ic_cnt_miss=%0d but ic_refill_cnt=%0d (documented equal)", cyc, dut.ic_cnt_miss, dut.ic_refill_cnt);
            end
            if (dut.ic_cnt_stall !== imiss_cycles) begin
                ic_cnt_fails++; $display("SPECFAIL iccnt cycle=%0d C2 ic_cnt_stall=%0d but cycles with imiss=1 counted independently = %0d", cyc, dut.ic_cnt_stall, imiss_cycles);
            end
        endtask
    end endgenerate

    string vcdfile;
    initial if ($value$plusargs("vcd=%s", vcdfile)) begin $dumpfile(vcdfile); $dumpvars(0, tb_spec); end

    // architectural fingerprint at the end of a run (register file, and the backing-memory window 0x1000..0x10FF when caches are on)
    task automatic print_arch;
        logic [31:0] hr = 32'h811c9dc5, hm = 32'h811c9dc5;
        for (int i = 1; i < 32; i++) hr = (hr ^ dut.u_regfile.regs[i]) * 32'd16777619;
        if (CACHES) for (int i = 1024; i < 1088; i++) hm = (hm ^ dut.g_dcache.u_mem.mem[i % MEMW]) * 32'd16777619;
        $display("ARCH reghash=%08x memhash=%08x", hr, hm);
    endtask

    int maxcyc_r = MAXCYC;
    initial if ($value$plusargs("maxcyc=%d", maxcyc_r)) ;
    int cyc = 0, first_fail = -1;
    bit noabort = 1'b0;
    initial if ($test$plusargs("noabort")) noabort = 1'b1;   // mechanism experiments: let the run reach HALT so the architectural fingerprints are comparable
    always @(posedge clk) begin
        cyc <= cyc + 1;
        if (first_fail < 0 && (halt_fails + ds_fails + ip_fails + dp_fails + ic_cnt_fails) > 0) first_fail = cyc;
        // a failed obligation ends the run 20 cycles later: the verdict is the assertion, never the generic timeout
        if (!noabort && first_fail >= 0 && cyc >= first_fail + 20 && !halt_finished) begin
            $display("SPEC_SUMMARY halt_fails=%0d dstore_fails=%0d port_fails=%0d iccnt_fails=%0d halted=%0d req=%0d bypass_stores=%0d wb_before_store=%0d backpressure=%0d tr=%0d",
                     halt_fails, ds_fails, ip_fails + dp_fails, ic_cnt_fails, halted, n_req, n_byp, n_wb, n_bp, n_tr);
            $display("SPEC_ABORT after first failed obligation at cycle %0d", first_fail);
            $finish;
        end else
        if (halt_finished) begin
            if (CACHES) g_ports.check_ic_counters();
            print_arch();
            $display("SPEC_SUMMARY halt_fails=%0d dstore_fails=%0d port_fails=%0d iccnt_fails=%0d halted=%0d req=%0d bypass_stores=%0d wb_before_store=%0d backpressure=%0d tr=%0d",
                     halt_fails, ds_fails, ip_fails + dp_fails, ic_cnt_fails, halted, n_req, n_byp, n_wb, n_bp, n_tr);
            $finish;
        end else if (cyc >= maxcyc_r) begin
            $display("SPEC_SUMMARY halt_fails=%0d dstore_fails=%0d port_fails=%0d iccnt_fails=%0d halted=%0d req=%0d bypass_stores=%0d wb_before_store=%0d backpressure=%0d tr=%0d",
                     halt_fails, ds_fails, ip_fails + dp_fails, ic_cnt_fails, halted, n_req, n_byp, n_wb, n_bp, n_tr);
            $display("TIMEOUT after %0d cycles", cyc);
            $finish;
        end
    end
endmodule
