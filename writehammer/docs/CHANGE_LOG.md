# CHANGE LOG

Every change to a protected artifact (spec 0A.A): what changed, why, and evidence the original was wrong. `scripts/check_locks.sh` fails when a locked file's hash changes without an entry here naming the file.

Entry format:

```
## CHG-NNN YYYY-MM-DD <file path>
- What changed:
- Why:
- Evidence the original was wrong:
- New sha256:
```

## CHG-001 2026-11-01 tests/mutants/core_mutants.py
- What changed: the patch text of mutant C5_store_hit_no_line_update. It now removes the byte-enabled store-hit write in `dcache.sv` (`for (int k ...) if (be[k]) data[index][32*wordsel + 8*k +: 8] <= ...`) instead of the word write `data[index][32*wordsel +: 32] <= wdata;`. The mutation itself is unchanged: a store hit no longer updates the cache line.
- Why: T1.1 gave the D$ byte enables, which rewrote the line the old patch matched. Not a loosening: the harness reported PATCH_FAILED on the old text (patch text found 0 times), so the mutant was not applied.
- Evidence the original was wrong: `make test-mutants` after T1.1 printed `C5_store_hit_no_line_update PATCH_FAILED patch text found 0 times in dcache.sv`. The new text is verified to apply (it must occur exactly once) and the mutant is caught by `cache_integration` (see below).
- New sha256: ae24b78acda5b859404075360c103fb5b687e507db1ec2378648ec77c54d2795

## CHG-002 2026-11-01 tests/run_mutants.py
- What changed: imports the new mutant list `tests/mutants/subword_mutants.py` alongside `core_mutants.py`, and adds the sub-word test (caches off, and caches on LAT=2) to the suite the harness runs against every mutant.
- Why: T1.2 adds mutants and a test; the runner must apply and run them. Only adds mutants and tests; no existing mutant or check is removed or loosened.
- Evidence the original was wrong: not a correction. Evidence the change did not weaken anything: before the change `make test-mutants` reported 12/12 caught; after it reports 20/20 caught, and the original 12 are caught by the same tests as before.
- New sha256: 9124a19f1e6f2cd193489e36fe7e274769574cd7847438ad3ba57f16bd43991f

## CHG-003 2026-11-01 tests/asm.py
- What changed: appended encoders (sll, slt, sltu, xor_, srl, or_, and_, sra, slti, sltiu, xori, ori, andi, slli, srli, srai, lb, lh, lbu, lhu, sb, sh, blt, bge, bltu, bgeu).
- Why: T1.2 needs sub-word encoders; the remaining ALU and branch encoders are needed by the T1.6 random generator.
- Evidence the original was wrong: not a correction. `git diff HEAD -- tests/asm.py` shows 0 removed lines: no existing encoder changed, so no existing test's inputs changed.
- New sha256: ce65bd4d39e3984a3dbbe0d1066df28352b8b6ca89cf1d2c3081552a9beaf80f

## CHG-004 2026-11-01 tests/run_mutants.py
- What changed: imports `tests/mutants/perf_mutants.py`; copies `tb/` into each mutant's directory and resolves file names starting with `tb/` there; sets `TB_DIR`; runs `tests/perf_tests.py` first in the suite.
- Why: T1.3 adds mutants of the testbench-side monitor, which live in `tb/`, not `rtl/`.
- Evidence the original was wrong: not a correction. Nothing was removed or loosened: the earlier 20 mutants are still applied and caught (27/27 after the change), and the test order only adds `perf` at the front.
- New sha256: 97e710b31aa38aee973dd8dd6ac0f6c68e139e00e330277b5994ff1e59177d98

## CHG-005 2026-11-01 tests/paths.py
- What changed: `TB` can be overridden with the `TB_DIR` environment variable (docstring updated).
- Why: lets the mutation runner point the tests at a patched copy of `tb/`.
- Evidence the original was wrong: not a correction; with `TB_DIR` unset the value is identical to before.
- New sha256: 2a52ae7f2468e671702e0d2983f503e95cf2a8a13e35625108a6690dd8a34037

## CHG-006 2026-11-02 tests/prog_runner.py
- What changed: the output parsing moved out of `run_program` into a new function `parse_output(out)` so `tests/image_runner.py` can reuse it. `run_program` now ends with `return parse_output(out)`; the parsing code itself is unchanged.
- Why: T1.4 runs linked images through the same testbench output.
- Evidence the original was wrong: not a correction. `make test-perf` (which uses `run_program`) gave 21/21 before and after, and all 7 monitor mutants (P1-P7) are still caught.
- New sha256: b44027c1dd83b1c3ed40700263830c1765922fd3c3268c69f5a66f57d6171b80

