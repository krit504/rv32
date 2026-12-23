# Handover (closure pass, part 2) — facts only
R=PROJECTS/RV32I  W=R/writehammer  V=W/docs/verification_extension  S=/tmp/claude-1000/s/092570810192/scratchpad (scratch can vanish on reboot; it did once)

## 1. In progress / next steps
- Acceptance run3 RUNNING: `ACCEPT_ROOT=$S/accept systemd-run --user --scope -q -p MemoryMax=5G -p CPUQuota=100% scripts/vx_acceptance.sh --full` log $S/accept/run3.log, snapshot $S/accept/20261222-121443-648913, steps in .../_out/steps.tsv. Steps: locks, locks-selftest, lint, spec_checks, classifier (all rc0 so far), invariant, test (cap 21600s), audit, test-guard, demo-all, guard-integration(--full). arch-test NOT in it (use --arch to add; RTL unchanged: decide by comparing rtl hashes vs previous arch run).
- Run2 (rc: test=124 = my 9000s cap, test-guard 0 after CHG-030, others 0) preserved in V/evidence/acceptance/run2_rc124/. Cap now 21600 in scripts/vx_acceptance.sh (edited after freeze; frozen copy recovered).
- TODO after run3: `--decisive` second snapshot + auto-compare normalized.tsv (step,rc) of run3 vs decisive; re-run FRESH2 campaign under current tree (`python3 tests/vx_fresh2_mutants.py run --out DIR` with DIR/plan.json copied from V/evidence/fresh2/plan.json) and compare per-id verdicts with V/evidence/fresh2/results.json (reproducibility after vl_tb/vl_runner CHG-030); label it reproducibility, NOT a fresh eval.
- Item 4 survivors: experiments done (tests/vx_survivors.py, results $S/surv/*.json + run.log; COPY to V/evidence/fresh2/survivors/ and lock new files with `scripts/check_locks.sh --add`; CHG entry only for edits to already locked files, next CHG-031).
  NEXT: run existing unmodified tests/write_guard_test.py (62 checks) against the 5 write_guard survivors using guard_mutants.run((name, old, new)) 3-tuples (imports: guard_mutants.run; env RTL_DIR/WORK_ROOT) to show whether the project's own guard gate catches them; plus L85 independent observer (count cycles u_icache.state==LOOKUP(0) vs ic_cnt_lookup in VCD baseline vs mutant); then write results into FRESH2_REPORT (keep original 25/37 table untouched, add "post-hoc investigation" section), CLASSIFICATION.
- Docs still to update: STATUS.md (old 2026-12-20 text; needs per-requirement acceptance table w/ commands, rc, evidence paths, limitations, run2 rc124 history), EVIDENCE.md, FRESH2_REPORT.md, RECONCILIATION.md, INTERVIEW_GUIDE.md (+ freeze audit section, survivors findings, formal review wording).
- Do NOT git add/commit/push; no SOP edits. End final message with `git add` by file name + commit message without co-author trailer (user commits).

## 2. Commands
- locks: `scripts/check_locks.sh [--add]` (70 locked ok). freeze: `scripts/vx_freeze.sh create|verify V/evidence/fresh2/FREEZE_MANIFEST.sha256`.
- spec checks: `cd tests && python3 spec_checks.py` (66/66); extended suite: `python3 tests/vx_extended_suite.py`; fresh2: tests/vx_fresh2_mutants.py gen|run; activation: tests/vx_activation.py --plan P --id ID --part f2 --out D [--extra K=V,..]
- survivors: `cd tests && nice python3 vx_survivors.py --plan $S/surv/plan.json --out $S/surv [--only ID]` (plan.json = {"f2":{"selected":[sites]}} built from V/evidence/fresh2/plan.json + survivor_ids.txt)
- formal: formal/run_formal.py, replay_all.py (REPLAY_ROOT env); vf_run.sh queues on /tmp/vx_formal.lock behind user's container jobs.
- tool sleep must be <120s.

## 3. Key facts
- Freeze audit (item 3): manifest V/evidence/fresh2/FREEZE_MANIFEST.sha256 (created 2026-12-21 01:23 IST; plan sha 5f79d6b4...; campaign finished before 02:3x). Four files differ now: scripts/vx_acceptance.sh (frozen b9d3a1927252; edited after: --arch/--decisive flags, test cap 9000->21600), tests/vx_activation.py (7f7077b70379; CHG-028/029 --extra, SCOPE; post-hoc analysis tool, never in campaign), tests/vl_tb.py (3302414149a2 = git HEAD) and tests/vl_runner.py (6087a8ec6fe5 = HEAD) (CHG-030 ETXTBSY retry, edited 03:20 after campaign). Frozen versions recovered, hashes verified equal: V/evidence/fresh2/frozen_recovered/{vx_acceptance.sh,vx_activation.py,vl_tb.py,vl_runner.py}. Campaign results/run.log contain 0 occurrences of "Text file busy"/Errno 26 => retry path never triggered; vl_* indirectly executed (dcache_test etc.), acceptance.sh/activation not executed. Original manifest must NOT be regenerated.
- FRESH2: 40 mutants+5 controls, 24 frozen-suite detections +1 spec-only (G_icache_L86), 12 survivors, 3 invalid (TERN_SWAP syntax), 0 FP. 25/37=67.6%.
- Survivor experiment results (vx_survivors): 
  L174 peek_addr 12->13: act 2/2, obs 0; dcache ignores peek_addr[1:0] (KI-014) => EQUIVALENT by documented interface.
  L198 unused_obs: in OBSERVE=0 generate branch; OBSERVE=0 experiment act 0/1 (baseline itself had specfail since dc_tr_* gone) => dead sink, unobservable (no loads).
  L109 mem_model LFSR: act, obs (latency sequence differs, summary differs), arch equal, checkers 0 fail (H2 latency range holds) => legal alternative implementation (spec-equivalent).
  L127/129/130 stall-injection LFSRs (INJECT_STALL_SEED=3 via default-param patch): act 2/2, obs, arch equal => legal alt (T2.2 says arch results must not change). CAVEAT FOUND: my C2 counter check FAILS ON THE BASELINE when injection is on (ic_cnt_stall counts icache imiss, independent count uses injected imiss) => C2 valid only with INJECT_STALL_SEED=0; document as limitation (don't change frozen tb). CACHES=0 experiments errored ("not enough values to unpack" in parse_vcd) - inconclusive, keep.
  L185 placebo `<`->`<=`: with PLACEBO_RATE = x3[15:0] of first store (xorshift seed1) act 2/2 obs 2 arch_diff 1, no checker => REACHABLE UNDETECTED FAULT (boundary; generic rate 30000 not activated: 1/65536 chance).
  L163 hysteresis `<`->`<=` HALF: D3 MODE=1 window40 thr4 burst/low sweep: act 14/18, obs 11 (bypass counts differ), arch equal, checkers 0 => REACHABLE UNDETECTED.
  L103 window timer: act 18/18 but obs 0 across storm+sweep => activated but unobserved at these stimuli (inconclusive; window edge 2 cycles later; no output difference seen).
  L87 D2 hash multiplier 167->168 (even): D1 not activated; D2 (DETECTOR=3 M=16) act 3/3 obs 3 arch_diff 1 => REACHABLE UNDETECTED (note guard_mutants G15 hash_not_odd_multiply catches an analogous mutant with write_guard_test).
  L150 hot_store index: act 0/3 (D1, D2 storms): not activated => inconclusive (statically: select upper bits zero?).
  L85 cnt_lookup -1: act, propagates to ic_cnt_lookup only, arch equal, no checker examines cnt_lookup => genuinely missed.
- STRUCTURAL FINDING: mutation SUITE (14 tests: cache_integration, mem_model, random, stall_injection, perf, subword_c0/c1_l2, toolchain, nohazard_c0/c1_l2, hazard_fwd/nofwd/c1_l2, dcache_quick) + spec_checks never runs tests/write_guard_test.py; write_guard is covered by separate gate guard_mutants.py (19 hand mutants). 5 of 12 survivors are in write_guard.sv. Likely most interesting escape: L185/L163/L87 (reachable, observable, arch result differs/bypass decision differs) -> needed stimulus: exact-boundary values (rate==x3 low bits; cnt==HALF at window end; hash bucket collision pattern); observation: compare bypass decisions against a reference model (write_guard_test has a model: G17 message "RTL ... model").
- Formal review (item 5) to write: V1 lazy accept violates OB1 (idle memory accepts in same cycle: header text "request that arrives while the memory is busy waits for the next idle cycle"; ready pulses in acceptance cycle) and OB2 (done exactly LATENCY cycles after acceptance). Be explicit: witnesses are existential; PDR PROVED = universal for the 8-word, fixed-latency, L in{1,2,3} instance under the legal-master assumption (holds until A's done); BMC bounded depth 10/14 not proof; "legal alternative" = V1 is NOT a legal alternative because contract violated, but its done/rdata are indistinguishable (hidden defect); L109/INJECT LFSR variants ARE legal alternatives.

## 4. Problems & fixes
- ETXTBSY race (threads exec freshly built Vsim) -> CHG-030 retry in vl_tb.run_exe. make test 124 = outer cap too small.
- vx_freeze verify flags the 4 files above; explain, do not regenerate.
- Bash tool kills >120s sleeps into background; session once died (reboot) and scratch vanished; keep repo evidence copies.
- no rm -rf (blocked): use new dir names.
## 5. Rules
caveman+ponytail style; final reply ends with skipped/risk line; times IST; user approved multi-hour jobs and said do not stop to ask runtime permission; caps: nice, 1 job serial, systemd scope 5G/100%; preserve failed attempts; never alter mutants/criteria/timeouts(simulation-level)/RTL.
