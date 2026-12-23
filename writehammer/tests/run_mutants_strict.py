"""run_mutants_strict.py: executed-results mutation run with fail-closed classification and per-mutant evidence.

Usage:  python3 tests/run_mutants_strict.py [--only NAME ...] [--workers 2] [--timeout 900]
                                           [--exhaustive] [--out DIR] [--list-only]
Reconciles the seven base lists (core, subword, perf, toolchain, mem, dcache, stall = 52 entries; C6 is argued
equivalent), the C6X experiment, its control, and an UNMUTATED control. For each job it records (JSON, one file per job
plus results.json): patch identity (exact-once, sha256 before/after), built-artifact identity and whether the
artifact was built from the mutated copy, every test run (command, env, seed info, exit status, duration, outcome,
first mismatch with expected/actual where parseable, link to the raw log), and the verdict.
Verdicts (see mutation_verdict.py): CONFIRMED_FAILURE, SURVIVOR, SURVIVOR_EQUIV_ARGUED, INVALID_PATCH,
COMPILE_OR_ELAB_FAILURE, INFRA_FAILURE, INFRA_SIGNALED, HOST_TIMEOUT, DETECTED_BY_SIM_TIMEOUT_ONLY, MALFORMED_RESULT,
UNKNOWN. Exit 0 only if: the unmutated control passes every test, C6X_control survives, and every non-equivalent
mutant (incl. C6X) is a CONFIRMED_FAILURE. Timeout-only detections and every unresolved outcome exit 1.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, RTL, TB
from mutation_verdict import (CONTRACTS, run_child, classify_child, mutant_verdict, PASS, accepted_detection)
from mutants.core_mutants import MUTANTS as CORE, DECODER_SW_01, EQUIVALENT
from mutants.subword_mutants import MUTANTS as SUBWORD
from mutants.perf_mutants import MUTANTS as PERF
from mutants.toolchain_mutants import MUTANTS as TOOLCHAIN
from mutants.mem_mutants import MUTANTS as MEM
from mutants.dcache_mutants import MUTANTS as DCACHE
from mutants.stall_mutants import MUTANTS as STALL

LISTS = [("core", CORE), ("subword", SUBWORD), ("perf", PERF), ("toolchain", TOOLCHAIN), ("mem", MEM),
         ("dcache", DCACHE), ("stall", STALL)]

# Same order and commands as run_mutants.py's SUITE (cheapest first).
SUITE = [
    ("cache_integration", ["tests/cache_integration.py"], {}),
    ("mem_model", ["tests/mem_model_test.py"], {}),
    ("random", ["tests/random_lockstep.py", "--n", "60"], {}),
    ("stall_injection", ["tests/stall_injection_test.py"], {"N": "60"}),
    ("perf", ["tests/perf_tests.py"], {}),
    ("subword_c0", ["tests/subword_tests.py"], {}),
    ("subword_c1_l2", ["tests/subword_tests.py"], {"CACHES": "1", "LAT": "2"}),
    ("toolchain", ["tests/toolchain_test.py"], {}),
    ("nohazard_c0", ["tests/nohazard_test.py"], {}),
    ("nohazard_c1_l2", ["tests/nohazard_test.py"], {"CACHES": "1", "LAT": "2"}),
    ("hazard_fwd", ["tests/hazard_tests.py", "--quiet"], {}),
    ("hazard_nofwd", ["tests/hazard_tests.py", "--nofwd", "--quiet"], {}),
    ("hazard_c1_l2", ["tests/hazard_tests.py", "--quiet"], {"CACHES": "1", "LAT": "2"}),
    ("dcache_quick", ["tests/dcache_test.py"], {"DCACHE_QUICK": "1"}),
]
EQUIV_ARGUMENT = ("C6: main_decoder drives ResultSrc=01 only for lw (RegWrite=1), so RegWriteM & (ResultSrcM==01) equals "
                  "(ResultSrcM==01) on every reachable state of THIS decoder. Backed by C6X (decoder changed so sw has "
                  "ResultSrc=01: must be caught) and C6X_control (same decoder change with the gate: must survive). "
                  "This is an argument plus an experiment, not a proof.")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha(open(p, "rb").read())


def apply(dst, patches):
    recs = []
    for f, old, new in patches:
        p = os.path.join(os.path.dirname(dst), f) if f.startswith("tb/") else os.path.join(dst, f)
        s = open(p).read()
        n = s.count(old)
        if n != 1:
            return recs, f"patch text found {n} times in {f}"
        t = s.replace(old, new)
        if t == s:
            return recs, f"patch does not change {f}"
        before = sha(s.encode())
        open(p, "w").write(t)
        recs.append({"file": f, "path": p, "old_snippet": old[:160], "new_snippet": new[:160],
                     "sha256_before": before, "sha256_after": sha(t.encode()), "occurrences": n})
    return recs, None


def artifacts(root, mutated_paths):
    out = []
    for dp, dn, fn in os.walk(root):
        for f in fn:
            if f.endswith(".vvp") or f.endswith(".d") or f.endswith(".dep") or f.endswith("__verFiles.dat"):
                p = os.path.join(dp, f)
                try:
                    b = open(p, "rb").read()
                except OSError:
                    continue
                out.append({"path": p, "sha256": sha(b), "size": len(b),
                            "mentions_mutated_source": any(mp.encode() in b for mp in mutated_paths)})
    return out


def seed_info(cmd, env):
    s = " ".join(cmd)
    m = re.search(r"--n (\d+)", s)
    return {"seeds": f"1..{m.group(1)}" if m else "test-internal fixed seeds", "env": {k: v for k, v in env.items()}}


def run_job(job, args, outdir, root_work):
    jp = os.path.join(outdir, f"{job['name']}.json")
    if os.path.exists(jp) and getattr(args, 'resume', False):
        return json.load(open(jp))
    rec = _run_job(job, args, outdir, root_work)
    json.dump(rec, open(jp, 'w'), indent=1)
    return rec


def _run_job(job, args, outdir, root_work):
    name, patches, equiv, lst = job["name"], job["patches"], job["equiv"], job["list"]
    base = os.path.join(root_work, name)
    shutil.rmtree(base, ignore_errors=True)
    rtl = os.path.join(base, "rtl")
    shutil.copytree(RTL, rtl)
    shutil.copytree(TB, os.path.join(base, "tb"))
    rec = {"id": name, "list": lst, "affected_files": [p[0] for p in patches], "equivalence_argument": None,
           "baseline_rtl_manifest_sha256": sha("".join(sorted(sha_file(os.path.join(RTL, f)) + f for f in os.listdir(RTL))).encode()),
           "tests": [], "started": time.strftime("%Y-%m-%d %H:%M:%S%z")}
    recs, err = apply(rtl, patches)
    rec["patches"] = recs
    if err:
        rec.update(verdict="INVALID_PATCH", detail=err)
        return rec
    env0 = dict(os.environ, RTL_DIR=rtl, TB_DIR=os.path.join(base, "tb"), WORK_ROOT=os.path.join(base, "work"), JOBS="2")
    mutated = [p["path"] for p in recs]
    outs = []
    logdir = os.path.join(outdir, "logs", name)
    os.makedirs(logdir, exist_ok=True)
    tests = SUITE if not args.tests else [t for t in SUITE if t[0] in args.tests]
    for tname, cmd, extra in tests:
        env = {**env0, **extra}
        res = run_child([sys.executable] + cmd, env, ROOT, args.timeout, os.path.join(logdir, f"{tname}.log"))
        outcome, ev = classify_child(res, CONTRACTS[tname])
        outs.append(outcome)
        rec["tests"].append({"test": tname, "cmd": cmd, "config": seed_info(cmd, extra), "outcome": outcome,
                             "evidence": ev, "log": os.path.join(logdir, f"{tname}.log")})
        # a simulated timeout is not a confirmed detection: keep looking for a real mismatch in the remaining tests
        if outcome not in (PASS, "SIM_TIMEOUT") and not args.exhaustive:
            break
    rec["artifacts"] = artifacts(os.path.join(base, "work"), mutated) if recs else artifacts(os.path.join(base, "work"), [rtl])
    rec["artifact_reached_run"] = bool(rec["artifacts"]) and (any(a["mentions_mutated_source"] for a in rec["artifacts"]) if recs else True)
    first_np = next((i for i, o in enumerate(outs) if o != PASS), None)
    first_cf = next((i for i, o in enumerate(outs) if o == "CONFIRMED_FAIL"), None)
    cut = first_cf if first_cf is not None else first_np
    seq = outs if cut is None else outs[:cut + 1]
    verdict = mutant_verdict(seq, equivalent_argued=equiv)
    rec["verdict"] = verdict
    if args.exhaustive:
        rec["all_outcomes"] = dict(zip([t["test"] for t in rec["tests"]], outs))
    if equiv:
        rec["equivalence_argument"] = EQUIV_ARGUMENT
    if recs and verdict == "CONFIRMED_FAILURE" and not rec["artifact_reached_run"]:
        rec["verdict"] = "UNKNOWN"
        rec["detail"] = "failure observed but no artifact is shown to be built from the mutated copy"
    rec["finished"] = time.strftime("%Y-%m-%d %H:%M:%S%z")
    return rec


def build_jobs():
    jobs = [{"name": "CONTROL_unmutated", "patches": [], "equiv": False, "list": "control"}]
    for ln, lst in LISTS:
        for m in lst:
            jobs.append({"name": m[0], "patches": [(m[1], m[2], m[3])], "equiv": m[0] in EQUIVALENT, "list": ln})
    c6 = next(m for m in CORE if m[0] == "C6_re_without_RegWriteM")
    jobs.append({"name": "C6X_decoder_sw01_no_gate", "patches": [DECODER_SW_01, (c6[1], c6[2], c6[3])], "equiv": False, "list": "c6x"})
    jobs.append({"name": "C6X_control_decoder_sw01_with_gate", "patches": [DECODER_SW_01], "equiv": False, "list": "c6x_control"})
    return jobs


def expected_ok(r):
    n, v = r["id"], r["verdict"]
    if n == "CONTROL_unmutated":
        return v == "SURVIVOR"          # unmutated run: all tests PASS with positive evidence
    if n.startswith("C6X_control"):
        return v == "SURVIVOR"
    if r.get("equivalence_argument"):
        return v == "SURVIVOR_EQUIV_ARGUED"
    return accepted_detection(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--tests", nargs="*", default=[])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--exhaustive", action="store_true")
    ap.add_argument("--resume", action="store_true", help="reuse per-job JSON already in --out (campaign restart)")
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.environ.get("WORK_ROOT", os.path.join(ROOT, "work")), "strict_mutants"))
    args = ap.parse_args()
    jobs = build_jobs()
    if args.only:
        jobs = [j for j in jobs if j["name"] in args.only]
    if args.list_only:
        for j in jobs:
            print(j["list"], j["name"])
        print(f"[strict_mutants] {len(jobs)} jobs (52 base entries + CONTROL_unmutated + C6X + C6X_control)")
        return 0
    os.makedirs(args.out, exist_ok=True)
    root_work = os.path.join(args.out, "jobs")
    os.makedirs(root_work, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        res = list(ex.map(lambda j: run_job(j, args, args.out, root_work), jobs))
    for r in res:
        json.dump(r, open(os.path.join(args.out, f"{r['id']}.json"), "w"), indent=1)
    json.dump(res, open(os.path.join(args.out, "results.json"), "w"), indent=1)
    ok = True
    counts = {}
    for r in res:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        t = r["tests"][-1] if r["tests"] else {}
        fm = t.get("evidence", {}).get("first_mismatch", t.get("evidence", {}).get("detail", ""))
        good = expected_ok(r)
        ok &= good
        print(f"{'ok ' if good else 'BAD'} {r['id']:40s} {r['verdict']:30s} {t.get('test', ''):16s} {str(fm)[:90]}")
    base = [r for r in res if r["list"] not in ("control", "c6x", "c6x_control")]
    print(f"[strict_mutants] base entries={len(base)}; verdict counts={counts}")
    print(f"[strict_mutants] {'OK' if ok else 'FAIL'}: control+C6X_control survive, 51 non-equivalent + C6X must be CONFIRMED_FAILURE")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
