# Fresh mutation study plan (declared before any fresh mutant was run)

> NOTE (2026-12-22): this is the plan of the FIRST fresh campaign (previously exposed, tuned on). The held-out campaign is `FRESH2_REPORT.md`.

Declared 2026-12-20 10:57 IST. Generator: tests/vx_fresh_mutants.py (MCY unavailable: no yosys). Seed 20261220.
plan.json sha256: edad6300cb69c1dde88c0180c76cbf4eaf9f8e57df6b482039dda851952609f7 (generated from rtl/, hashes of every rtl file inside).
Frozen checker+suite: sha256 over sorted file hashes of tests/ rtl/ tb/ = dae4c454e6349a2651e8a2996fb0d96bd255435ce1351f124083b15c6c75df67 (snapshot snap_fresh; same classifier and SUITE as the strict base campaign).
Operators: REL ==/!=, LOG &&/||, BIT &/|, CONST 1'b0/1'b1, INC +1->+2, NEG if(c)->if(!(c)).
Partitions by module: dev = alu hazard_unit icache mem_model pc (eligible 0/29/20/22/0 sites); eval = alu_decoder main_decoder immediate_generator control_unit f_d_reg d_e_reg e_m_reg m_w_reg regfile dcache (eligible 9/23/0/0/0/3/0/0/2/64).
Modules with 0 eligible sites (single-line operators absent) are reported as such, not replaced. Excluded: write_guard cache_system core_only imem dmem rv32_top_pipelined.
Sample: dev 12, eval 36, stratified round-robin over modules; every selected case is run. Budget: 1 worker, JOBS=1, 900 s per child, ulimit 4 GB.
Rule: no suite change after the dev pilot; if the suite changes, this eval result is kept and a new untouched partition is required.

## Re-freeze 12:29 IST (before any fresh result was used)
A classifier bug found in the base campaign (a mismatch line containing "timeout=False" matched the case-insensitive timeout pattern) was fixed in tests/mutation_verdict.py, with a new self-test case. The two dev-pilot results produced under the earlier freeze (hazard_unit_L56, icache_L89, both CONFIRMED_FAILURE) are discarded. New frozen hash (tests rtl tb, snapshot snap_fresh2): 57cc7c1f79231751b7efdbd12737bbf2a14ec427dbeb74c35322fec002c4757b. plan.json unchanged (sha256 above).
