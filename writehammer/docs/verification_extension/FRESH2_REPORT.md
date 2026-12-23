# Genuinely fresh campaign (requirement 4)

Three campaigns are reported separately. Only the third is held-out evidence.

| Campaign | What it is | N | Result (extended suite = 14 frozen tests + `spec_checks`) | Status |
|---|---|---|---|---|
| A. Original | the hand-written mutant lists of the project (51 non-equivalent + C6X) | 52 | frozen suite: 51 confirmed, 1 timeout-only (P6). Extended: P6 now CONFIRMED by assertion (`SPECFAIL halt cycle=12 HALT report missing or late`), so 52/52 confirmed; X1/X2 confirmed at the transaction (guard suite 19/19 vs 17/19 before) | not independent: the suite was built against these |
| B. Previously exposed (fresh dev + eval of the first closure) | 12 dev + 36 eval mutants whose results were looked at and used to design the new checkers | 48 | frozen suite: dev 8 confirmed / 3 survivors / 1 host timeout; eval 34 confirmed / 1 timeout-only / 1 survivor. Extended suite on the six unresolved cases: L93, L73, L80, L184 confirmed by assertion, L159 confirmed by the P1 assertion (before the host timeout), L94 survivor (classified equivalent, `CLASSIFICATION.md`). Totals now: dev 11 / 1 survivor, eval 36 / 0 | **tuned on**: not a held-out number |
| C. Genuinely fresh (this file) | unseen sites + new operators, predeclared and frozen before generation | 40 + 5 controls | below | held-out |

