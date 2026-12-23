# Experimental classification of the six unresolved fresh mutants (requirement 3)

Method (`tests/vx_activation.py`, all numbers from waveforms, not from reading the patch): the same stimulus (4 programs x 3 memory
configurations = 12 runs; bypass-store programs run with the ALWAYS/D1 arms so the restricted-store path is exercised) runs on the unmutated RTL
and on the mutant in `tb/tb_spec.sv` with a VCD dump and `+noabort`. The two VCDs are compared signal by signal.
ACTIVATION = a signal inside the mutated module differs. PROPAGATION = a signal outside the module differs. OBSERVATION = a differing
signal on a memory-port pin, an MMIO pin or an architectural fingerprint (`ARCH reghash/memhash`, printed at the end of every run).
EXAMINED = which frozen test/bench files mention the diverging signal, plus whether the new checkers fail.
Per-mutant JSON and a pair of gzip VCDs (first activating run) are in `evidence/activation/`. Plan hash of the six sites:
`edad6300...609f7`. Baseline runs (unmutated RTL) had 0 checker failures in all 72 differential runs.

| Mutant | Activated | Propagated | Architectural result differs | Observed at | Frozen suite examined that point? | Class | New checker that fails it |
|---|---|---|---|---|---|---|---|
| F_icache_L93 (`cnt_miss + 2`) | 12/12 | 12/12 | 0/12 (REGHASH, MEMHASH equal) | counter output `ic_cnt_miss` only | No test relates `ic_cnt_miss` to `ic_refill_cnt`; `tb_prog.sv` only prints it | **genuinely missed (untested)** | C1 `ic_cnt_miss == ic_refill_cnt`, first at cycle 53-202 |
| F_icache_L73 (offset bits `1`) | 12/12 | 12/12 | 0/12 | I-port address `ic_mem_addr` (0x0000000f instead of 0x00000000) | No. `mem_model` rounds addresses down to the line, so nothing downstream sees the difference | **genuinely missed (masked by the model's address rounding)** | memport H4 (line-aligned request), cycle 2 |
| F_mem_model_L80 (`done = done_now \|\| sel_d`) | 12/12 | 12/12 | 6/12 | `dc_mem_done` high with no request | The 14-test suite caught it as a HOST TIMEOUT only (dev run) | **detected, but only as a hang** (timeout-only); the new port check names the cause | memport H2 `done without an accepted request`, cycle 3-8 |
| F_mem_model_L94 (`d_rdata = (d_done \|\| !we_q)`) | 12/12 | 12/12 | 0/12 | `dc_mem_rdata` differs, but never while `done` is high on a read | Nothing reads `dc_mem_rdata` outside the done cycle (0 differing timestamps with done high and read) | **equivalent under the documented interface** (`rdata` is defined only in the done cycle of a read) | none (and none should: it stays a SURVIVOR) |
| F_dcache_L159 (WB `mem_valid = 0`) | 6/12 (the runs with a dirty-victim write-back) | 6/12 | 6/12 | the write-back never requests; request hangs | Frozen suite: host timeout only | **detected, but only as a hang** | dstore P1 progress bound `2*(2*MAXLAT+3)+2` derived from one-request-at-a-time + done within MAXLAT, cycle 38-54 |
| F_dcache_L184 (`if (!(!we)) tr_size = 4`) | 12/12 | 12/12 | 0/12 (architecture identical) | `dc_tr_size` | `tr_size` is wired to `wear_monitor.sv`, which only prints it in a log line; no frozen test compares it | **genuinely missed (untested interface)** | dstore T2 `tr_size` from byte enables (stores 1/2/4, loads 4), cycle 17-93 |

## Notes per mutant

* **dc_tr_size (L184).** The mutant swaps the two arms: stores report 4 and loads report the store width. Activation from cycle 1
  (`tr_size` differs in every run), propagation to `dc_tr_size` at the top level, zero architectural effect. The only consumer
  of the signal in the frozen files is the trace line in `tb/wear_monitor.sv`; `tests/*.py` never mention `tr_size`.
  This confirms the investigation request: it is a transfer-size interface bug the old suite cannot see. A transfer-size checker (T2 in
  `tb/spec_dstore_checker.sv`) is implemented and fails the mutant in 9/12 differential runs
  (the 3 `halt_window` runs activate the signal but issue no D$ transaction, so no `tr_valid` cycle exposes the wrong size: activated, not observed); the legal-run suite is 66/66 with no false positive.
* **L159** needs a dirty victim: it activates in 6 of 12 runs (`store_a`/`store_b` x 3 memory configurations) and
  not in the HALT-only programs.
* **L94 evidence of equivalence**: activation 12/12, propagation to the memory read-data pins 12/12, but over all 12 runs the number of
  timestamps where `dc_mem_rdata` differs while `dc_mem_done` is high and the request is a read is 0. Architectural and trace
  fingerprints are identical. The mutation only changes a don't-care (the documented rule "a read returns the line in `rdata` in that cycle").
  Limitation: the experiment covers the 12 stimulus runs, not all inputs; the argument that the value is a don't-care is the interface documentation.
* **Extended-suite verdicts** (`evidence/ext_fresh_*`): L93, L73, L80, L184 CONFIRMED_FAILURE by an assertion; L159
  CONFIRMED_FAILURE by the P1 assertion (before the host timeout); L94 SURVIVOR.
