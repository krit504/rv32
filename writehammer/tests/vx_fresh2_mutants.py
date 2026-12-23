"""vx_fresh2_mutants.py: the GENUINELY FRESH campaign (verification_extension closure, requirement 4).

Predeclared before any run (this file + its plan hash are written to the evidence dir before the first mutant executes):
  * Independence from the two earlier campaigns (original hand-written lists; vx_fresh_mutants dev/eval):
      - operators: none of REL ==/!=, LOG &&/||, BIT &/|, CONST 1'b0/1'b1, INC +1->+2, NEG if(c). New operators only:
        ADD_SUB ' + '->' - ', SUB_ADD ' - '->' + ', SHL_SHR '<<'->'>>', SHR_SHL '>>'->'<<', LT_LE ' < '->' <= ', LE_LT ' <= '->' < ' (comparison
        lines only, non-blocking assignment arrows excluded), GT_GE ' > '->' >= ', XOR_AND ' ^ '->' & ', TERN_SWAP 'c ? a : b'->'c ? b : a',
        BITSEL_FLIP '[N]' -> '[N+1]' on a single-bit select inside an assign or condition, CONST_PLUS multi-bit literal 'W'dK' -> 'W'd(K+1)'.
      - sites: any line whose text equals (or contains) the patched text of an earlier mutant is excluded, as is any line of an earlier
        fresh-plan site. Modules are NOT restricted: write_guard, cache_system, core_only, rv32_top_pipelined, dcache, icache, mem_model are in the pool.
      - selection: seeded (20261221) shuffle per module, round-robin over modules, N=40; exclusions and counts are printed and stored in plan.json.
  * legal controls: CONTROL_unmutated, and two comment-only and two whitespace-only edits (they must SURVIVE: any detection is a FALSE POSITIVE).
  * no tuning: the checkers/stimulus/criteria are frozen and hashed (scripts/vx_freeze.sh) before `gen`; the run reads no result to adapt anything.
Usage: python3 tests/vx_fresh2_mutants.py gen --out DIR | run --out DIR [--only IDS] [--limit N] [--tag T]
Run uses the extended suite (14 frozen tests, then spec_checks). A mutant caught by one of the 14 is 'caught by the original suite';
one caught only by spec_checks is 'caught only by the new checkers'; verdict classes are those of mutation_verdict (a host timeout is never a confirmed detection)."""
import argparse, hashlib, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, RTL

SEED = 20261221
NSEL = 40
OPS = [("ADD_SUB", " + ", " - "), ("SUB_ADD", " - ", " + "), ("SHL_SHR", " << ", " >> "), ("SHR_SHL", " >> ", " << "),
       ("LT_LE", " < ", " <= "), ("LE_LT", " <= ", " < "), ("GT_GE", " > ", " >= "), ("XOR_AND", " ^ ", " & ")]
NOT_CODE = re.compile(r"^\s*(//|/\*|\*|parameter|localparam|input|output|inout|\$|initial|`|module|endmodule|typedef|import|function|task|generate|endgenerate|for\b|genvar|logic|wire|reg|assert|assume)")
EXEC = re.compile(r"^\s*(assign\b|if\b|else\b|end else|case\b|[A-Za-z_][\w\.\[\]:\+\-\*\$ ]*\s*(<=|=)\s|.*\?.*:)")
TERN = re.compile(r"\?\s*([^:?;]+?)\s*:\s*([^:?;]+?)\s*;")
CONSTD = re.compile(r"(\d+)'d(\d+)")


def used_texts():
    import run_mutants_strict as S
    u = set()
    for _, lst in S.LISTS:
        for m in lst: u.add((m[1], m[2].strip()))
    for part in ("dev", "eval"):
        pf = os.environ.get("FRESH1_PLAN", os.path.join(ROOT, "docs", "verification_extension", "evidence", "fresh_plan.json"))
        for s in json.load(open(pf))[part]["selected"]: u.add((s["file"], s["old"].strip()))
    return u


def first_in_paren(code, a):
    """index of the first occurrence of `a` at parenthesis depth > 0 (a comparison, never a non-blocking assignment arrow), else -1"""
    d = 0; i = 0
    while i < len(code):
        if code[i] == "(": d += 1
        elif code[i] == ")": d -= 1
        elif d > 0 and code.startswith(a, i): return i
        i += 1
    return -1


def sites(fname, used):
    src = open(os.path.join(RTL, fname)).read(); lines = src.split("\n"); out = []; excl = 0
    for i, ln in enumerate(lines):
        code = ln.split("//")[0].rstrip()
        if not code.strip() or NOT_CODE.match(code) or not EXEC.match(code): continue
        old_txt = code.strip()
        if src.count(old_txt) != 1: continue
        if any(f == fname and (o in old_txt or old_txt in o) for f, o in used): excl += 1; continue
        cands = []
        for oid, a, b in OPS:
            if oid in ("LT_LE", "LE_LT", "GT_GE"):
                j = first_in_paren(code, a)
                if j >= 0: cands.append((oid, code[:j] + b + code[j + len(a):]))
            elif a in code:
                cands.append((oid, code.replace(a, b, 1)))
        m = TERN.search(code)
        if m: cands.append(("TERN_SWAP", code.replace(m.group(0), f"? {m.group(2)} : {m.group(1)};", 1)))
        m = CONSTD.search(code)
        if m: cands.append(("CONST_PLUS", code.replace(m.group(0), f"{m.group(1)}'d{int(m.group(2)) + 1}", 1)))
        for oid, new in cands:
            if new.strip() != old_txt:
                out.append({"id": f"G_{fname[:-3]}_L{i + 1}_{oid}", "file": fname, "line": i + 1, "op": oid, "old": old_txt, "new": new.strip()})
    return out, excl


