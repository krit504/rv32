# STATUS (closure pass 2, updated 2026-12-22 IST)
Details: `EVIDENCE.md` (sections 7-13), `FRESH2_REPORT.md`, `CLASSIFICATION.md`, `formal_status.md`, `RECONCILIATION.md`, `INTERVIEW_GUIDE.md`. Ledger: `evidence/RUN_LEDGER.tsv`. Nothing is staged, committed or pushed; no SOP touched.

## Acceptance (clean `git clone --local` snapshot + working-tree overlay; `scripts/vx_acceptance.sh`)
| Run | Command | Result | Evidence |
|---|---|---|---|
| 1 (2026-12-21) | `--full` | FAILED: `make test` rc 2 and `test-guard` rc 2 (ETXTBSY exec race), run cut by a machine reboot during guard-integration | described in EVIDENCE s13 (logs lost with scratch) |
| 2 | default | FAILED: `make test` rc **124** (my outer cap 9000 s; no test FAIL); all other steps rc 0 (test-guard 19/19) | `evidence/acceptance/run2_rc124/` (preserved) |
| 3 | `--full`, outer `make test` cap 21600 s | **PASS**, every step rc 0 | `evidence/acceptance/run3_PASS/` (steps.tsv, logs, guard-integration CSV 1108 lines) |
| 4 | `--decisive` in a second snapshot | PASS; normalized (step, rc) identical to run 3 for the 6 shared steps | `evidence/acceptance/run4_decisive/`, `COMPARE_run3_vs_run4.txt` |

Run 3 steps: locks 0 (1 s), locks-selftest 0, lint 0, spec_checks 0 (66/66), classifier 0, invariant 0 (721 s), **test 0 (11587 s)**, audit 0, test-guard 0 (1092 s, guard 19/19), demo-all 0, guard-integration 0 (8754 s). Only the outer timeout of `make test` changed between runs 2 and 3 (9000 -> 21600 s): no simulation timeout, assertion deadline, mutant, criterion or functional check was touched.

