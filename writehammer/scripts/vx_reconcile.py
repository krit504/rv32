#!/usr/bin/env python3
"""vx_reconcile.py MAIN_RESULTS_DIR EXHAUSTIVE_DIR OUT.md : per-entry table of the 52 historical mutants (+C6X, control).
Timeout-only entries from the main run are replaced by their exhaustive rerun; an entry counts CONFIRMED only if some test gave a
CONFIRMED_FAIL whose mismatch line is not a timeout (lines containing 'timeout' are reclassified SIM_TIMEOUT here too)."""
import json, os, sys, re
main = {r["id"]: r for r in json.load(open(os.path.join(sys.argv[1], "results.json")))}
ex = {}
for f in os.listdir(sys.argv[2]):
    if f.endswith(".json") and f != "results.json": r = json.load(open(os.path.join(sys.argv[2], f))); ex[r["id"]] = r
isto = lambda t: re.search(r"timeout|timed out|TIMEOUT", str(t["evidence"].get("first_mismatch", ""))) and "timeout=False" not in str(t["evidence"].get("first_mismatch", ""))
rows, cnt = [], {}
for n, r in main.items():
    src = ex.get(n, r)
    fails = [t for t in src["tests"] if t["outcome"] == "CONFIRMED_FAIL" and not isto(t)]
    tos = [t for t in src["tests"] if t["outcome"] == "SIM_TIMEOUT" or (t["outcome"] == "CONFIRMED_FAIL" and isto(t))]
    other = [t for t in src["tests"] if t["outcome"] not in ("PASS", "CONFIRMED_FAIL", "SIM_TIMEOUT")]
    if r["verdict"] in ("SURVIVOR", "SURVIVOR_EQUIV_ARGUED"): v = r["verdict"]
    elif fails: v = "CONFIRMED_FAILURE" + ("+timeouts" if tos else "")
    elif tos: v = "TIMEOUT_ONLY"
    else: v = r["verdict"]
    cnt[v] = cnt.get(v, 0) + 1
    first = fails[0] if fails else (tos[0] if tos else (src["tests"][-1] if src["tests"] else {}))
    rows.append(f"| {n} | {r['list']} | {','.join(r['affected_files'])} | {v} | {first.get('test','')} | {str(first.get('evidence',{}).get('first_mismatch',''))[:90].replace('|','/')} | {'; '.join(t['test']+':'+t['outcome'] for t in other)} |")
open(sys.argv[3], "w").write("# Reconciliation of the 52 historical mutants (+CONTROL, C6X, C6X_control)\n\n| id | list | file | verdict | first confirming/timeout test | first mismatch | other unresolved child outcomes |\n|---|---|---|---|---|---|---|\n" + "\n".join(rows) + f"\n\nCounts: {json.dumps(cnt)}\n")
print(cnt)
