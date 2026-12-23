# Paired formal memory-interface experiment (requirement 5): COMPLETED with the existing container

(Earlier status "BLOCKED" is preserved at `evidence/legacy/formal_status_blocked_2026-12-20.md`: the host has no formal tools; the pinned container does.)

## Tooling
Reference script used read-only: `/home/kritin/Scratch/personal/sv_practice/PROJECTS/PROTOCOL_EMULATOR_ASIC/verification_extension/scripts/vf_run.sh` (not modified; that project untouched). Image `ghcr.io/librelane/librelane:3.1.0.dev3`, Yosys 0.66, SBY 0.66, Yices 2.8.0 (mounted by the script), `--network none --memory 3g --cpus 2`, wall limit 240 s per job, one container at a time (the script's global `flock /tmp/vx_formal.lock`; it queued behind the user's own formal runs, so wall-clock times in `results.tsv` can include queue time and are not solver times).
Files: `formal/make_variants.py` (builds model A = unmodified `rtl/mem_model.sv` renamed `mem_model_a`, model B variants from `memiface/run_memiface.py` renamed `mem_model_b`; the only addition is the observation port `dbg_accept`, no logic change), `formal/miter.sv` (harness), `formal/run_formal.py` (matrix), `formal/replay.py`, `formal/replay_all.py`. Results: `evidence/formal/results.tsv` (37 jobs), `evidence/formal/replay_results.tsv`, witness VCDs `evidence/formal/*.vcd`.

## Definitions
* **Legal environment and fairness.** Both models receive the same inputs. A master holds `valid` and all request fields until `done` (documented port protocol, `rtl/mem_model.sv` header); addresses are line aligned and inside the 8-word array; `rst_n` is low in cycle 0 only; no request in cycle 0. "done" in the hold rule is model A's. There is **no fairness assumption** beyond that: nothing assumes a request is ever issued, and starvation of the I port by the D port is allowed. For L>=2, B's done equals A's done (proved below), so the same histories are legal for B too.
* **Documented acceptance obligation** (from the header): OB1 `ready` pulses in the cycle the request is accepted, and an idle memory accepts a valid request in that cycle ("a request that arrives while the memory is busy waits for the next idle cycle"); OB2 `done` is high exactly LATENCY cycles after the acceptance cycle (acceptance = cycle 0). Both are checked on the port pins only (acceptance = `valid && ready`).
* **Observation boundary.** The six port outputs `i_/d_ ready`, `done`, and `rdata` (compared only in its `done` cycle, the only cycle where it is defined). `PROP_NOREADY` = done + rdata; `PROP_FULL` adds ready; `PROP_ACCEPT` compares the internal acceptance event `dbg_accept` = (state == IDLE && a request is latched) in both models.
* **Matched initial state.** Both models in reset in cycle 0 (asynchronous reset forced through `async2sync`); memory array zero-initialised; the same shared input stream.
* **Sampling convention.** Properties are evaluated at every step after reset, on the values in the same cycle (combinational outputs sampled before the edge).
* **Horizon.** BMC depth 14 (single-model obligations) and 10 (pair properties: two memory arrays make the SMT problem blow up beyond ~11 steps; observed: step 12 took more than a minute and was still growing, so depth 10 was chosen before the matrix was run). `abc pdr` (IC3) engine for the unbounded proofs. Parameters: LATENCY in {1,2,3} (fixed latency; `RANDOM_LATENCY` is not modelled), `LINE_BYTES` 16, 8 words.