def gen(outdir):
    os.makedirs(outdir, exist_ok=True); used = used_texts(); rnd = random.Random(SEED)
    mods = sorted(f for f in os.listdir(RTL) if f.endswith(".sv"))
    elig, excl = {}, {}
    for m in mods: elig[m], excl[m] = sites(m, used)
    counts = {m: len(elig[m]) for m in mods}
    for m in mods: rnd.shuffle(elig[m])
    sel, k = [], 0
    pool = [m for m in mods if elig[m]]
    while len(sel) < NSEL and any(elig[m] for m in pool):
        m = pool[k % len(pool)]; k += 1
        if elig[m]: sel.append(elig[m].pop(0))
    ctl, usedl = [], set()
    for tag, how, order in (("comment_a", "c", ["alu.sv", "hazard_unit.sv", "regfile.sv", "dcache.sv"]), ("comment_b", "c", ["hazard_unit.sv", "icache.sv", "mem_model.sv", "dcache.sv"]),
                            ("ws_a", "w", ["regfile.sv", "alu.sv", "icache.sv", "dcache.sv"]), ("ws_b", "w", ["dcache.sv", "mem_model.sv", "icache.sv", "hazard_unit.sv"])):
        done = False
        for mod in order:
            text = open(os.path.join(RTL, mod)).read()
            for ln in text.split("\n"):
                if re.match(r"^\s*assign ", ln) and "//" not in ln and text.count(ln) == 1 and (mod, ln) not in usedl:
                    usedl.add((mod, ln)); done = True
                    ctl.append({"id": f"CONTROL_{tag}", "file": mod, "old": ln, "new": (ln + "  // legal control") if how == "c" else (ln + "   ")}); break
            if done: break
    plan = {"seed": SEED, "N": NSEL, "operators": [o[0] for o in OPS] + ["TERN_SWAP", "CONST_PLUS"], "eligible_per_module": counts,
            "excluded_as_previously_used_per_module": excl, "selected": sel, "controls": ctl,
            "rtl_manifest": {f: hashlib.sha256(open(os.path.join(RTL, f), "rb").read()).hexdigest() for f in sorted(os.listdir(RTL))}}
    json.dump(plan, open(os.path.join(outdir, "plan.json"), "w"), indent=1)
    print("eligible", counts, "\nexcluded", excl, "\nselected", len(sel), "controls", len(ctl))
    print("plan sha256", hashlib.sha256(open(os.path.join(outdir, "plan.json"), "rb").read()).hexdigest())


def run(outdir, only, limit, tag):
    import run_mutants_strict as S, mutation_verdict as V
    from vx_extended_suite import R as _  # registers spec_checks in S.SUITE + contracts
    plan = json.load(open(os.path.join(outdir, "plan.json")))
    sel = plan["controls"] + plan["selected"]
    if only: sel = [x for x in sel if x["id"] in only]
    if limit: sel = sel[:limit]
    class A: tests = []; timeout = 900; resume = False; exhaustive = False
    res = []; od = os.path.join(outdir, "run" + tag); root_work = os.path.join(od, "jobs"); os.makedirs(root_work, exist_ok=True)
    ctl_ids = {c["id"] for c in plan["controls"]}
    jobs = [{"name": "CONTROL_unmutated", "patches": [], "equiv": False, "list": "control"}] if not only or "CONTROL_unmutated" in only else []
    for s in sel: jobs.append({"name": s["id"], "patches": [(s["file"], s["old"], s["new"])], "equiv": False, "list": "control" if s["id"] in ctl_ids else "fresh2", "site": s})
    for job in jobs:
        r = S.run_job({k: v for k, v in job.items() if k != "site"}, A, od, root_work); r["site"] = job.get("site"); res.append(r)
        t = r["tests"][-1] if r["tests"] else {}
        print(f"{r['id']:46s} {r['verdict']:30s} {t.get('test', ''):16s}", flush=True)
        json.dump(res, open(os.path.join(od, "results.json"), "w"), indent=1)
    c = {}
    for r in res: c[r["verdict"]] = c.get(r["verdict"], 0) + 1
    print("[fresh2] n=%d verdicts=%s" % (len(res), c))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*", default=[]); ap.add_argument("--limit", type=int, default=0); ap.add_argument("--tag", default="")
    a = ap.parse_args()
    gen(a.out) if a.cmd == "gen" else run(a.out, a.only, a.limit, a.tag)
