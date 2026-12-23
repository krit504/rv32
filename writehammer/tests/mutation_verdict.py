"""mutation_verdict.py: fail-closed classification of a child test's result (verification_extension, CHG-021).

Why: the original runners treated "child exited nonzero" as CAUGHT (run_mutants.py, guard_mutants.py,
arch_mutant_check.py). A compile error, a SIGKILL, an empty log, a Python exception caught inside the child and
printed as a FAIL line, or a hung simulator all became "detections". This module only returns CONFIRMED_FAIL
when the child exited with the designed failure status AND printed its designed summary AND the summary
disagrees with success AND a mismatch line that is not an infrastructure exception exists. It only returns PASS
on exit 0 AND a summary with the contract's exact count AND no FAIL line. Everything else is a distinct,
named, unresolved outcome. Unknown never maps to a detection.

Usage:  from mutation_verdict import Contract, run_child, classify_child, CONTRACTS
"""
import dataclasses
import os
import re
import signal
import subprocess
import time

# child-level outcomes
PASS = "PASS"                          # positive pass evidence
CONFIRMED_FAIL = "CONFIRMED_FAIL"      # designed failure exit + summary + real mismatch line
SIM_TIMEOUT = "SIM_TIMEOUT"            # the child reports a simulated-cycle timeout (noncompletion, not a mismatch)
HOST_TIMEOUT = "HOST_TIMEOUT"          # the host wall-clock limit killed the child
SIGNALED = "SIGNALED"                  # child died on a signal
COMPILE_ERROR = "COMPILE_ERROR"        # compile / elaboration failure
INFRA_ERROR = "INFRA_ERROR"            # Python exception, exception text in a FAIL line, unexpected exit status
MALFORMED = "MALFORMED"                # empty output, missing/contradictory summary, wrong count
UNKNOWN = "UNKNOWN"

UNRESOLVED = {SIM_TIMEOUT, HOST_TIMEOUT, SIGNALED, COMPILE_ERROR, INFRA_ERROR, MALFORMED, UNKNOWN}

COMPILE_RE = re.compile(r"%Error|: error:|syntax error|Unknown module type|Unable to bind|elaboration failed|"
                        r"\d+ error\(s\) during elaboration|make: \*\*\*|undefined reference|No such file or directory: .*\.sv")
EXC_RE = re.compile(r"Traceback \(most recent call last\)|CalledProcessError|RuntimeError|AssertionError|"
                    r"KeyError|IndexError|FileNotFoundError|testbench did not complete|did not complete|"
                    r"Exception\(|Error\('|Errno|OSError|no PERF line|missing dump")
SIMTO_RE = re.compile(r"TIMEOUT|timed out|timeout=True|did not halt|no HALT|seed \d+ timeout")   # case-sensitive: "timeout=False" is a value, not a timeout


@dataclasses.dataclass
class Contract:
    name: str
    summary_re: str            # must match once as the child's summary line; groups: passed, total (or pass, fail)
    total: int                 # exact expected total (guards "wrong expected count")
    fail_rc: int = 1           # the child's designed failure status
    kind: str = "passed_total"  # "passed_total" -> (passed,total) ; "pass_fail" -> (pass,fail)


_PT = r"^\[(?P<tag>[^\]\n]+)\] (?P<p>\d+)/(?P<t>\d+) passed"
_NH = r"^\[(?P<tag>nohazard[^\]\n]*)\] (?P<p>\d+) PASS, (?P<f>\d+) FAIL"

# totals measured on the unmutated baseline (docs/verification_extension/evidence/baseline_children.txt)
CONTRACTS = {
    "cache_integration": Contract("cache_integration", _PT, 36),
    "mem_model": Contract("mem_model", _PT, 18),
    "random": Contract("random", r"^\[random[^\]\n]*\] (?P<p>\d+)/(?P<t>\d+) passed", 60),
    "stall_injection": Contract("stall_injection", _PT, 7),
    "perf": Contract("perf", _PT, 21),
    "subword_c0": Contract("subword_c0", _PT, 11),
    "subword_c1_l2": Contract("subword_c1_l2", _PT, 11),
    "toolchain": Contract("toolchain", _PT, 10),
    "nohazard_c0": Contract("nohazard_c0", _NH, 21, kind="pass_fail"),
    "nohazard_c1_l2": Contract("nohazard_c1_l2", _NH, 21, kind="pass_fail"),
    "hazard_fwd": Contract("hazard_fwd", _PT, 25),
    "hazard_nofwd": Contract("hazard_nofwd", _PT, 25),
    "hazard_c1_l2": Contract("hazard_c1_l2", _PT, 25),
    "dcache_quick": Contract("dcache_quick", _PT, 6),
    "write_guard": Contract("write_guard", _PT, 62),
    "guard_mini": Contract("guard_mini", r"^\[guard_integration\][^\n]*", 0, kind="guard_mini"),
}


