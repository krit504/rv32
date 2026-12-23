# Final project handover (2026-12-22). Research scope frozen; development stopped.
Nothing is staged, committed or pushed. No SOP was touched. Details and commands: `STATUS.md` (acceptance table), `EVIDENCE.md`, `FRESH2_REPORT.md`, `formal_status.md`.

## 1. Verified engineering accomplishments
* **Strict mutation classifier** (`tests/mutation_verdict.py`, `run_mutants_strict.py`, self-test 33/33): a detection needs positive evidence; compile errors, signals, host timeouts and empty output are separate classes. The old "nonzero exit = caught" rule is preserved only as legacy.
* **Independent specification checkers** (`tb/spec_*.sv`, `tests/spec_checks.py`, 69/69 incl. negative controls): HALT/PERF report timing (P6 now fails by assertion at cycle 12, not by timeout); bypassed-store transaction checker (X1/X2 caught at the store, cycle 17-23, guard suite 19/19 in seconds instead of a 150M-cycle hang); memory-port protocol H1-H4; I$ counter relations; transfer-size (`tr_size`) checker; KI-022 root cause documented.
* **Pipeline demo repair** (`Multi_cycle/`): the demo no longer "passes" with FAIL lines.
* **Fail-closed acceptance** (`scripts/vx_acceptance.sh`): clean `git clone --local` + overlay; run 3 PASS (`make test` 11587 s, full `guard-integration`, `test-guard` 19/19, demo-all, audit, lint, invariant); run 4 decisive repeat matches; run 2 (rc 124, my outer cap) kept.
* **Held-out campaign** (`tests/vx_fresh2_mutants.py`): predeclared, hash-frozen, 40 mutants + 5 controls; 25/37 valid detected (67.6%), 0 false positives, rerun reproduces 45/45 verdicts.
* **Formal experiment** (container Yosys/SBY/Yices): 37 jobs, witnesses replayed on RTL.
* **C2 false positive fixed** (CHG-031): the I$ stall count now uses the cache's own miss; 3 controls prove C2 still fires under stall injection. Consistency checks after the fix: `spec_checks.py` 69/69; legal contract 46/46; classifier 33/33; P6 CONFIRMED_FAILURE, control survives; guard X1/X2 2/2; G_icache_L86 still CONFIRMED_FAILURE (spec_checks). The frozen campaign results were NOT regenerated.

