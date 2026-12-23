"""guard_mutants.py: mutation tests of rtl/write_guard.sv (spec T5.7).

Usage:   python3 tests/guard_mutants.py [--bypass-only]
Each mutant patches a copy of rtl/ and runs tests/write_guard_test.py against it; a mutant is CAUGHT if that
test fails. Exit 0 only if every patch applies exactly once and every mutant is caught. (Separate from
tests/run_mutants.py, whose suite is locked: this file only adds mutants, spec 0A.A.)
"""
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from paths import ROOT, RTL, TB, work_dir
import mutation_verdict as V

GUARD = "write_guard.sv"
# invariant-breaking mutants of the bypass path (spec 0A.D, T5.10): must be caught by the T5.8 check
# (tests/guard_integration.py --mini), not by the guard unit test.
BYPASS_MUTANTS = [
    ("X1_bypass_drops_the_store", "dcache.sv", "mem_valid = 1'b1; mem_we = 1'b1;\n                mem_wdata[32 * wsel +: 32] = wdata;",
     "mem_valid = 1'b1; mem_we = 1'b0;\n                mem_wdata[32 * wsel +: 32] = wdata;"),
    ("X2_bypass_writes_wrong_data", "dcache.sv", "mem_wdata[32 * wsel +: 32] = wdata;", "mem_wdata[32 * wsel +: 32] = ~wdata;"),
]
MUTANTS = [
    ("G1_cnt_no_midwindow_compare", "if (!freeze && 32'(cnt_n) > 32'(THRESHOLD)) hot[i] <= 1'b1;", "if (1'b0) hot[i] <= 1'b1;"),
    ("G2_cnt_no_window_set", "if (32'(cnt_n) > 32'(THRESHOLD))      hot[i] <= 1'b1;\n                    else if", "if (1'b0)      hot[i] <= 1'b1;\n                    else if"),
    ("G3_cnt_threshold_ge", "if (!freeze && 32'(cnt_n) > 32'(THRESHOLD)) hot[i] <= 1'b1;", "if (!freeze && 32'(cnt_n) >= 32'(THRESHOLD)) hot[i] <= 1'b1;"),
    ("G4_cnt_window_reset_broken", "                    cnt[i] <= '0;\n                    if (32'(cnt_n) > 32'(THRESHOLD))", "                    cnt[i] <= cnt_n;\n                    if (32'(cnt_n) > 32'(THRESHOLD))"),
    ("G5_d3_window_reset_broken", "                cnt <= '0;\n                if (32'(cnt_n) > 32'(THRESHOLD))", "                cnt <= cnt_n;\n                if (32'(cnt_n) > 32'(THRESHOLD))"),
    ("G6_stuck_restricted", "assign restricted   = any_hot;", "assign restricted   = 1'b1;"),
    ("G7_stuck_released_bypass", "assign bypass_store = store_valid && hot_store;", "assign bypass_store = 1'b0;"),
    ("G8_inverted_bypass", "assign bypass_store = store_valid && hot_store;", "assign bypass_store = store_valid && !hot_store;"),
    ("G9_wrong_hash_index_source", "bucket({{(16-IDXW){1'b0}}, store_line[IDXW-1:0]})", "bucket({{(16-IDXW){1'b0}}, line_idx[IDXW-1:0]})"),
    ("G10_no_hysteresis", "else if (32'(cnt_n) < 32'(HALF))      hot[i] <= 1'b0;", "else if (32'(cnt_n) < 32'(THRESHOLD))      hot[i] <= 1'b0;"),
    ("G11_d3_static_releases", "else if (MODE == 1 && 32'(cnt_n) < 32'(HALF))", "else if (32'(cnt_n) < 32'(HALF))"),
    ("G12_no_saturation", "(inc && cnt[i] != SATMAX) ?", "(inc) ?"),
    ("G13_decision_changes_while_busy", "if (!freeze && 32'(cnt_n) > 32'(THRESHOLD)) hot[i] <= 1'b1;", "if (32'(cnt_n) > 32'(THRESHOLD)) hot[i] <= 1'b1;"),
    ("G14_placebo_rate_ignored", "(32'(x3[15:0]) < 32'(PLACEBO_RATE))", "(32'(x3[15:0]) < 32'd32768)"),
    ("G15_hash_not_odd_multiply", "p = 8'(16'(f) * 16'd167);", "p = 8'(16'(f) * 16'd166);"),
    ("G16_d3_counts_array_writes", "wire [W-1:0]  cnt_n = (store_done && cnt != SATMAX)", "wire [W-1:0]  cnt_n = (array_write_valid && cnt != SATMAX)"),
    ("G17_window_ignores_freeze", "assign win_proc = (wtimer >= 32'(WINDOW_CYCLES - 1)) && !freeze;", "assign win_proc = (wtimer >= 32'(WINDOW_CYCLES - 1));"),
]