## Results (all 37 jobs gave the expected outcome; `evidence/formal/results.tsv`)
| Question | Case | bmc | pdr |
|---|---|---|---|
| Does the **variant violate the documented contract**? (V1 = lazy acceptance) | OB1 (accept in idle cycle), L=2 | WITNESS, step 1 | WITNESS |
| | OB2 (done exactly L after acceptance), L=2 and L=3 | WITNESS, steps 3 and 4 | WITNESS |
| Can the prohibited behaviour coexist with **indistinguishable external histories**? | V1 vs A, `PROP_NOREADY` (done + rdata), L=2 and L=3 | bounded pass (depth 10) | **PROVED (unbounded)** |
| | the same at L=1 | WITNESS, step 2 | WITNESS |
| Does **one extra observation** distinguish them? | V1 vs A, `PROP_FULL` (adds ready), L=2 | WITNESS, step 1 | WITNESS |
| | V1 vs A, `PROP_ACCEPT` (internal acceptance event), L=2 | WITNESS, step 1 | WITNESS |
| Control: good vs good (B = unmodified copy) | OB1, OB2 (L=2), FULL (L=2, 3), ACCEPT | pass | **PROVED** |
| Control: visible fault | V4 (done one cycle late), V7 (done one cycle early): `PROP_NOREADY` | WITNESS, step 3 | WITNESS |
| Control: wrong binding (B's two done outputs swapped in the comparison) | `PROP_NOREADY_WRONGBIND`, V0 vs A | WITNESS | WITNESS |
| Control: unreachable trigger (fault needs a master that drops `valid` mid-request) | legal inputs | bounded pass | **PROVED** |
| | same fault with the legal-environment assumptions removed (`ILLEGAL`) | WITNESS | WITNESS |
| Non-vacuity | `cover` of a legal request that completes in both models | COVERED | |

## Replay on concrete RTL (`replay_all.py`)
Every witness (8 cases x 2 engines = 16 traces; the wrong-binding and ILLEGAL-input witnesses are deliberately not replayed, they are not legal histories of the model pair) was replayed by an `iverilog` testbench that drives the unmodified `rtl/mem_model.sv` and the generated variant with the exact per-step inputs of the trace. All 16 replays reproduce the violation: first divergence at the same step as the formal failure for `PROP_NOREADY`, `PROP_FULL`, `PROP_ACCEPT`, OB1 (steps 1 or 2, V4/V7 step 3). For OB2 the testbench also measures B's accept-to-done directly: L=2 gives 1 (documented 2), L=3 gives 2 (documented 3), at the step the formal engine failed (3 and 4). The first A-vs-B difference for those traces is earlier (the late `ready`, step 1).

## What is established, and what is not
1. **The variant really violates the contract**, for every L tried (witness, replayed on RTL). Finite witness = proof of violation.
2. **The violating behaviour hides behind an observer that sees only `done` and `rdata`**: for L=2 and L=3 this is an unbounded proof for these two instances under the stated assumptions. For L=1 it does not hide (the variant's `done` is one cycle later; witness).
3. **One extra observation distinguishes them**: the `ready` pin or the internal acceptance event, at step 1 (witness).
4. Evidence kinds are kept separate: finite witnesses (rows marked WITNESS), bounded absence of witnesses (BMC bounded pass: no counterexample within 10 or 14 steps, NOT a proof), unbounded proofs (PDR PROVED, only for the instantiated parameters).
5. **Not covered**: other latencies (> 3), other line sizes or array sizes, `RANDOM_LATENCY=1`, scale of the real 64 KiB memory (the proof is for an 8-word instance; the generalisation is an argument by symmetry, not a theorem), and the formal model's `hold-until-A's-done` legal-master definition for variants whose `done` timing differs (those cases are exactly the ones reported as visible).

## Review 2026-12-22: is "defect" justified, and what each result type means
* **Documented requirement violated, quoted.** `rtl/mem_model.sv` header: "`ready` pulses in the cycle the request is accepted"; "`done` is high for exactly one cycle, LATENCY cycles after acceptance (acceptance cycle = cycle 0, so LATENCY = 1 means done in the next cycle)"; "a request that arrives while the memory is busy waits for the next idle cycle" (so an idle memory accepts at once). The lazy variant V1 accepts one cycle after `valid` is first presented, which breaks the third sentence (OB1, witness at step 1) and, because its `done` is not delayed, breaks the second (OB2: accept-to-done is L-1; witnesses at L=2 and L=3, reproduced on RTL). It is therefore a **defect against the written contract**, not a legal alternative. It is a defect the contract does not name as an *externally observable* obligation on `done`/`rdata`, which is why it hides from `done`/`rdata` observers.
* **Legal alternatives are different:** a variant that only changes the pseudo-random latency sequence (cf. FRESH2 `G_mem_model_L109`) stays inside "1 .. 2*LATENCY-1" and is legal; the formal model does not model `RANDOM_LATENCY`, so the formal experiment says nothing about it.
* **Existential vs universal:** a WITNESS row is existential (one legal history exhibits the violation or the divergence). A PROVED row is universal but only over the instantiated model: all legal input histories of the 8-word, 16-byte-line, fixed-latency instance with LATENCY in {1,2,3}, under the stated legal-master assumption. Nothing is universal over other latencies, line sizes, memory depth or random latency.
* **Bounded vs unbounded:** BMC "bounded pass" = no counterexample within 10 (pair) or 14 (single model) steps; not a proof. PDR PROVED = unbounded for the instance. The observation-equivalence result ("`done` and `rdata` histories identical for L = 2, 3") is the PROVED row; at L = 1 the same property has a witness (visible).
* **Fairness/legal-history subtlety:** the legal-master assumption is stated relative to model A's `done`. For V1 at L >= 2 B's `done` equals A's (that is exactly what the PROVED row says), so the histories are legal for both; for the visible-fault controls (V4/V7) B's `done` differs and the histories need not be legal for B, which is why those rows are controls for visibility only and are not claimed as legal-history violations.