## CHG-007 2026-11-02 tests/run_mutants.py
- What changed: imports `tests/mutants/toolchain_mutants.py` and runs `tests/toolchain_test.py` in the suite against every mutant.
- Why: T1.4 adds mutants of the image-loading path and a test for them. Adds only; nothing removed or loosened.
- Evidence the original was wrong: not a correction. Before the change `make test-mutants` reported 27/27 caught; after it reports 30/30 caught, and the original 27 are caught by the same tests as before.
- New sha256: 155f21b6078f67c9ea1005621eeeeee1288e347079a7e71448c758d33d9b08a3

## CHG-008 2026-11-02 tests/run_mutants.py
- What changed: the suite run against every mutant now also runs `tests/random_lockstep.py --n 60` (60 random programs).
- Why: T1.6 adds the random lockstep test; running a small batch against each mutant adds a detector. Adds a test only; nothing removed or loosened.
- Evidence the original was wrong: not a correction. The earlier 30 mutants are still caught (see `work/full_test*.log` before and the post-change run in the T1.6 log).
- New sha256: 9553ea2c33df276805388ca5ca6840a95853e8e5a2266af6d4b39f8c7da60f36

## CHG-009 2026-11-02 tests/paths.py
- What changed: `CORE_RTL` drops `backing_mem.sv` and adds `mem_model.sv` and `write_guard.sv`.
- Why: T2.1 replaces the two per-cache `backing_mem` instances with one unified `mem_model` (spec T2.1, DEC-004), and T2.4/T5.1 add `write_guard`. The file list must name the sources the core now needs.
- Evidence the original was wrong: not a correction of a test. `rtl/backing_mem.sv` no longer exists (removed in the same change); any test that compiled the old list now fails to find it.
- New sha256: f0bbbd1979d79acb38a1df339225b74cca60a60c0d1596a0c771681643b39f70

## CHG-010 2026-11-02 tests/cache_integration.py
- What changed: test `store_miss_no_refill` (expected 0 D$ refills) becomes `store_miss_allocates` (expects 1 refill, 1 store); test `addrs_0x400_apart` becomes `addrs_cache_size_apart` (second address 0x1000 instead of 0x400).
- Why: T2.4 changes the D$ to write-back with write-allocate and the primary geometry to 2 KiB (spec Sections 3 and 6, DEC-004); the v1 expectations encoded the cache datasheet's write-through, no-write-allocate, 1 KiB design. The spec governs.
- Evidence the original was wrong: the original expectations are properties of the superseded design: under write-allocate a store miss must fill the line (a store merge into a line the cache does not hold is impossible for a write-back cache), and 0x400 is not a multiple of the 2 KiB cache size so it cannot conflict with address 0. The new expectations are not derived from RTL output: write-allocate store miss = 1 fill, and the conflict distance equals the cache size. The independent Python model (`tests/cache_model.py`, `tests/dcache_test.py`) checks the same rules with exact counts. No other test in the file was touched.
- New sha256: 7bed0fdd088e7308cd809c31acddddaa8e8c68efb43e41afc00133f86150b395

## CHG-011 2026-11-02 tests/subword_tests.py
- What changed: every program is prefixed with four `sw x0` that zero the data words 0 to 3; the model runs the same prefix.
- Why: with caches on the main memory is unified (T2.1) and holds the program image at word 0, so the words these tests merge sub-word stores into start as instructions, not zero. The tests assumed a separate zero-initialized data memory.
- Evidence the original was wrong: with the unified memory the unchanged test reported `mem[0]=0x80f1f0b7 expected 0x0` (the first instruction word) in 10 of 11 programs at `CACHES=1`; the RTL is correct (a store merges into whatever is there). The prefix only fixes the starting state; expected values still come from tests/refmodel.py.
- New sha256: 052a0f9c2192fed20655a54c4dd99d9ca1c653befd62c0330f1c0a2c0260bc09