def arch_contract(test):
    return Contract(f"arch:{test}", _PT, 1)


def run_child(cmd, env, cwd, timeout, out_path=None):
    """Run cmd in its own process group; kill the group on host timeout. Returns a result dict."""
    t0 = time.time()
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True)
    timed_out = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = p.communicate()
    res = {"rc": p.returncode, "stdout": out or "", "stderr": err or "", "timed_out": timed_out,
           "duration_s": round(time.time() - t0, 2), "cmd": cmd}
    if out_path:
        with open(out_path, "w") as f:
            f.write(f"# cmd: {cmd}\n# rc: {p.returncode} timed_out: {timed_out}\n--- stdout ---\n{res['stdout']}\n--- stderr ---\n{res['stderr']}\n")
    return res


def fail_lines(out):
    return [ln for ln in out.splitlines() if re.match(r"FAIL(?!S\b)", ln) or "<-" in ln or ln.startswith("BAD")]


def classify_child(res, contract):
    """Return (outcome, evidence dict). Pure function of the captured result and the contract."""
    out, err, rc = res["stdout"], res["stderr"], res["rc"]
    ev = {"rc": rc, "duration_s": res.get("duration_s")}
    if res["timed_out"]:
        return HOST_TIMEOUT, ev
    if rc is None or rc < 0:
        ev["signal"] = -rc if rc else None
        return SIGNALED, ev
    both = out + "\n" + err
    if "Traceback (most recent call last)" in err:
        ev["detail"] = [ln for ln in err.strip().splitlines() if ln.strip()][-1][:200]
        return (COMPILE_ERROR if COMPILE_RE.search(both) else INFRA_ERROR), ev
    if COMPILE_RE.search(both) and rc != 0:
        ev["detail"] = next(ln for ln in both.splitlines() if COMPILE_RE.search(ln))[:200]
        return COMPILE_ERROR, ev
    if not out.strip():
        return MALFORMED, {**ev, "detail": "empty stdout"}
    fl = fail_lines(out)
    if contract.kind == "guard_mini":
        return _classify_guard_mini(res, ev, fl)
    m = re.search(contract.summary_re, out, re.M)
    if not m:
        if rc != 0 and fl:
            ev["detail"] = "FAIL line(s) but no summary line"
            ev["first_fail_line"] = fl[0][:200]
        else:
            ev["detail"] = "summary line missing"
        return MALFORMED, ev
    if contract.kind == "pass_fail":
        passed, failed = int(m.group("p")), int(m.group("f"))
        total = passed + failed
        success = failed == 0
    else:
        passed, total = int(m.group("p")), int(m.group("t"))
        success = passed == total
    ev.update(summary=m.group(0)[:120], passed=passed, total=total)
    if total != contract.total:
        ev["detail"] = f"summary total {total} != expected {contract.total}"
        return MALFORMED, ev
    if success:
        if rc != 0:
            ev["detail"] = f"summary says all pass but exit status {rc}"
            return MALFORMED, ev
        if fl:
            ev["detail"] = "summary says all pass but FAIL lines exist"
            ev["first_fail_line"] = fl[0][:200]
            return MALFORMED, ev
        return PASS, ev
    # summary says failure
    if rc != contract.fail_rc:
        ev["detail"] = f"summary reports failure but exit status {rc} (designed: {contract.fail_rc})"
        return (INFRA_ERROR if rc not in (0, contract.fail_rc) else MALFORMED), ev
    if not fl and contract.kind != "pass_fail":
        ev["detail"] = "failing summary without any FAIL/mismatch line"
        return MALFORMED, ev
    first = fl[0] if fl else summary_first_fail(out)
    ev["first_mismatch"] = first[:300]
    ev.update(parse_values(first))
    if EXC_RE.search(first):
        ev["detail"] = "the FAIL line is an infrastructure exception, not a result mismatch"
        return (COMPILE_ERROR if COMPILE_RE.search(first) else INFRA_ERROR), ev
    if SIMTO_RE.search(first):
        ev["detail"] = "simulated-cycle timeout (noncompletion), not a value mismatch"
        return SIM_TIMEOUT, ev
    return CONFIRMED_FAIL, ev