## Predeclaration (written before any mutant of C ran)
* Generator `tests/vx_fresh2_mutants.py` (locked, sha256 `17a6d979...84ede`, CHG-027). Plan `evidence/fresh2/plan.json`, sha256 `5f79d6b4ef7ee482634f4b4060b3033f2d17d44f3ac991172c99e7e1544c7d24`, seed `20261221`, N = 40.
* Freeze: `scripts/vx_freeze.sh create` hashed 116 files (all checkers `tb/*.sv`, all `tests/*.py` and mutant lists, scripts, RTL, Makefile, CRITERIA, spec, LOCKED.sha256) into `evidence/fresh2/FREEZE_MANIFEST.sha256` (manifest sha256 `3c2aad490562472f...`) before `gen` and before the run.
* Independence: operators ADD_SUB, SUB_ADD, SHL_SHR, SHR_SHL, LT_LE, LE_LT, GT_GE, XOR_AND, TERN_SWAP, CONST_PLUS share none with the earlier operators (REL ==/!=, LOG, BIT &/|, CONST 1'b0/1'b1, INC +1->+2, NEG if). Sites: every line patched by an earlier mutant (original lists and fresh dev/eval) is excluded by text (excluded counts per module are in `plan.json`). Mechanisms differ by construction (arithmetic/shift/comparison-boundary/ternary-arm/constant-value instead of Boolean/equality/negation).
* Pool = all 21 `rtl/*.sv` modules (the first campaign's exclusions write_guard, cache_system, core_only, imem, dmem and rv32_top_pipelined are now included). 64 eligible sites remain after excluding 69 earlier-patched candidates; 40 selected by seeded round-robin over modules (9 modules have eligible sites: dcache 6, mem_model 6, rv32_top_pipelined 6, write_guard 5, alu 4, icache 4, regfile 4, hazard_unit 3, cache_system 2). Exclusion: mutants whose patch does not compile are reported as invalid, never replaced.
* Independence limit (honest): the eligible pool is small (64 sites after excluding 69), so 40 of 64 is not a sparse sample; an unseen-site claim holds, an unseen-*module* claim does not (the 12 other modules have no eligible site under these operators after the exclusions). The author knew the failure classes of the first campaigns when writing the operators; the operators are different but not blind.
* Legal controls: `CONTROL_unmutated`, two comment-only and two whitespace-only edits. Any detection of these = false positive.
* No tuning: no checker, stimulus, criterion or lock-listed file was changed after `gen`; the post-run `vx_freeze.sh verify` reports exactly one changed file, `tests/vx_activation.py` (CHG-028/029, the analysis tool used after the campaign to classify survivors; it plays no part in any verdict). Output: `evidence/fresh2/freeze_verify.txt`.

## Results (`evidence/fresh2/results.json`, `run.log`; one job at a time, `nice` 10, 4 GB cap)
| Class | Count |
|---|---|
| Controls surviving (correct) | 5 / 5, **false positives 0** |
| Mutants run | 40 |
| Invalid (patch does not compile: `ALUResult=(c ? 32'd0) : 32'd1;`) | **3** (G_alu_L23, G_alu_L26 and G_mem_model_L107, all TERN_SWAP). Generator defect: the ternary regex ends at `;` inside a parenthesised expression. Reported, not replaced, not hidden (replacing them after seeing results would be tuning). |
| Valid mutants | 37 |
| Confirmed by the 14 frozen tests | 24 |
| Confirmed only by the new `spec_checks` | 1 (G_icache_L86 `cnt_stall + 1 -> - 1`) |
| Survivors | 12 |
| Host timeouts / SIM_TIMEOUT-only | 0 |

Detection rate on valid mutants: extended 25/37 = 67.6 %; frozen suite alone 24/37 = 64.9 %. If the six survivors that are equivalent or unobservable are removed from the denominator (below), 25/31 = 80.6 %. Neither number is a coverage claim: the pool is small and the equivalence column is argued, not proven.

## The 12 survivors, classified by experiment (`evidence/fresh2/activation/`, `tests/vx_activation.py`)
| Mutant | Experiment | Class |
|---|---|---|
| G_icache_L85 `cnt_lookup + 1 -> - 1` | activated 12/12, propagated to `ic_cnt_lookup`, architecture identical | **genuinely missed**: nothing checks `cnt_lookup` (the new C1/C2 checks cover `cnt_miss` and `cnt_stall` only) |
| G_write_guard_L103 `WINDOW_CYCLES - 1 -> + 1` | activated 2/2 only with `DETECTOR=4 MODE=1 WINDOW=40`; no output differs in those runs | **missed or unobservable at the stimulus used** (window one cycle longer; no test compares the window edge) |
| G_write_guard_L150, L163, L185, L87 | not activated in 12 default runs nor in the extra D3/D2 configuration | **unresolved**: activation by the frozen tests' own stimulus was not measured; not claimed equivalent |
| G_mem_model_L109 (LFSR feedback `^ -> &`) | activated 12/12, propagated in the 4 random-latency runs, architecture identical | **spec-equivalent**: only the pseudo-random latency sequence changes, any value in 1..2L-1 is legal |
| G_rv32_top_L127, L129, L130 (stall-injection LFSR) | not activated: the injection feature is off in the experiment | **spec-equivalent by the same argument** (a different legal pseudo-random stall pattern); not activated here, so unmeasured |
| G_cache_system_L174 (`peek_addr` constant) | activated in `u_caches` 12/12, propagated 0/12 | **unobservable** in this configuration: OBSERVE path unused |
| G_cache_system_L198 (`unused_obs ^ -> &`) | not activated | **dead logic** (lint sink), unobservable by construction |

Counts: genuinely missed or boundary-untested 2, unresolved 4, spec-equivalent 4 (L109, L127, L129, L130), unobservable/dead 2 (L174, L198). Total 12.

## What this does and does not show
* The extended suite gives 25/37 valid fresh mutants with 0 false positives on 5 controls; the new checkers added 1 detection that the old suite lacked (the counter checks were designed on `cnt_miss`/`cnt_stall`, so it generalised by one sibling counter; `cnt_lookup` it did not).
* The new checkers were NOT shown to be complete: counters, write_guard windows/hysteresis/PLACEBO and the stall-injection LFSRs are untested interfaces. They are listed as open, not fixed, because fixing them now would be tuning on the held-out set.
* 3 invalid mutants are a generator defect, documented here and in the handover (CHG-027 fixed the earlier, pre-run defects only): the fix would require a new generator version and a new campaign.

---
# Addendum 2026-12-22 (A): audit of the frozen manifest (requirement 3 of the second pass)
`vx_freeze.sh verify` reports FOUR changed files, not one (my earlier text listed one and, later, three; the four are below). The original manifest `evidence/fresh2/FREEZE_MANIFEST.sha256` (created 2026-12-21 01:23 IST, manifest sha256 `3c2aad49...`) is **not regenerated**.
| File | Frozen sha256 (prefix) | When changed (mtime) | Why | Executed by the campaign? |
|---|---|---|---|---|
| `scripts/vx_acceptance.sh` | b9d3a1927252 | 2026-12-22 12:14 (flags `--arch`/`--decisive` added 2026-12-21 ~02:45; `make test` cap 9000 -> 21600 on 12-22) | acceptance wrapper, written for requirement 6 | **No.** Not called by any campaign step |
| `tests/vx_activation.py` | 7f7077b70379 | 2026-12-21 02:40 (CHG-028 `--extra`, CHG-029 scope map) | post-hoc analysis tool for the survivors | **No.** Created and used only after the campaign |
| `tests/vl_tb.py` | 3302414149a2 (= git HEAD) | 2026-12-21 03:20 (CHG-030) | retry exec on ETXTBSY | **Indirectly yes** (Verilator test benches used by several suite tests) |
| `tests/vl_runner.py` | 6087a8ec6fe5 (= git HEAD) | 2026-12-21 03:20 (CHG-030) | same | **Indirectly yes** |
Order of events from the session record: freeze 01:23 -> campaign (finished before the survivor analysis began ~02:2x, results copied 02:41) -> the three edits above. All four edits are therefore post-campaign. The exact campaign end time is from my session sequence, not a filesystem stamp (the scratch run directory was lost in a reboot); the evidence copy `results.json` has mtime 02:41.
Recovery: `evidence/fresh2/frozen_recovered/` holds the frozen versions; each was verified to hash to the manifest value (vl_tb/vl_runner = `git show HEAD:`; vx_activation.py and vx_acceptance.sh = the current file with the logged edits reversed, hash-equal to the manifest, which proves the reversal exact). Difference for vl_*: only `run_exe`, which retries `subprocess.run` when `OSError.errno == 26`; a nonzero exit, crash or timeout is never retried. Evidence that the retry could not have changed a campaign verdict: `results.json` and `run.log` contain no "Text file busy"/"Errno 26" (0 occurrences), so the new branch was never taken, and the three INFRA_FAILURE entries are iverilog syntax errors from the generator. Reproducibility under the current tree is checked by re-running the campaign (see addendum C when complete).
**Claim revised:** the campaign is independent of the survivor investigation and of the acceptance wrapper. It depended on the *frozen* behaviour of `vl_tb.py`/`vl_runner.py`, which differ from today's only by the ETXTBSY retry. "Independence" holds for sites and operators; it does not hold for the author's knowledge of earlier failure classes (stated above), and the freeze manifest is a record, not an enforcement (nothing prevented edits; `verify` detected them).

# Addendum 2026-12-22 (B): the 12 survivors investigated (post-hoc; the 25/37 result above is unchanged and permanent)
These experiments re-run the SAME mutants with new, mechanism-driven stimulus (`tests/vx_survivors.py`, `tests/vx_guard_on_survivors.py`, `tests/vx_lookup_observer.py`; raw results `evidence/fresh2/survivors/`). They are an investigation, **not a fresh evaluation**: no checker was added or changed to improve any score.
Categories: UNDETECTED FAULT (reachable, changes internal behaviour, reaches an observable, nothing in the suite checks it); SUITE GAP (an existing gate detects it, but it is not part of the mutation suite); LEGAL ALTERNATIVE (changes behaviour inside what the interface allows); EQUIVALENT / DEAD; INCONCLUSIVE.
| Mutant | Activated | Changed behaviour reached an observable | Examined by an existing checker? | Class |
|---|---|---|---|---|
| G_icache_L85 `cnt_lookup + 1 -> - 1` | 2/2 | `ic_cnt_lookup` counts down (0, ffffffff, ...), architecture unchanged | no checker reads `cnt_lookup`; a "counter never decreases" observer flags it at the 2nd sample (`vx_lookup_observer.py`); an exact LOOKUP-cycle relation was NOT established (baseline off by 3, alignment unresolved) | **undetected fault** |
| G_write_guard_L163 hysteresis `< HALF -> <= HALF` | 14/18 in the burst sweep (0/2 in plain storms) | yes: bypass counts differ in 11/18, architecture equal | frozen suite: no (it does not run `write_guard_test`); `write_guard_test.py` with its reference model: **SURVIVED** | **undetected fault, violates the documented rule** ("released if the final count is **below** THRESHOLD/2") |
| G_write_guard_L185 placebo `< RATE -> <= RATE` | 2/2 when `PLACEBO_RATE` = the first store's `x3[15:0]` (derived from the xorshift recurrence); 0/1 for a generic rate | yes: bypass decision differs on that store, 1/2 runs even changed the memory fingerprint | frozen suite no; `write_guard_test` SURVIVED | **undetected fault** (boundary; 1 value in 65536 per store) |
| G_write_guard_L87 D2 hash multiplier `167 -> 168` | D1: 0/3; D2: 3/3 | yes, bypass pattern differs, architecture differs in 1 run | frozen suite no; **`write_guard_test.py` CAUGHT it** (`rand_3_hot: cycle 25: RTL (1,1,16,9,5,2) model (0,1,16,9,5,2)`) | **suite gap**: the fault is detectable, the mutation suite never runs the gate that detects it |
| G_write_guard_L103 window timer `WINDOW-1 -> WINDOW+1` | 20/20 | **no output differed** in the storm and the 18-program sweep | `write_guard_test` SURVIVED | **inconclusive**: activated, unobserved; may be equivalent for these stimuli or need a longer window-edge observation |
| G_write_guard_L150 `hot_store` index width | 0/6 (D1 and D2 storms) | none | `write_guard_test` SURVIVED | **inconclusive**: not activated by any stimulus tried |
| G_mem_model_L109 LFSR feedback | 3/3 | latency sequence differs, architecture equal | yes (H2: every latency stays within 1..2L-1): no failure | **legal alternative implementation** (any in-range latency is legal) |
| G_rv32_top_L127/L129/L130 stall-injection LFSRs | 2/2 each (injection enabled by default-parameter patch, same in both builds) | stall pattern and `SPEC_SUMMARY` differ, architecture equal | the T2.2 contract says results must not change; all spec checks agree | **legal alternative** (a different pseudo-random stall pattern). A CACHES=0 variant could not be built into the VCD diff (script error, kept as inconclusive) |
| G_cache_system_L174 `peek_addr` 12 -> 13 | 2/2 inside `u_caches` | no: `peek_hit`/`peek_data` unchanged | KI-014 documents that `peek_addr[1:0]` is unused | **equivalent** under the documented interface |
| G_cache_system_L198 `unused_obs` | 0/1 (only OBSERVE=0 elaborates it; the OBSERVE=0 build also fails the trace checkers on the BASELINE) | none | n/a | **dead sink**: no loads, unobservable by construction |
Counts: undetected faults 3 (L85, L163, L185); suite gap 1 (L87); inconclusive 2 (L103, L150); legal alternatives 4 (L109, L127, L129, L130); equivalent/dead 2 (L174, L198). This **replaces** the first-pass counts in the survivor table above (2 missed / 4 unresolved / 4 equivalent / 2 unobservable); the first-pass table is kept as written.
**Finding: 5 of the 12 survivors are in `write_guard.sv`, and the mutation suite does not run `write_guard_test.py`**; the guard has its own gate (`guard_mutants.py`, 19 hand-written mutants). Running the project's own guard test on the 5 write_guard survivors catches 1 (L87) and misses 4 (L103, L150, L163, L185). So the "independent detection rate" mixes two effects: suite composition (L87) and checker power at exact boundaries (L163, L185, and probably L103/L150).
**Most interesting defensible escape: G_write_guard_L163.** It violates a documented rule (hysteresis "below THRESHOLD/2"), is reachable (11/18 targeted programs change observable bypass behaviour), and survives both the mutation suite and the guard unit test with its reference model. To expose it you need stimulus that ends a window with the counter exactly equal to THRESHOLD/2 while the flag is set (the burst/low-rate sweep does this) and an observer that compares the per-store bypass decision against a model, or a directed boundary test (count = HALF-1, HALF, HALF+1). Random stimulus at default parameters essentially never lands on the equality, which is why a random reference-model test misses it. No such directed test was added.
**[SUPERSEDED 2026-12-22 by CHG-031: C2 is now injection-aware, see STATUS.md; the text below is the finding as made.]** **Limitation of my own checker found here:** C2 (`ic_cnt_stall` vs an independent count of `imiss`) fails on the *unmutated* core when stall injection is enabled (the independent count sees the injected `imiss`; the cache counter does not). C2 is valid only with `INJECT_STALL_SEED = 0`, which is the only setting `spec_checks.py` uses; it has not been tested under injection and I did not change the frozen bench.

# Addendum 2026-12-22 (C): reproducibility of the campaign under the current tree (NOT a fresh evaluation)
After all edits (CHG-028..030, the three new analysis scripts, the acceptance wrapper), `tests/vx_fresh2_mutants.py run` was executed again on the same predeclared plan (sha256 `5f79d6b4...`) with the current working tree, serially under caps. Result (`evidence/fresh2/repro_rerun/`, `COMPARE.txt`): 45/45 ids, **0 verdict differences and 0 differences in the first-detecting test** (25 confirmed, 17 survivors incl. the 5 controls, 3 invalid). The original 25/37 result is unchanged and the rerun adds no new information about detection power; it shows that the post-campaign edits to `vl_tb.py`/`vl_runner.py` did not alter any verdict. Both result files are kept.

**Correction to addendum A (found at the final verify, 2026-12-22):** `vx_freeze.sh verify` now lists a FIFTH changed file, `docs/LOCKED.sha256`. It is in the freeze list; three lines were appended (append-only, no existing line rewritten) when `vx_survivors.py`, `vx_guard_on_survivors.py` and `vx_lookup_observer.py` were locked after the campaign. Not executed by the campaign. Output: `evidence/fresh2/freeze_verify_2026-12-22.txt`. The four-file count in the audit above was the state before those lines were added.