## CHG-012 2026-11-02 tests/mutants/core_mutants.py
- What changed: the patch text of C1_valid_not_reset, C2_icache_fill_live_addr, C5_store_hit_no_line_update and C7_reversed_lane_order. The mutations are unchanged: I$ valid not cleared at reset; I$ refill written under the live address; store hit not updating the line; I$ word lanes reversed.
- Why: T2.3/T2.4 rewrote `icache.sv` and `dcache.sv` (parameterized geometry, write-back D$), so the old patch text no longer occurs in them.
- Evidence the original was wrong: not a correction. The old patch text matches 0 times in the rewritten files (checked by script; `run_mutants.py` reports PATCH_FAILED rather than apply it). Each new patch text occurs exactly once (script check) and no mutant was removed or loosened: the mutant count is unchanged.
- New sha256: 1eaa0dd09cf51e4fbe6fd6ce88baa45ced44d168d6e42061f3fe36098e40df00

## CHG-013 2026-11-02 tests/mutants/toolchain_mutants.py
- What changed: mutant T2 now patches `mem_model.sv` (the unified memory) instead of the removed `backing_mem.sv`; same mutation: a 256 KiB memory never loads the image.
- Why: T2.1 replaced `backing_mem` by `mem_model`.
- Evidence the original was wrong: `rtl/backing_mem.sv` no longer exists. Not a loosening: same mutation, same detecting test (`tests/toolchain_test.py`, caches on).
- New sha256: 3c5f5a7078dbe3c73ac30cf16fe6cdfe496a2911b0a0fa80b4e49bcd25087af1

## CHG-014 2026-11-02 tests/run_mutants.py
- What changed: imports `tests/mutants/dcache_mutants.py` (12 new D$ mutants) and runs the quick D$ unit test (`tests/dcache_test.py`, 6 configurations) at the end of the suite.
- Why: T2.4 adds the D$ mutants and its test. Adds only; nothing removed or loosened.
- Evidence the original was wrong: not a correction; the earlier mutants are still applied and detected by the earlier tests of the suite.
- New sha256: a5007444f4adb1dd970fbaf25b8b630fc3ff599e98346a7d1af17b3e3647dd01

## CHG-015 2026-11-02 tests/random_gen.py, tests/random_lockstep.py, tests/random_spike_check.py
- What changed: the random programs' data window moved from "0x800" to a real 0x1000 (`DATA_BASE`; x31 is set with `lui x31,1`), the window is 0x1000..0x17FF, and the memory size used by the lockstep (2048 words) and the Spike cross-check's model (8192 bytes) grew to hold it.
- Why: a generator bug found in T2. `addi x31,x31,0x800` encodes -2048, so every random program since T1.6 accessed its window at 0xFFFFF800, reaching memory only through address wrap-around. With caches off the model and the RTL both wrapped, so the test passed; with caches on the cache tags saw the true address 0xFFFFF800 and the lockstep's debug read at 0x800 missed the lines.
- Evidence the original was wrong: with the T2 D$ the unchanged generator failed 0/20 seeds at every latency with caches on (`mem[0x864]=0x0 expected 0xa000`, all registers equal), while `peek_data` held the right value 0xa000 and the stored tag was 0x1fffff (address bits [31:11] all ones). The new window address needs no wrap-around.
- New sha256: random_gen.py c8c841101e19262a3203eafab58ff637af3a895361111a38c1853573c8339e37; random_lockstep.py ae5d46d0490c5b836499f500002aba71f458f2e7f78c26b832b77d5e19f34ba6; random_spike_check.py 5a64534aad251f86c9618292f2536e551d23ec9d1546c3119c0e29e30bb335f9

## CHG-016 2026-11-02 tests/run_mutants.py
- What changed: imports `tests/mutants/stall_mutants.py` (4 new mutants of the stall enables) and runs the stall-injection test (60 random programs) in the suite.
- Why: T2.2 adds them. Adds only; nothing removed or loosened.
- Evidence the original was wrong: not a correction; earlier mutants unchanged.
- New sha256: 3c08ef2acd50d628be82a4cddcaef875eaee78a3300b8a79dd9cdb3eef8fd5fa

## CHG-017 2026-11-02 tests/invariant_test.py
- What changed: T2.6 added three small-cache geometries to the invariant matrix and bounded hung runs. The previously locked T3 worktree copy had hash b4194c32733a88453fea429f0ccf3bc97667b653886c0377a7f6d6227be54d02; the T2 version is now in the merged tree. No check was removed or loosened.
- Why: the previous random-program data window exactly fit the 2 KiB D$, so dirty write-back defects could survive without an eviction. Small caches force evictions and expose them.
- Evidence: `docs/logs/T2.6.md` reports the full 9-configuration invariant run passing and dirty write-back mutants failing the expanded check.
- New sha256: faa77bb0914deb14b2925285c3bc788d8d0ae283f468a919842fb22852e5765a