def run(m):
    """Fail-closed (CHG-022): CAUGHT only for a CONFIRMED_FAIL child verdict; a compile error, exception text in a
    FAIL line, signal, host timeout, malformed or empty output is reported as its own unresolved outcome."""
    if m[0] == "CONTROL_unmutated":
        name, fname, old, new, test = m[0], None, None, None, ["tests/write_guard_test.py"]
        contract = V.CONTRACTS["write_guard"]
    elif len(m) == 4:
        name, fname, old, new = m
        test = ["tests/guard_integration.py", "--mini", "--csv", "/dev/null"]
        contract = V.CONTRACTS["guard_mini"]
    else:
        name, old, new = m
        fname, test = GUARD, ["tests/write_guard_test.py"]
        contract = V.CONTRACTS["write_guard"]
    d = work_dir(f"guard_mutants/{name}")
    shutil.rmtree(os.path.join(d, "rtl"), ignore_errors=True)
    shutil.copytree(RTL, os.path.join(d, "rtl"))
    if fname:
        p = os.path.join(d, "rtl", fname)
        s = open(p).read()
        if s.count(old) != 1:
            return name, "PATCH-ERROR", f"patch text found {s.count(old)} times"
        if s.replace(old, new) == s:
            return name, "PATCH-ERROR", "patch does not change the source"
        open(p, "w").write(s.replace(old, new))
    env = dict(os.environ, RTL_DIR=os.path.join(d, "rtl"), WORK_ROOT=os.path.join(d, "work"))
    if len(m) == 4:
        # CHG-026: the bypass-invariant mutants are first run against the independent transaction-level checker
        # (tests/spec_checks.py legal STORE runs, tb/spec_dstore_checker.sv): a dropped or corrupted bypassed store is
        # reported at the memory transaction with a specific obligation id instead of through a program hang (KI-022).
        env1 = dict(env, SPEC_ONLY="legal STORE")
        res1 = V.run_child([sys.executable, os.path.join(ROOT, "tests", "spec_checks.py")], env1, ROOT,
                           int(os.environ.get("GUARD_TIMEOUT", "3600")), os.path.join(d, "child_spec.log"))
        o1, ev1 = V.classify_child(res1, V.Contract("spec_store", V._PT, 16))
        if o1 == V.CONFIRMED_FAIL:
            return name, "CAUGHT", ("spec_dstore_checker: " + (ev1.get("first_mismatch") or ""))[:140]
    res = V.run_child([sys.executable, os.path.join(ROOT, test[0]), *test[1:]], env, ROOT,
                      int(os.environ.get("GUARD_TIMEOUT", "3600")), os.path.join(d, "child.log"))
    outcome, ev = V.classify_child(res, contract)
    info = ev.get("first_mismatch") or ev.get("detail") or ""
    if name == "CONTROL_unmutated":
        return name, ("SURVIVED" if outcome == V.PASS else outcome), info
    if outcome == V.PASS:
        return name, "SURVIVED", ""
    if outcome == V.CONFIRMED_FAIL:
        return name, "CAUGHT", info[:110]
    return name, outcome, info[:110]


if __name__ == "__main__":
    muts = BYPASS_MUTANTS if "--bypass-only" in sys.argv else MUTANTS + BYPASS_MUTANTS
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    if only:
        muts = [m for m in muts if m[0] in only]
    elif "--bypass-only" not in sys.argv:
        muts = [("CONTROL_unmutated",)] + muts
    with ThreadPoolExecutor(max_workers=int(os.environ.get("GUARD_WORKERS", "1"))) as ex:
        res = list(ex.map(run, muts))
    bad = 0
    for name, st, why in res:
        good = (st == "SURVIVED") if name == "CONTROL_unmutated" else (st == "CAUGHT")
        print(f"{st:11s} {name}  {why}")
        bad += not good
    n_mut = [r for r in res if r[0] != "CONTROL_unmutated"]
    print(f"[guard_mutants] {sum(r[1] == 'CAUGHT' for r in n_mut)}/{len(n_mut)} caught"
          + ("" if not bad else f"; {bad} unresolved or wrong outcome (not counted as caught)"))
    sys.exit(1 if bad else 0)