## Per-requirement table
| # | Requirement | Command / evidence | rc / result | Limitations |
|---|---|---|---|---|
| 1 | P6 resolved by a behavioural HALT checker | `tests/vx_extended_suite.py --only P6_no_halt_report CONTROL_unmutated --tests spec_checks`; `tests/spec_checks.py`; `evidence/ext_p6/` | P6 CONFIRMED_FAILURE `HALT report missing or late` (cycle 12, no timeout); control survives; 9 monitor controls + 30 legal HALT runs, 0 FP; spec_checks 66/66 | checker derived from the documented one-cycle rule; valid only for the monitor's documented behaviour |
| 2 | X1/X2 transaction checker, KI-022 | `tests/guard_mutants.py`; `KNOWN_ISSUES.md` KI-022 | X1/X2 caught at cycle 17-23 (S2); guard suite 19/19 (6.5 s for X1+X2 vs 1619 s); root cause documented | progress bound derived (`2*(2*MAXLAT+3)+2`), I-port bound removed (false positives) |
| 3 | six unresolved fresh mutants classified by experiment | `tests/vx_activation.py`; `CLASSIFICATION.md`; `evidence/activation/` | L93, L73, L80, L159, L184 confirmed by assertion with the extended suite; L94 survivor argued equivalent; transfer-size checker T2 implemented | 12-run stimulus; L94 equivalence rests on the interface text + 0 differing read-done samples |
| 4 | genuinely fresh evaluation | `tests/vx_fresh2_mutants.py`; `FRESH2_REPORT.md`; `evidence/fresh2/` | 40 mutants + 5 controls: 24 frozen-suite detections + 1 spec-only = **25/37 valid (67.6%)**, 12 survivors, 3 invalid (generator defect), 0 false positives; rerun reproduces 45/45 verdicts | small pool (64 sites after exclusions); author knew earlier failure classes; freeze audit found 4 post-campaign file changes (none executed by the campaign except via CHG-030's retry, never triggered); manifest kept unedited |
| 5 | paired formal experiment | `formal/run_formal.py`, `replay_all.py`; `formal_status.md`; `evidence/formal/` | 37/37 jobs as expected; V1 violates the documented OB1/OB2 (witnesses replayed on RTL, 16/16); `done`/`rdata` identical for L=2,3 (PDR proof, instance only); controls pass | 8-word, fixed-latency, L in {1,2,3}; BMC depth 10/14; not a proof for the real memory or random latency |
| 6 | full regression + reproducibility | `scripts/vx_acceptance.sh --full` (run 3), `--decisive` (run 4); `evidence/acceptance/` | PASS (see above); run 2 rc 124 preserved | `arch-test` not rerun, retained (see below); decisive repeat covers 6 quick steps, not the multi-hour ones |
| 7 | audit integrity | `docs/CHANGE_LOG.md` CHG-023..030; `scripts/check_locks.sh` | 73 locked files verified; CHG-023 and the `vx_fresh_mutants` lock line carry original hashes; README roadmap edit reverted | corrections are appended entries; no historical hash replaced |
| 8 | resource safety | `systemd-run --scope MemoryMax=5G CPUQuota=100%`, `nice`, 4 GB ulimit, one expensive job at a time | no OOM or orphan workers observed | the formal container queued behind another job of the user on `/tmp/vx_formal.lock` |
| 9 | deliverables | STATUS, EVIDENCE, FRESH2_REPORT, RECONCILIATION, INTERVIEW_GUIDE, CLASSIFICATION, formal_status | updated | |
| 2nd pass 3 | frozen-manifest audit | `FRESH2_REPORT.md` addendum A; `evidence/fresh2/frozen_recovered/` | 5 files changed after the freeze (acceptance script, vx_activation.py, vl_tb.py, vl_runner.py, and 3 appended lines in LOCKED.sha256), frozen versions recovered and hash-verified; original manifest not regenerated; rerun 0 verdict differences | independence of sites/operators holds; "no author knowledge" does not |
| 2nd pass 4 | 12 survivors investigated | `tests/vx_survivors.py`, `vx_guard_on_survivors.py`, `vx_lookup_observer.py`; `evidence/fresh2/survivors/` | 3 undetected faults (L85, L163, L185), 1 suite gap (L87, caught by `write_guard_test`), 2 inconclusive (L103, L150), 4 legal alternatives, 2 equivalent/dead | post-hoc, not a re-evaluation; no check added to improve a score |
| 2nd pass 5 | formal review | `formal_status.md` last section | wording separated: contract violation vs legal alternative, existential vs universal, bounded vs unbounded | |

## `arch-test` (retained, not rerun) — equivalence check
Last result: 37/37 in each of 3 configurations (`final_arch_test.log`, 18689 s, HEAD f88f3a1). Since then: `git diff HEAD -- rtl` empty; `tb/tb_arch.sv` and `tests/arch_test.py` unchanged; `arch_test.py` imports only `paths.py` (unchanged) and does not use `vl_tb.py`/`vl_runner.py` (the files touched by CHG-030); the Makefile `arch-test` recipe is unchanged (only `test-mutants` and new `test-spec` targets edited). Judgement from file comparison, not an execution; rerun with `scripts/vx_acceptance.sh --arch` (about 5 h) to confirm.

## Remaining limitations and open items
1. Survivors L163, L185, L85 are real undetected faults; L103 and L150 are inconclusive; no directed boundary test was added (it would be tuning on the held-out set).
2. ~~C2 invalid with stall injection~~ FIXED 2026-12-22 (CHG-031): injection-aware count + 3 controls, `spec_checks.py` 69/69. Remaining caveat: the held-out campaign was run with the earlier bench; its verdicts are unaffected (C2 only matters with injection, which the campaign never enables).
3. Generator defect: 3 invalid TERN_SWAP mutants, reported, not replaced; a corrected generator would need a new campaign.
4. `vx_freeze.sh verify` still reports the 5 changed files (by design: original manifest kept).
5. Formal results are for one small instance; the "hidden from `done`/`rdata`" claim is not proven for the real 64 KiB memory.
6. Run 1 logs were lost with scratch; run 2 failure (rc 124) preserved.
7. Outside the original scope but changed earlier: `Multi_cycle/` demo files, repo-root `Makefile`; README roadmap edit reverted.
8. Not done by rule: git add/commit/push (give commands below to the owner).

## Final consistency check (2026-12-22, CHG-031, after the research freeze)
C2 stall-injection false positive fixed (injection-aware count; no check disabled). Re-run: `spec_checks.py` 69/69; legal contract `SPEC_ONLY=legal SPEC_LEGAL_ONLY=1` 46/46; `classifier_selftest.py` 33/33; `vx_extended_suite.py --only P6_no_halt_report CONTROL_unmutated --tests spec_checks` CONFIRMED_FAILURE / SURVIVOR; `guard_mutants.py X1 X2` 2/2; `vx_fresh2_mutants.py --only G_icache_L86_ADD_SUB` CONFIRMED_FAILURE by `spec_checks`; `check_locks.sh` 73 verified. The full `make test` acceptance (run 3) predates the fix; the campaign and run 3 results are unchanged and not re-labelled. Final handover: `FINAL_HANDOVER.md`.