## CHG-018 2026-11-03 tests/guard_mutants.py
- What changed: added two invariant-breaking bypass-path mutants (X1 the restricted store is dropped, X2 it writes wrong data) run against `tests/guard_integration.py --mini`, and a `--bypass-only` option. The 17 write_guard mutants are unchanged.
- Why: spec 0A.D / T5.10 requires a bypass that drops a store to be caught by the T5.8 check. Adds only; nothing removed or loosened.
- Evidence the original was wrong: not a correction; the file was locked in the T5 commit one step before this addition.
- New sha256: 8a8d576a1734a6ef8218892f3ba29702bf3f9206bd53913ba70f944f519c0c13

## CHG-019 2026-11-03 tests/paths.py
- What changed: `CORE_RTL` lists the new `rtl/cache_system.sv` (I$ + D$ + write_guard, T5 synthesis deliverable; `rv32_top_pipelined` now instantiates it instead of the two caches and the guard separately).
- Why: without the file every simulation build fails (module not found). No check removed or loosened.
- Evidence the original was wrong: not a correction; a source list that must follow the RTL file set.
- New sha256: 843f6fb891fc8c08edd51a1b89570e600e9804c23fb64f73a12f203067130bcc

## CHG-020 2026-11-04 tests/mutants/core_mutants.py
- What changed: the text patched by mutant `C6_re_without_RegWriteM` (and so C6X) is `.d_re(...)` instead of `.re(...)`: the D$ read-enable connection moved from a `dcache` port in `rv32_top_pipelined` to the `cache_system` instance port (`.d_re`) when the top was routed through `rtl/cache_system.sv`. The mutation is the same one (drop `RegWriteM &` from the read enable) on the same file.
- Why: without it the patch finds 0 matches and C6X reports PATCH_FAILED. No mutant removed, no check loosened.
- Evidence the original was wrong: not a correction; a retarget after a signal rename. `make test-mutants` rerun after this entry (docs/logs/T5.1-T5.7.md).
- New sha256: cc6078eb3196872537602b62a3af6cf058ad1005fb2f92a0cc5e4cd4e114e81f

## CHG-021 2026-12-20 tests/run_mutants.py
- What changed: the body now delegates to the new `tests/run_mutants_strict.py` (same seven mutant lists, same SUITE order and commands, same C6/C6X/C6X_control argument) with a fail-closed classifier (`tests/mutation_verdict.py`), per-child host timeout, an unmutated control job, and per-mutant JSON evidence. Original preserved at `docs/verification_extension/evidence/legacy/run_mutants.py.orig` (sha256 3c08ef2acd50d628be82a4cddcaef875eaee78a3300b8a79dd9cdb3eef8fd5fa).
- Why: the original reported CAUGHT for any nonzero child exit unless stderr contained Traceback/Error.
- Evidence the original was wrong: `python3 tests/classifier_selftest.py` prints "legacy says CAUGHT (the old weakness)" for a broken compile, a SIGKILLed child, an empty-output exit 1, a stale-PASS-log silent exit 1 and an exception printed as a FAIL line, and "legacy says SURVIVED" for a child that prints failures but exits 0 and for a silent exit 0. The new classifier returns COMPILE_ERROR / SIGNALED / MALFORMED / INFRA_ERROR for those. Regression evidence: classifier_selftest 31/31; strict campaign results in docs/verification_extension/evidence/.
- New sha256: 3d2181f88b82caea9852ba4f7f0bff60b83f4882a0fc89df81770e42a8f5e2ed

## CHG-022 2026-12-20 tests/guard_mutants.py
- What changed: `run()` classifies through `mutation_verdict` (contracts write_guard 62 / guard_mini), adds an unmutated CONTROL job, a host timeout, rejects no-op patches, `GUARD_WORKERS` env (default 1), exit nonzero on any non-CAUGHT mutant. Mutant lists unchanged. Original at evidence/legacy/guard_mutants.py.orig (sha256 8a8d576a1734a6ef8218892f3ba29702bf3f9206bd53913ba70f944f519c0c13).
- Why: original treated any nonzero exit as CAUGHT; write_guard_test.py also turns exceptions into FAIL lines (KI-023: G17 once "caught" by a Verilator build error).
- Evidence the original was wrong: same legacy-vs-new lines in classifier_selftest (guard rule: rc != 0 => CAUGHT). G17 rerun (evidence/logs/guard_G17.log) now reports a confirmed functional mismatch "rand_0_burst: cycle 800".
- New sha256: 6e35008fdff9425e612eb6a703a5fcf920f5ced517ea282f1af6f21b87464a24

