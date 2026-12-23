"""classifier_selftest.py: the fail-closed classifier must reject every false-detection pattern the legacy
classifiers accepted, and must still accept genuine failures, genuine survivors and a correct control.

Usage: python3 tests/classifier_selftest.py     (exit 0 only if every case behaves as stated; ~15 s)
Each case runs a tiny fake child through run_child()/classify_child(), and (where stated) shows that the LEGACY rule
(run_mutants.py / guard_mutants.py / arch_mutant_check.py: "nonzero exit => CAUGHT") would have accepted it.
"""
import os
import sys
import tempfile
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutation_verdict as V
import run_mutants_strict as S
from paths import ROOT

C = V.CONTRACTS["cache_integration"]          # 36 cases, "[tag] n/36 passed", exit 1 on failure
tmp = tempfile.mkdtemp(prefix="clfself_")
results = []


def legacy_run_mutants(rc, out, err):
    """run_mutants.py (original): any nonzero exit is CAUGHT unless Traceback / (Error and no FAIL in stdout)."""
    if rc == 0:
        return "SURVIVED"
    if "Traceback" in err or ("Error" in err and "FAIL" not in out):
        return "ERROR"
    return "CAUGHT"


def legacy_guard(rc):
    return "SURVIVED" if rc == 0 else "CAUGHT"


def child(name, body, timeout=20, contract=C, prep=None):
    d = os.path.join(tmp, name); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "child.py"); open(p, "w").write(textwrap.dedent(body))
    if prep: prep(d)
    res = V.run_child([sys.executable, p], dict(os.environ), d, timeout)
    return res, V.classify_child(res, contract)


def check(name, got, want, legacy=None, legacy_wrongly=None, res=None):
    ok = got == want
    note = ""
    if legacy is not None:
        lg = legacy(res)
        note = f" | legacy says {lg}" + (" (the old weakness)" if lg == legacy_wrongly else "")
        ok = ok and lg == legacy_wrongly      # the case must also demonstrate the old weakness
    results.append(ok)
    print(f"{'ok ' if ok else 'BAD'} {name:46s} new={got:14s} want={want}{note}")


L = lambda r: legacy_run_mutants(r["rc"], r["stdout"], r["stderr"])
G = lambda r: legacy_guard(r["rc"])
SUMMARY_PASS = "print('[cache_integration] 36/36 passed'); print('FAILS 0')"

# 1 broken compile (iverilog syntax error, exit status propagated, no Python traceback)
res, (o, ev) = child("broken_compile", """
    import subprocess, sys, tempfile, os
    f = os.path.join(tempfile.mkdtemp(), 'bad.sv'); open(f, 'w').write('module m(; endmodule\\n')
    r = subprocess.run(['iverilog', '-g2012', '-o', os.devnull, f]); sys.exit(r.returncode)
""")
check("broken compile", o, V.COMPILE_ERROR, L, "CAUGHT", res)
# 2 non-applying patch
d = os.path.join(tmp, "patchdir"); os.makedirs(d); open(os.path.join(d, "a.sv"), "w").write("module a; endmodule\n")
recs, err = S.apply(d, [("a.sv", "text that is not there", "x")])
results.append(err is not None and "found 0 times" in err); print(f"{'ok ' if results[-1] else 'BAD'} non-applying patch -> INVALID_PATCH            err={err}")
recs, err = S.apply(d, [("a.sv", "module a", "module a")])
results.append(err is not None and "does not change" in err); print(f"{'ok ' if results[-1] else 'BAD'} no-op patch -> INVALID_PATCH                err={err}")
# 3 python exception
res, (o, ev) = child("py_exception", "raise ValueError('boom')\n")
check("python exception", o, V.INFRA_ERROR, G, "CAUGHT", res)
# 4 subprocess killed by signal
res, (o, ev) = child("sigkill", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)\n")
check("killed by signal", o, V.SIGNALED, G, "CAUGHT", res)
# 5 host timeout
res, (o, ev) = child("host_timeout", "import time; time.sleep(30)\n", timeout=1)
check("host timeout", o, V.HOST_TIMEOUT, None, None, res)
# 6 stale PASS log from an earlier run while this run produced nothing
res, (o, ev) = child("stale_pass", "import sys; sys.exit(1)\n",
                     prep=lambda d: open(os.path.join(d, "old.log"), "w").write("[cache_integration] 36/36 passed\nFAILS 0\n"))
check("stale PASS log, child silent", o, V.MALFORMED, L, "CAUGHT", res)
res, (o, ev) = child("stale_pass0", "import sys; sys.exit(0)\n",
                     prep=lambda d: open(os.path.join(d, "old.log"), "w").write("[cache_integration] 36/36 passed\nFAILS 0\n"))