## 2. Strongest experimental findings
1. **Detection by timeout is not detection.** Three "caught" results (P6, X1/X2, fresh L80/L159) were hangs; derived behavioural checks replaced them.
2. **Held-out detection 67.6%**; the 12 escapes: 3 real undetected faults (I$ `cnt_lookup`, D3 hysteresis boundary `<` vs `<=`, placebo `<` vs `<=`), 1 suite-composition gap (hash multiplier; caught by the project's own `write_guard_test`), 2 inconclusive, 4 legal alternatives, 2 equivalent/dead.
3. **Most defensible escape: the D3 hysteresis boundary.** It contradicts a documented sentence, is reachable (11/18 targeted programs change the observable bypass count) and survives the mutation suite and the guard unit test's random reference model. Needed: a directed boundary stimulus (count = THRESHOLD/2 at a window end) and a per-store decision comparison. Random stimulus does not land on equality.
4. **Suite composition vs checker power:** 5 of 12 survivors are in `write_guard.sv`, which the 14-test mutation suite never runs.
5. **Formal:** the lazy-acceptance memory violates the quoted header contract yet is invisible to a `done`/`rdata` observer at latency 2 and 3 (unbounded proof for the 8-word instance), visible via `ready` or the internal acceptance event, visible at latency 1.

## 3. Exact assumptions and limitations
* Held-out independence covers sites and operators, not my prior knowledge; pool is 64 sites; 3 invalid mutants (generator bug) reported, not replaced. Freeze audit: 5 files changed after the freeze (acceptance script, `vx_activation.py`, `vl_tb.py`, `vl_runner.py`, 3 appended lock lines), original manifest kept, frozen versions recovered, verdicts reproduce. After CHG-031, `tb/tb_spec.sv` and `tests/spec_checks.py` also differ from the manifest (the campaign ran with the earlier bench; C2 matters only under injection, never enabled in the campaign).
* Survivor investigation is post-hoc; L103 and L150 remain inconclusive; no directed boundary test added.
* Formal: 8-word, fixed-latency, L in {1,2,3}; BMC depth 10/14 is bounded absence, PDR proofs hold for that instance only; legal master defined relative to the reference model's `done`.
* `arch-test` retained from the earlier run (37/37 x3), justified by file comparison, not re-executed.
* Held to the documented interfaces only (KI-013/014/015); equivalence claims (L94, L174) rest on interface text plus experiments.
* The acceptance run 1 logs were lost in a reboot.

## 4. Contribution split (state what is true; edit the user column)
* **Agent-assisted (this session):** all new checkers, scripts, experiments, campaigns, formal harness, change-log entries and documents listed above; every command was run and its output recorded.
* **Yours (what the record shows):** the assignments and acceptance criteria; the decisions to keep timeouts as non-detections, freeze scope and stop; approval of long runs; the rules (no push/commit by agent, no co-author trailer, SOP untouched); the project's baseline RTL/spec, locked tests and original mutant lists; the git history. **You commit and push.**
* Be ready to say which parts you reviewed line-by-line; anything you have not read you should read before claiming it.

## 5. Interview questions and short answers
* *Why is a timeout not a detection?* No bounded reference run proves the hang belongs to the fault; an unrelated hang or slow build gives the same symptom. Derive a behavioural property (e.g. report one cycle after the HALT store) and fail on it.
* *How did you bound progress without an arbitrary deadline?* From the protocol: one request in flight, `done` within MAXLAT of acceptance; the store transaction bound doubles it for write-back + store. The I-port bound was removed after false positives (D priority may starve I).
* *What does 67.6% mean?* Detection among valid mutants of a small, predeclared pool under a suite that omits the guard test; not a coverage number.
* *Which escape matters most and how would you expose it?* D3 hysteresis boundary: directed stimulus at count = THRESHOLD/2 plus a decision-level comparison.
* *How do you know the freeze meant anything?* Manifest of 116 hashes before generation; post-run verify found 5 changed files, all analysed, frozen versions recovered, campaign rerun reproduces.
* *Witness vs proof?* A witness is one legal history; PDR PROVED is universal for the instantiated model; BMC pass is only "no counterexample within N steps".
* *Why is the lazy-accept memory a defect but a different LFSR is not?* The first breaks quoted text (accept in the idle cycle; done L after acceptance); the second stays inside "1..2L-1".
* *What was wrong with C2 and how did you fix it?* It counted a net that includes injected bubbles; fixed to count the cache's own miss, with a control proving it still fires under injection.

## 6. Version control
**Include** (by name; commands were given in the previous message, plus the new files below): `writehammer/tb/spec_*.sv`, `tb_spec.sv`; `writehammer/tests/{spec_checks,mutation_verdict,run_mutants_strict,classifier_selftest,vx_*}.py`, modified `guard_mutants.py`, `run_mutants.py`, `arch_mutant_check.py`, `vl_tb.py`, `vl_runner.py`; `writehammer/scripts/{vx_acceptance.sh,vx_freeze.sh,vx_audit_results.py,vx_reconcile.py}`; `writehammer/Makefile`, `docs/{CHANGE_LOG,KNOWN_ISSUES,LOCKED.sha256}`; `docs/verification_extension/*.md`, `formal/`, `memiface/`, `evidence/{acceptance,fresh2,activation,formal,cache_experiment}`, RUN_LEDGER.tsv; `Multi_cycle/` demo files; `docs/handover/`.
**Consider excluding or reviewing:** `docs/verification_extension/evidence/{strict_main,strict_final,second_clean,legacy,logs,fresh_*_results.json}` (17 MB total, large historical logs: keep only if you want full provenance); `writehammer/logs/runs/*` (run logs); root `README.md` (check `git diff`, roadmap edit was reverted); `docs/handover/*` (agent working notes, optional).
**Never commit:** `work/`, `.venv/`, `third_party/`, `__pycache__`, the scratch dir `/tmp/claude-1000/...`, docker/formal run directories, VCD scratch.
