#!/usr/bin/env python3
"""vx_audit_results.py: executed-results audit of a run_mutants_strict.py output directory (does not replace scripts/audit.py).
Usage: python3 scripts/vx_audit_results.py DIR      (DIR holds results.json)
Fails unless: 52 base entries + CONTROL_unmutated + C6X + C6X_control are present once each; every job executed >=1 child with a
recorded exit status and log file; every non-equivalent job has a verdict; CONTROL and C6X_control ran ALL 14 suite tests to PASS;
nothing is UNKNOWN/INVALID/INFRA/MALFORMED/HOST_TIMEOUT; each CONFIRMED_FAILURE carries a first_mismatch line and an artifact
shown to be built from the mutated copy; timeout-only detections are listed separately (not counted as confirmed). Floors only.
"""
import json, os, sys
R = json.load(open(os.path.join(sys.argv[1], "results.json")))
ids = [r["id"] for r in R]
bad = []
def chk(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok: bad.append(msg)
chk(len(ids) == len(set(ids)) == 55, f"55 unique jobs (got {len(ids)})")
base = [r for r in R if r["list"] not in ("control", "c6x", "c6x_control")]
chk(len(base) == 52, f"52 base entries (got {len(base)})")
for r in R:
    chk(r["tests"] and all(t["evidence"].get("rc") is not None and os.path.exists(t["log"]) for t in r["tests"]), f"{r['id']}: children executed with exit status + log")
for n in ("CONTROL_unmutated", "C6X_control_decoder_sw01_with_gate"):
    r = next(x for x in R if x["id"] == n)
    chk(len(r["tests"]) == 14 and all(t["outcome"] == "PASS" for t in r["tests"]), f"{n}: all 14 tests PASS with positive evidence")
unres = [r["id"] for r in R if r["verdict"] in ("UNKNOWN", "INVALID_PATCH", "COMPILE_OR_ELAB_FAILURE", "INFRA_FAILURE", "INFRA_SIGNALED", "HOST_TIMEOUT", "MALFORMED_RESULT")]
chk(not unres, f"no unresolved verdicts {unres}")
for r in R:
    if r["verdict"] == "CONFIRMED_FAILURE":
        chk(bool(r["tests"][-1]["evidence"].get("first_mismatch")) and r["artifact_reached_run"], f"{r['id']}: mismatch line + artifact from mutated copy")
to = [r["id"] for r in R if r["verdict"] == "DETECTED_BY_SIM_TIMEOUT_ONLY"]
print("timeout-only detections (kept separate):", to)
print(f"[vx_audit_results] {'OK' if not bad else 'FAIL'} ({len(bad)} failing checks)")
sys.exit(1 if bad else 0)