check("stale PASS log, child exit 0 silent", o, V.MALFORMED, L, "SURVIVED", res)
# 7 empty output
res, (o, ev) = child("empty", "import sys; sys.exit(1)\n")
check("empty output, exit 1", o, V.MALFORMED, L, "CAUGHT", res)
# 8 wrong expected count
res, (o, ev) = child("wrong_count", "print('[cache_integration] 5/5 passed'); print('FAILS 0')\n")
check("wrong expected count (5/5, expect 36)", o, V.MALFORMED, None, None, res)
# 9 simulator prints failure but exits zero
res, (o, ev) = child("print_fail_exit0", "print('FAIL L=2 x: bad'); print('[cache_integration] 35/36 passed'); print('FAILS 1')\n")
check("prints failure, exits 0", o, V.MALFORMED, L, "SURVIVED", res)
res, (o, ev) = child("allpass_with_fail_line", "print('FAIL stray'); " + SUMMARY_PASS + "\n")
check("all-pass summary plus FAIL line", o, V.MALFORMED, None, None, res)
# 10 valid behavioural mismatch
res, (o, ev) = child("valid_mismatch", "import sys; print('FAIL L=2 lw_hit: x17 = 00000000 (expected 0000000f)'); print('[cache_integration] 35/36 passed'); print('FAILS 1'); sys.exit(1)\n")
check("valid mismatch (expected/actual parsed)", o, V.CONFIRMED_FAIL, None, None, res)
results.append(ev.get("expected") == "0000000f" and ev.get("actual") == "00000000"); print(f"{'ok ' if results[-1] else 'BAD'} first mismatch values parsed: expected={ev.get('expected')} actual={ev.get('actual')}")
# 11 simulated timeout stays separate; exception printed as FAIL line is infrastructure
res, (o, ev) = child("sim_timeout", "import sys; print('FAIL L=2 prog: TIMEOUT after 100000 cycles'); print('[cache_integration] 35/36 passed'); sys.exit(1)\n")
check("simulated-cycle timeout kept separate", o, V.SIM_TIMEOUT, None, None, res)
res, (o, ev) = child("exc_in_fail_line", "import sys; print(\"FAIL d: RuntimeError('testbench did not complete (0/10 rows)')\"); print('[cache_integration] 35/36 passed'); sys.exit(1)\n")
check("exception text in a FAIL line", o, V.INFRA_ERROR, G, "CAUGHT", res)
res, (o, ev) = child("timeout_false", "import sys; print('FAIL caches=0 lat=2: halt=13 timeout=False expected 18'); print('[cache_integration] 35/36 passed'); sys.exit(1)\n")
check("'timeout=False' in a mismatch is not a timeout", o, V.CONFIRMED_FAIL, None, None, res)
res, (o, ev) = child("seed_timeout", "import sys; print('FAIL random programs 0/60  first: seed 1 timeout'); print('[cache_integration] 35/36 passed'); sys.exit(1)\n")
check("'seed N timeout' is a simulated timeout", o, V.SIM_TIMEOUT, None, None, res)
# 12 unexpected exit status with failing summary
res, (o, ev) = child("rc2", "import sys; print('FAIL a'); print('[cache_integration] 35/36 passed'); sys.exit(2)\n")
check("failing summary, unexpected exit 2", o, V.INFRA_ERROR, None, None, res)
# 13 correct pass
res, (o, ev) = child("good_pass", SUMMARY_PASS + "\n")
check("correct pass", o, V.PASS, None, None, res)
# 14 nohazard-style contract
res, (o, ev) = child("nohazard_none", "print('[nohazard CACHES=0 LAT=2] no result line')\n", contract=V.CONTRACTS["nohazard_c0"])
check("nohazard 'no result line'", o, V.MALFORMED, None, None, res)

# 15 outer runner: no unresolved verdict may be accepted as detection or survivor
for v in ["UNKNOWN", "INVALID_PATCH", "COMPILE_OR_ELAB_FAILURE", "INFRA_FAILURE", "INFRA_SIGNALED", "HOST_TIMEOUT",
          "DETECTED_BY_SIM_TIMEOUT_ONLY", "MALFORMED_RESULT"]:
    r = {"id": "H1_x", "verdict": v, "equivalence_argument": None}
    results.append(not S.expected_ok(r) and not V.accepted_detection(v))
    print(f"{'ok ' if results[-1] else 'BAD'} outer runner rejects {v}")
results.append(V.mutant_verdict([]) == "UNKNOWN" and V.mutant_verdict(["NOT_A_REAL_OUTCOME"]) == "UNKNOWN")
print(f"{'ok ' if results[-1] else 'BAD'} unknown outcome never falls through to a detection")

# 16 end-to-end on real RTL: correct control, genuine survivor, genuine detection (small suites, ~1 min)
if "--no-e2e" not in sys.argv:
    import subprocess, json
    def strict(only, tests):
        out = os.path.join(tmp, "e2e_" + only)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "run_mutants_strict.py"), "--only", only, "--tests", *tests,
                            "--out", out, "--workers", "1"], capture_output=True, text=True, cwd=ROOT,
                           env=dict(os.environ, WORK_ROOT=os.path.join(out, "w")))
        return json.load(open(os.path.join(out, "results.json")))[0]
    r = strict("CONTROL_unmutated", ["cache_integration", "mem_model"])
    results.append(r["verdict"] == "SURVIVOR" and r["artifact_reached_run"]); print(f"{'ok ' if results[-1] else 'BAD'} e2e correct control -> {r['verdict']}")
    r = strict("H3_no_load_use_stall", ["mem_model"])       # H3 is not reachable by mem_model: genuine survivor of this suite
    results.append(r["verdict"] == "SURVIVOR"); print(f"{'ok ' if results[-1] else 'BAD'} e2e genuine survivor (H3 vs mem_model only) -> {r['verdict']}")
    r = strict("C7_reversed_lane_order", ["cache_integration"])
    results.append(r["verdict"] == "CONFIRMED_FAILURE" and r["artifact_reached_run"] and r["tests"][-1]["evidence"].get("first_mismatch"))
    print(f"{'ok ' if results[-1] else 'BAD'} e2e genuine detection (C7 vs cache_integration) -> {r['verdict']}: {r['tests'][-1]['evidence'].get('first_mismatch', '')[:80]}")

bad = results.count(False)
print(f"[classifier_selftest] {'OK' if not bad else 'FAIL'}: {len(results) - bad}/{len(results)} checks")
sys.exit(1 if bad else 0)