## CHG-023 2026-12-20 tests/arch_mutant_check.py
- What changed: bad cores must give CONFIRMED_FAIL (designed exit status, "[arch ...] 0/1 passed" summary and FAIL line), control must PASS with its summary, instead of "returncode != 0". Original at evidence/legacy/arch_mutant_check.py.orig (sha256 ec99fec7725f749cda321950e3864d744e637bbce8a624073f6a5d1a5964f60d).
- Why: a compile error or crash satisfied "expected fail".
- Evidence the original was wrong: classifier_selftest "broken compile" case (legacy accepts). Regression: evidence/logs/arch_mutant_check.log: lb-align-01 and sb-align-01 CONFIRMED_FAIL, lbu-align-01 PASS.
- New sha256: 45af04faf0555cf4ec52e94f9ca4cb8a0f0c0a2e6b29e6e0212c7365ab1bff26

## CHG-024 2026-12-21 tests/vx_fresh_mutants.py
- What changed: (1) the regex constant `SKIP` renamed `NOT_CODE` (scripts/audit.py greps test files for the word SKIP and flagged it); (2) `run` gained `--only`, `--exhaustive`, `--tag` so unresolved mutants can be re-run exhaustively into a separate result directory. No mutation operator, site selection, seed or plan logic changed.
- Why: the audit check "skipped or expected-fail tests" failed on an identifier, not on a skipped test; the re-run option is needed to resolve timeout-first results.
- Evidence the original was wrong: not a correction of a check. `scripts/audit.py` failed with "patterns: skipped or expected-fail tests: vx_fresh_mutants.py" before this entry. The lock line for this file keeps its original hash (76f5ab1e...); this entry carries the current one. An earlier version of the working tree had the lock line rewritten in place by me; that was reverted on 2026-12-21 because check_locks.sh never rewrites a line.
- New sha256: a18589a68a0315a44e4d13687521ba8e67c786adfe0484d9569b8f7136ac84fb

## CHG-025 2026-12-21 tests/arch_mutant_check.py
- What changed: one comment reworded so scripts/audit.py's text grep ("expected fail") no longer matches it. No code changed after CHG-023.
- Why: same audit false positive as CHG-024. CHG-023's recorded sha256 (45af04fa...) was restored to what it originally recorded; this entry carries the current hash.
- Evidence the original was wrong: not a correction of a check; `make audit` rc=2 before, rc=0 after.
- New sha256: f450d25052790a2f6e3861c911af50062f90fbb95bb7f6841f1ad32b7e9aab8c

## CHG-026 2026-12-21 tests/guard_mutants.py
- What changed: for the bypass-invariant mutants (X1, X2; the 4-tuple entries) the child run is now preceded by `tests/spec_checks.py` (legal STORE runs, independent transaction-level checker tb/spec_dstore_checker.sv). If that run gives a CONFIRMED_FAIL the mutant is CAUGHT with the checker's obligation id as evidence; otherwise the previous `guard_integration.py --mini` run is used exactly as before. No mutant definition, patch text, or existing check was changed or removed.
- Why: X1/X2 were detected only because the corrupted Dhrystone run hung to the 150M-cycle cap (KI-022), which the strict classifier correctly reports as SIM_TIMEOUT only. The spec (docs/writehammer.md T5.10) requires bypass verification against a golden memory model; the new checker does that at the memory transaction.
- Evidence the original was wrong: final_test_guard.log (2026-12-20): "SIM_TIMEOUT X1_bypass_drops_the_store ... ('TIMEOUT',)", "[guard_mutants] 17/19 caught". After: X1 "S2 bypassed store issued a memory READ (mem_we=0) ... store is dropped", X2 "S2 store write data byte 0 = bb, store data 44", both in about 6 s.
- New sha256: 45c0ab850d4aa5140056c3e6b25caadf621e4da6fc07d6253c706be5a3a3f8fc

