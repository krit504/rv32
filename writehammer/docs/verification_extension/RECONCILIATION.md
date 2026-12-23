# Reconciliation of the 52 historical mutants (+CONTROL, C6X, C6X_control)

| id | list | file | verdict | first confirming/timeout test | first mismatch | other unresolved child outcomes |
|---|---|---|---|---|---|---|
| CONTROL_unmutated | control |  | SURVIVOR | dcache_quick |  |  |
| H1_no_fwd_from_M_srcA | core | hazard_unit.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 loop_fits: x1=ffffff9f exp 00000000 |  |
| H2_no_x0_guard_M_srcA | core | hazard_unit.sv | CONFIRMED_FAILURE | hazard_fwd | FAIL  x0 guard                                                             cyc=  6 ret= 2  |  |
| H3_no_load_use_stall | core | hazard_unit.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 imiss_with_lwstall: x6=00000000 exp 00000012 |  |
| H4_flushE_keeps_PCSrcE | core | d_e_reg.sv | CONFIRMED_FAILURE+timeouts | hazard_fwd | FAIL  jal: flush + link                                                    cyc=196 ret= 1  |  |
| H5_regfile_posedge_write | core | regfile.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x8=00000000 exp 00000009; mem[1]=00000000 exp 00000009 |  |
| C1_valid_not_reset | core | icache.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 loop_fits: IC_REFILL=0 exp 2 |  |
| C2_icache_fill_live_addr | core | icache.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 loop_fits: x1=00000004 exp 00000000 |  |
| C3_fdreg_flush_before_hold | core | f_d_reg.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x8=00000000 exp 00000009; mem[1]=00000000 exp 00000009 |  |
| C4_mwreg_not_held | core | m_w_reg.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 producer_loadmiss_consumer: x7=00000003 exp 0000000a |  |
| C5_store_hit_no_line_update | core | dcache.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x6=00700293 exp 00000007; x8=00502023 exp 00000009; mem[0]=0 |  |
| C6_re_without_RegWriteM | core | rv32_top_pipelined.sv | SURVIVOR_EQUIV_ARGUED | dcache_quick |  |  |
| C7_reversed_lane_order | core | icache.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 loop_fits: IC_REFILL=1 exp 2 |  |
| S1_lb_zero_extends | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | subword_c0 | FAIL  loads_all_offsets |  |
| S2_load_wrong_byte_lane | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | random | FAIL seed 4: 2 mismatches, first: x8=0xd0 expected 0x0 |  |
| S3_sb_byte_enable_stuck | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | random | FAIL seed 1: 1 mismatches, first: mem[0x1064]=0xa0 expected 0xa000 |  |
| S4_lh_zero_extends | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | random | FAIL seed 11: 2 mismatches, first: x1=0xa000 expected 0xffffa000 |  |
| S5_sh_upper_half_enable_stuck | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | random | FAIL seed 3: 1 mismatches, first: mem[0x1730]=0xc expected 0xc0000 |  |
| S6_sb_data_not_replicated | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | random | FAIL seed 1: 1 mismatches, first: mem[0x1064]=0x0 expected 0xa000 |  |
| S7_lbu_sign_extends | subword | rv32_top_pipelined.sv | CONFIRMED_FAILURE | random | FAIL seed 39: 1 mismatches, first: x15=0xffffffb4 expected 0xb4 |  |
| S8_funct3_not_carried | subword | e_m_reg.sv | CONFIRMED_FAILURE | random | FAIL seed 1: 1 mismatches, first: mem[0x1064]=0x2ee660a0 expected 0xa000 |  |
| P1_loaduse_never_counted | perf | tb/sys_monitor.sv | CONFIRMED_FAILURE | perf | FAIL window_hazards c0 l2: (cycles,instret,loaduse,flush)=(9, 6, 0, 2) expected (9, 6, 1,  |  |
| P2_bubbles_counted_as_retired | perf | tb/sys_monitor.sv | CONFIRMED_FAILURE | perf | FAIL window_straight c1 l1: (instret,loaduse,flush)=(7, 0, 0) expected (4, 0, 0) |  |
| P3_stop_ignored | perf | tb/sys_monitor.sv | CONFIRMED_FAILURE | perf | FAIL window_straight c0 l2: (cycles,instret,loaduse,flush)=(6, 6, 0, 0) expected (4, 4, 0, |  |
| P4_start_does_not_clear | perf | tb/sys_monitor.sv | CONFIRMED_FAILURE | perf | FAIL window_straight c0 l2: (cycles,instret,loaduse,flush)=(10, 6, 0, 0) expected (4, 4, 0 |  |
| P5_redirect_counted_twice | perf | tb/sys_monitor.sv | CONFIRMED_FAILURE | perf | FAIL window_hazards c0 l2: (cycles,instret,loaduse,flush)=(9, 6, 1, 4) expected (9, 6, 1,  |  |
| P6_no_halt_report | perf | tb/sys_monitor.sv | TIMEOUT_ONLY | random | FAIL seed 1: RTL run timed out | stall_injection:HOST_TIMEOUT |
| P7_mmio_store_reaches_dmem | perf | rv32_top_pipelined.sv | CONFIRMED_FAILURE | perf | FAIL window_hazards c1 l1: (instret,loaduse,flush)=(5, 1, 2) expected (6, 1, 2) |  |
| T1_dmem_ignores_image | toolchain | dmem.sv | CONFIRMED_FAILURE | toolchain | FAIL caches=0 lat=2: halt=1308050122 timeout=False expected 1892521041 |  |
| T2_unified_memory_ignores_image | toolchain | mem_model.sv | CONFIRMED_FAILURE | mem_model | FAIL  LINE_BYTES=16 LATENCY=1 random=0 seed=5  errors=4 ['FAIL init word 0 = 00000000 expe |  |
| T3_imem_word_order | toolchain | imem.sv | CONFIRMED_FAILURE+timeouts | perf | FAIL window_hazards c0 l2: (cycles,instret,loaduse,flush)=(8, 6, 0, 2) expected (9, 6, 1,  |  |
| M1_latency_off_by_one | mem | mem_model.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 first_fetch: imiss 1111000011 exp 1110000111 |  |
| M2_icache_priority | mem | mem_model.sv | CONFIRMED_FAILURE | mem_model | FAIL  LINE_BYTES=16 LATENCY=1 random=0 seed=5  errors=3 ['FAIL a request was never accepte |  |
| M3_byte_enable_ignored | mem | mem_model.sv | CONFIRMED_FAILURE | mem_model | FAIL  LINE_BYTES=16 LATENCY=1 random=0 seed=5  errors=1 ['FAIL byte-enable write: eeeeeeee |  |
| M4_line_lane_order_reversed | mem | mem_model.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 loop_fits: IC_REFILL=1 exp 2 |  |
| M5_random_latency_unbounded | mem | mem_model.sv | CONFIRMED_FAILURE | mem_model | FAIL  LINE_BYTES=16 LATENCY=5 random=1 seed=5  errors=3 ['FAIL random latency 10 outside 1 |  |
| M6_write_before_done | mem | mem_model.sv | CONFIRMED_FAILURE | mem_model | FAIL  LINE_BYTES=16 LATENCY=1 random=0 seed=5  errors=7 ['FAIL line readback 0000000000000 |  |
| D1_store_hit_not_dirty | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- op 51 load 0x3bcc: got 0 expe |  |
| D2_dirty_victim_not_written_back | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- op 51 load 0x3bcc: got 0 expe |  |
| D3a_bypass_clean_hit_not_invalidated | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- op 608 load 0x3bcc: got 26925 |  |
| D3b_bypass_dirty_hit_not_invalidated | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- op 229 load 0x24e4: got 20011 |  |
| D4_bypass_writes_array | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- array writes on line 14: rtl  |  |
| D5_byte_enable_ignored_in_merge | dcache | dcache.sv | CONFIRMED_FAILURE | stall_injection | FAIL  random programs caches=1 lat=3 inject_seed=3: 1/60  first: seed 1 1 mismatches, firs |  |
| D6_fill_keeps_dirty_bit | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- counter wb: rtl 664 model 422 |  |
| D7_writeback_to_wrong_address | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- op 34 load 0x2630: got 265624 |  |
| D8_misses_counted_as_hits | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- counter hit: rtl 1362 model 4 |  |
| D9_bypass_skips_writeback_of_dirty_line | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- op 105 load 0x3e20: got 0 exp |  |
| D10_refill_after_bypass_not_counted | dcache | dcache.sv | CONFIRMED_FAILURE | dcache_quick | FAIL  cache=2048 line=16 lat=3 wl=1 bypass=0.15 seed=101  <- counter refill_after_bypass:  |  |
| D11_wrong_word_selected | dcache | dcache.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x6=00502023 exp 00000007; x8=00000007 exp 00000009 |  |
| ST1_emreg_ignores_stallM | stall | e_m_reg.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x6=00700293 exp 00000007; mem[0]=00700293 exp 00000007; DC_W |  |
| ST2_dereg_ignores_stallE | stall | d_e_reg.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x6=00000000 exp 00000007 |  |
| ST3_pc_ignores_stallF | stall | pc.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 loop_fits: IC_REFILL=98 exp 2 |  |
| ST4_fdreg_ignores_stallD | stall | f_d_reg.sv | CONFIRMED_FAILURE | cache_integration | FAIL L=1 store_miss_hit_load: x8=00000000 exp 00000009; mem[1]=00000000 exp 00000009 |  |
| C6X_decoder_sw01_no_gate | c6x | main_decoder.sv,rv32_top_pipelined.sv | CONFIRMED_FAILURE | perf | FAIL window_hazards c1 l1: (instret,loaduse,flush)=(5, 1, 2) expected (6, 1, 2) |  |
| C6X_control_decoder_sw01_with_gate | c6x_control | main_decoder.sv | SURVIVOR | dcache_quick |  |  |

Counts: {"SURVIVOR": 2, "CONFIRMED_FAILURE": 49, "CONFIRMED_FAILURE+timeouts": 2, "SURVIVOR_EQUIV_ARGUED": 1, "TIMEOUT_ONLY": 1}

## Closure pass 2026-12-21: entries whose verdict changed with the extended suite (14 frozen tests + `spec_checks`)
Nothing above was edited; the original verdicts (frozen suite) stay as recorded. Original hashes and results are preserved.

| id | frozen suite (above) | extended suite | evidence |
|---|---|---|---|
| P6_no_halt_report | DETECTED_BY_SIM_TIMEOUT_ONLY | **CONFIRMED_FAILURE** by assertion `SPECFAIL halt cycle=12 HALT report missing or late` (no timeout) | `evidence/ext_p6/` (`vx_extended_suite.py --only P6_no_halt_report CONTROL_unmutated --tests spec_checks`); CONTROL_unmutated SURVIVOR |
| X1_bypass_drops_the_store (guard) | SIM_TIMEOUT only (17/19) | **CAUGHT** `spec_dstore_checker: S2 bypassed store issued a memory READ (mem_we=0) ... the store is dropped`, cycle 23 | `tests/guard_mutants.py` (CHG-026) |
| X2_bypass_writes_wrong_data (guard) | SIM_TIMEOUT only | **CAUGHT** `S2 store write data byte 0 = bb, store data 44`, cycle 23 | same |
| F_icache_L93_INC_1_2 (fresh dev) | SURVIVOR | CONFIRMED_FAILURE `C1 ic_cnt_miss=4 but ic_refill_cnt=2` | `evidence/activation/`, `CLASSIFICATION.md` |
| F_icache_L73_CONST_0_1 (fresh dev) | SURVIVOR | CONFIRMED_FAILURE `H4 address 0000000f not line aligned` | same |
| F_mem_model_L80_LOG_and_or (fresh dev) | HOST_TIMEOUT | CONFIRMED_FAILURE `H2 done without an accepted request`, cycle 3 | same |
| F_mem_model_L94_LOG_and_or (fresh dev) | SURVIVOR | SURVIVOR, classified **equivalent** (rdata differs only outside a read's done cycle) | same |
| F_dcache_L159_CONST_1_0 (fresh eval) | DETECTED_BY_SIM_TIMEOUT_ONLY | CONFIRMED_FAILURE `P1 request live for 13 cycles, bound 12` (before the host timeout) | same |
| F_dcache_L184_NEG_if (fresh eval) | SURVIVOR | CONFIRMED_FAILURE `T2 tr_size=4 but byte enables 0011 give 2` (`tr_size` mutant, transfer-size checker) | same |
Totals with the extended suite: original 52/52 confirmed (51 non-equivalent + C6X), guard 19/19 pending the acceptance run (see STATUS), previously exposed fresh dev 11 confirmed / 1 survivor (L94, equivalent), eval 36 confirmed / 0 survivors. These are tuned-on sets; the held-out set is `FRESH2_REPORT.md`.

## 2026-12-22: FRESH2 survivor classification supersedes the first-pass survivor labels
See `FRESH2_REPORT.md` addendum B. Held-out detection stays 25/37 (24 frozen suite + 1 spec-only). Survivors: undetected faults L85, L163, L185; suite gap L87 (caught by `write_guard_test.py`); inconclusive L103, L150; legal alternatives L109, L127, L129, L130; equivalent/dead L174, L198.
