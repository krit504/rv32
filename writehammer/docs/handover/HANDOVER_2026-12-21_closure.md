# Handover 2026-12-21 (closure pass, second assignment)
Prior state: see STATUS.md/EVIDENCE.md in docs/verification_extension. User's 2nd prompt (closure): items 1-9:
1 HALT behavioral checker (P6 must fail by assertion before timeout; controls missing/delayed/dup/wrong/premature/unsolicited/PERF)
2 X1/X2 transaction checker for bypassed stores (spec docs/writehammer.md L66,71,155; dcache.sv header) + KI-022 root cause
3 experimental activation/propagation/observability for all fresh survivors (dev: icache L93,L73, mem_model L94, L80 hosttimeout; eval: dcache L159 timeout-only, L184) + dc_tr_size checker
4 new frozen fresh evaluation (new generator file, predeclared plan, hashes)
5 formal paired harness via docker ghcr.io/librelane/librelane:3.1.0.dev3, ref script PROTOCOL_EMULATOR_ASIC/verification_extension/scripts/vf_run.sh (read-only)
6 full regression incl make test-guard, guard-integration, demo-all, arch-test if affected; clean snapshot WITH real git (git clone --local + overlay); fail-closed acceptance command
7 audit integrity: DONE 2026-12-21: README roadmap reverted; CHG-023 sha restored to 45af04fa..., lock line 65 restored to 76f5ab1e..., CHG-024/025 appended (check_locks OK 65)
8 resource: one expensive job at a time, caps (safe_run.sh / systemd-run scope MemoryMax CPUQuota), don't kill others' procs (yices/yosys seen belong to user)
9 update STATUS/EVIDENCE/RECONCILIATION/INTERVIEW_GUIDE + per-requirement acceptance table
Design decided: new tb/tb_spec.sv (+ tb/spec_halt_checker.sv, tb/spec_dstore_checker.sv) and tests/spec_checks.py; ticks printed #1 after posedge so stdout order gives HALT slot timing; probe paths dut.g_dcache.u_caches.u_dcache.{addr,wdata,be,we,bypass,dmiss,mem_*,tr_*}, dut.dc_mem_*; DETECTOR=1 = ALWAYS bypass.
Progress log appended below.

## UPDATE (context 75%) — what exists now
DONE & working (all uncommitted, unlocked yet; lock with scripts/check_locks.sh --add AFTER freezing, new files only; edits to already-locked files need CHG entries, next CHG number = 026):
- tb/spec_halt_checker.sv, tb/spec_dstore_checker.sv, tb/tb_spec.sv (checkers S1-S5 T1-T3 M1-M3 P1 for D$ bypass/trace; HALT timing/code/unsolicited; ticks 1ns after posedge)
- tests/spec_checks.py: `cd tests && python3 spec_checks.py` -> 65/65 pass in 14 s (46 legal runs [SPEC_ONLY="legal"], 9 HALT/PERF controls, 10 D$ controls incl X1,X2,D4,tr_size L184). Env SPEC_ONLY substring filter, SPEC_JOBS.
  Findings: X1 -> "S2 bypassed store issued a memory READ (mem_we=0)... store dropped" cycle 23; X2 -> "S2 store write data byte 0 = bb, store data 44"; L184 -> "T2 tr_size=4 but byte enables 0011 give 2"; P6-like -> "halt missing or late: HALT store at 41, halted must read 1 at 43" no timeout.
- tests/guard_mutants.py edited (CHG-026 TODO): bypass mutants first run spec_checks (SPEC_ONLY="legal STORE", Contract spec_store total 16) -> CAUGHT if CONFIRMED_FAIL else fall back to guard_integration --mini. NOT yet run/tested.
- CHG-024/025 done; README reverted; lock line 65 restored.
NEXT: (a) test guard_mutants X1/X2 via `GUARD_WORKERS=1 python3 tests/guard_mutants.py X1_bypass_drops_the_store X2_bypass_writes_wrong_data`; add CHG-026 for guard_mutants.py new sha.
(b) new file tests/vx_extended_suite.py: import run_mutants_strict+mutation_verdict, add Contract("spec_checks",_PT,46) to CONTRACTS and ("spec_checks",["tests/spec_checks.py"],{"SPEC_ONLY":"legal"}) to SUITE (append), then call run_mutants_strict.main(); use it to show P6 -> CONFIRMED_FAILURE via spec_checks (`--only P6_no_halt_report --tests spec_checks`), and run full extended campaign later.
(c) item 3: activation experiments for fresh survivors (dev F_icache_L93_INC_1_2, F_icache_L73_CONST_0_1, F_mem_model_L94_LOG_and_or, F_mem_model_L80_LOG_and_or(hosttimeout); eval F_dcache_L159_CONST_1_0(timeout-only), F_dcache_L184_NEG_if): differential VCD/probe runs baseline vs mutant, activation counts; tb_spec reuse; plan files in V/evidence/fresh_plan.json (V=writehammer/docs/verification_extension)
(d) item 4 new fresh set (new generator file, plan, frozen hash), (e) item 5 formal via docker (check `docker images`, read PROTOCOL_EMULATOR_ASIC/verification_extension/scripts/vf_run.sh read-only), (f) item 6 acceptance script w/ git clone --local snapshot + fail-closed, (g) docs update + per-requirement table.
Rules: no git add/commit/push; caps: systemd-run --user --scope -p MemoryMax=4G -p CPUQuota=100% + nice; one expensive job at a time; don't kill others' processes (yices/yosys belong to user).
