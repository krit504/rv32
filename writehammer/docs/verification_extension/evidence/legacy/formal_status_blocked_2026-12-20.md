# Formal task status: BLOCKED (no formal tool); bounded explicit-state substitute completed
Checked: `which yosys sby z3 yices-smt2 boolector bitwuzla` -> none; `python3 -c "import z3"` -> ModuleNotFoundError. No MCY either.
What was done instead (memiface/pair_search.py): exhaustive enumeration of legal input histories up to depth 16 over a hand-written
abstraction of the arbiter (idle/busy, owner, counter, per-variant extra state), paired correct-vs-modified with shared inputs, matched
reset state and latency choice coupled by request identity; first hidden (ready/ownership) vs first visible (done) divergence; correct-vs-correct
control = no divergence. This is NOT a proof and says nothing about the RTL beyond the abstraction. The abstraction was cross-checked only by
running the same variants as real RTL patches in simulation (memiface/run_memiface.py): hidden-only variant V1 shows 0 observer detections with
ready differing in 25/25 scenarios per config, as the search predicts.
Outstanding command (needs yosys+sby or similar): none written; a SymbiYosys miter of mem_model vs a modified copy with `assume` on legal masters would be the next step.

## Re-check 2026-12-20 ~14:50 IST
`which yosys sby z3 bitwuzla boolector` finds nothing. An unrelated `yosys-abc` process under /nix/store was seen once in `ps` earlier; it was not started by this work, /nix/store is not visible from this shell, and the process was gone at re-check. No formal result was produced; the task stays BLOCKED.
