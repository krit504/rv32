# Verification extension — plan and frozen criteria

> SUPERSEDED (2026-12-22): the plan's statement that formal tools are absent and a bounded explicit-state search substitutes is replaced by `formal_status.md` (container-based BMC/PDR). Kept as the original plan.

Written 2026-12-20 before the fresh-mutation evaluation was run and before the strict campaign result was read. Parts 1-4 were
implemented before this file was written; their criteria are stated here retroactively and each is checked by a self-test.

## Criteria (fixed)
1. Demo: pass only if vvp exit 0 AND one `DEMO_RESULT PASS checks=21/21` line AND no FAIL line; negative controls (corrupt instr, spin,
   missing image, X word, truncated image, shrunken check list, original tb) each fail for the named reason (`make demo-selftest`).
2. Mutation verdicts (tests/mutation_verdict.py): CONFIRMED_FAILURE only on designed exit status + exact summary count + a non-exception
   FAIL line. SURVIVOR only on exit 0 + exact count + no FAIL line. Everything else is a named unresolved outcome. Timeout-only detections are
   never counted as confirmed. Strict run passes iff unmutated control and C6X_control survive, C6 is an argued survivor, and the other 51 +
   C6X are CONFIRMED_FAILURE.
3. Observer study: V0 (correct) must produce 0 violations and inferred acceptance == ready pulses in every run; hidden-ready deviations are
   reported separately from visible ones; formal tools absent => bounded explicit-state search labelled "not a proof".
4. Fresh mutation set (tests/vx_fresh_mutants.py): plan.json (sha in FRESH_PLAN.md) fixed before running; suite and checker frozen by hash;
   dev partition piloted first; eval partition (different modules) run once; no suite change afterwards; if changed, eval result is retained and
   a new partition is needed. Reported: absolute counts per verdict and per module/operator, invalid/undetermined counts separate, baseline
   false alarms (CONTROL_unmutated), first-detection test (latency = position in suite order and, where logs allow, cycle).
5. Acceptance (Part 6): every required make target recorded with actual rc and child counts; no cached report trusted.