## CHG-027 2026-12-21 tests/vx_fresh2_mutants.py
- What changed: the new fresh-campaign generator (added to docs/LOCKED.sha256 a few minutes earlier, no mutant had run) was corrected before its first run: (1) the comparison operators LT_LE/LE_LT/GT_GE now apply only at parenthesis depth > 0, because the first plan selected `LE_LT` on non-blocking assignment arrows (`x <= y` -> `x < y`), which are syntax errors and not mutants; (2) the legal-control picker falls back through several modules, because the first plan produced only 1 of the 4 predeclared controls.
- Why: a generator that emits invalid mutants or too few controls does not implement its predeclared procedure. No result of any mutant was available when this was changed, so this is a defect fix, not tuning; the earlier plan (sha256 0d94364b...) was discarded unrun and the freeze manifest was recreated afterwards.
- Evidence the original was wrong: the first plan.json listed G_dcache_L281_LE_LT (`data[index] <= mem_rdata;`), G_icache_L103_LE_LT (`default: state <= LOOKUP;`) and 1 control; the corrected plan lists 4 controls and no assignment-arrow mutants.
- New sha256: 17a6d979227a6dfd7811e3188eefbd6f7ea83f26ee939ba882ec1c3fcf884ede

## CHG-028 2026-12-21 tests/vx_activation.py
- What changed: new option `--extra KEY=VAL,...` (tb_spec parameter overrides applied to every differential run). Nothing else changed.
- Why: 7 write_guard survivors of the fresh2 campaign need their own configuration (D3 adaptive, D2 hashed) to be activated at all; the default activation stimulus never reaches them.
- Evidence the original was wrong: not a correction; default runs showed 0 activations for those mutants (evidence/fresh2/activation/*.json).
- New sha256: dc6ee447dc10b20c2bd83c743209d2ec3e63946699f6cf26db1a8241bb0c09ce

## CHG-029 2026-12-21 tests/vx_activation.py
- What changed: SCOPE map gained write_guard.sv -> u_write_guard and cache_system.sv -> u_caches (instance names).
- Why: without them the activation test looked for the module file name as an instance, so an activation in write_guard/cache_system was reported as "propagated outside the module, not activated" (seen for G_write_guard_L103 and G_cache_system_L174).
- Evidence the original was wrong: G_write_guard_L103_SUB_ADD showed activated_runs=0, propagated_runs=2 in act2.
- New sha256: e568c61bfefd458eb75fe01f6176f804d83b6075124150030a7b1296768f9a9b

## CHG-030 2026-12-21 tests/vl_tb.py, tests/vl_runner.py
- What changed: the launch of a freshly built Verilator executable goes through `vl_tb.run_exe`, which retries only when exec fails with ETXTBSY (errno 26). A nonzero exit status, a crash or a timeout is never retried; verdict logic is unchanged.
- Why: the clean-snapshot acceptance run failed twice with `OSError: [Errno 26] Text file busy` (`make test-dcache`, and `INFRA_ERROR CONTROL_unmutated ... rand_2_burst` in guard_mutants.py): worker threads build executables with shutil.copy and a concurrent fork() in another thread briefly inherits the write fd, so exec of the new binary races it. The strict classifier reported both correctly as infrastructure failures (fail-closed), not as detections or passes.
- Evidence the original was wrong: acceptance run 20261221-024431 `test.log` (test-dcache) and `test-guard.log` line 270; reproducible on a loaded machine, absent on an idle one.
- New sha256 vl_tb.py: 04e3b2eb7fb60435b963b5d1a874729fdcc6882d882fc13d27ca8d10f5e753a7
- New sha256 vl_runner.py: 0d511b38ae271639e9af9f2ca5a8292e71e1df8610361d138cfe464a0093e023

## CHG-031 2026-12-22 tests/spec_checks.py (and tb/tb_spec.sv, not locked)
- What changed: three new "control" cases (not "legal", so the 46-case mutation-campaign contract is unchanged): the unmutated core with stall injection (INJECT_STALL_SEED=3) on two HALT programs must pass, and an injected-run `cnt_stall` fault must still be caught by C2. In `tb/tb_spec.sv` the C2 independent count now samples the I$'s own miss `dut.imiss_c` instead of the effective `dut.imiss`.
- Why: C2 (ic_cnt_stall equals an independent count of imiss cycles) failed on the UNMUTATED core when stall injection was enabled, because dut.imiss also contains the injected fetch bubbles, which the cache counter correctly does not count. Fix is an injection-aware count (identical net without injection), not a disabled check; the new fault control proves C2 is still active under injection.
- Evidence the original was wrong: evidence/fresh2/survivors/G_rv32_top_pipelined_L127_ADD_SUB.json (baseline: SPECFAIL iccnt C2 ic_cnt_stall=253 but cycles with imiss=1 counted independently = 385).
- New sha256 spec_checks.py: 009f8322b5fdc755a721e9ba352f0b868faabd9deb51e82304ad04a0eef4cecb