def summary_first_fail(out):
    for ln in out.splitlines():
        if re.search(r"\bFAIL\b", ln) and not ln.startswith("["):
            return ln
    return ""


def _classify_guard_mini(res, ev, fl):
    out, rc = res["stdout"], res["rc"]
    if "run `make attacks` first" in out or "no attack images" in out:
        return INFRA_ERROR, {**ev, "detail": "attack images missing"}
    m = re.search(r"^\[guard_integration\][^\n]*", out, re.M)
    if not m:
        return MALFORMED, {**ev, "detail": "guard_integration summary line missing"}
    ev["summary"] = m.group(0)[:160]
    if rc == 0:
        if fl or re.search(r"[1-9]\d* (fail|mismatch)", m.group(0), re.I):
            return MALFORMED, {**ev, "detail": "exit 0 but failure text present"}
        if not re.search(r"\bPASS\b", out):
            return MALFORMED, {**ev, "detail": "exit 0 without any PASS line"}
        return PASS, ev
    if rc != 1:
        return INFRA_ERROR, {**ev, "detail": f"unexpected exit status {rc}"}
    if not fl:
        return MALFORMED, {**ev, "detail": "exit 1 without FAIL line"}
    ev["first_mismatch"] = fl[0][:300]
    ev.update(parse_values(fl[0]))
    if EXC_RE.search(fl[0]):
        return INFRA_ERROR, {**ev, "detail": "exception text in FAIL line"}
    if SIMTO_RE.search(fl[0]):
        return SIM_TIMEOUT, {**ev, "detail": "simulated timeout"}
    return CONFIRMED_FAIL, ev


def parse_values(line):
    """Best-effort expected/actual extraction from a FAIL line (raw line is always kept)."""
    d = {}
    m = re.search(r"x(\d+)\s*=\s*([0-9a-fxzA-FXZ]+)\s*\(expected\s*([0-9a-fxzA-FXZ]+)\)", line)
    if m:
        d.update(reg=f"x{m.group(1)}", actual=m.group(2), expected=m.group(3))
    m = re.search(r"cycle (\d+): RTL (\([^)]*\)) model (\([^)]*\))", line)
    if m:
        d.update(cycle=int(m.group(1)), actual=m.group(2), expected=m.group(3))
    m = re.search(r"expected\s+([0-9a-fA-Fx]+).*?(?:got|actual)\s+([0-9a-fA-Fx]+)", line)
    if m and "expected" not in d:
        d.update(expected=m.group(1), actual=m.group(2))
    return d


def mutant_verdict(child_outcomes, equivalent_argued=False):
    """child_outcomes: ordered list of child-level outcomes until the first non-PASS (inclusive).
    Returns the mutant-level verdict."""
    if not child_outcomes:
        return UNKNOWN
    last = child_outcomes[-1]
    if last == PASS:
        return "SURVIVOR_EQUIV_ARGUED" if equivalent_argued else "SURVIVOR"
    if last == CONFIRMED_FAIL:
        return "CONFIRMED_FAILURE"
    return {SIM_TIMEOUT: "DETECTED_BY_SIM_TIMEOUT_ONLY", HOST_TIMEOUT: "HOST_TIMEOUT", SIGNALED: "INFRA_SIGNALED",
            COMPILE_ERROR: "COMPILE_OR_ELAB_FAILURE", INFRA_ERROR: "INFRA_FAILURE", MALFORMED: "MALFORMED_RESULT"}.get(last, "UNKNOWN")


def accepted_detection(verdict):
    """Only a confirmed functional failure counts as a detection. Timeout-only detections stay separate."""
    return verdict == "CONFIRMED_FAILURE"
