"""vx_fresh_mutants.py: deterministic fresh mutation set + evaluation against the frozen suite (verification_extension, Part 5).

Usage: python3 tests/vx_fresh_mutants.py gen  --out DIR                     enumerate every eligible site, write plan + partitions
       python3 tests/vx_fresh_mutants.py run  --partition dev|eval --out DIR [--limit N]
Generator = a documented reproducible alternative to MCY (no yosys on this machine): text-level operator mutation of rtl/*.sv.
Operators (one site = one line, first occurrence only): REL  '==' <-> '!=' ; LOG '&&' <-> '||' ; BIT ' & ' <-> ' | ' ;
CONST 1'b0 <-> 1'b1 (first literal) ; INC '+ 1' -> '+ 2' ; NEG  'if (c)' -> 'if (!(c))' (single-line conditions only).
Eligible lines: executable statements (assign / if / else if / non-blocking or blocking assignment / ternary), not comments,
declarations, parameters, $display, initial blocks, or sim-only debug. A patch is eligible only if its line text is unique in the file.
Partitions are by MODULE (distinct mechanisms), declared before any evaluation:
  dev  : alu.sv hazard_unit.sv icache.sv mem_model.sv pc.sv            (pilot only; may be used to tune nothing in the suite)
  eval : alu_decoder.sv main_decoder.sv immediate_generator.sv control_unit.sv f_d_reg.sv d_e_reg.sv e_m_reg.sv m_w_reg.sv
         regfile.sv dcache.sv                                          (never opened before the suite was frozen)
Excluded: write_guard.sv cache_system.sv core_only.sv imem.sv dmem.sv rv32_top_pipelined.sv (not covered by the frozen suite's
targets or covered only via integration; documented as exclusions, not silently dropped).
Sampling: per partition, stratified round-robin over modules from a seeded shuffle (seed 20261220), N_dev=12, N_eval=36
(or all if fewer).  Every selected case is run; invalid (patch/compile), equivalent (never inferred from passing), undetermined
are counted separately.
"""
import argparse, hashlib, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, RTL

DEV = ["alu.sv", "hazard_unit.sv", "icache.sv", "mem_model.sv", "pc.sv"]
EVAL = ["alu_decoder.sv", "main_decoder.sv", "immediate_generator.sv", "control_unit.sv", "f_d_reg.sv", "d_e_reg.sv", "e_m_reg.sv",
        "m_w_reg.sv", "regfile.sv", "dcache.sv"]
SEED = 20261220
N = {"dev": 12, "eval": 36}
OPS = [("REL_eq_ne", " == ", " != "), ("REL_ne_eq", " != ", " == "), ("LOG_and_or", " && ", " || "), ("LOG_or_and", " || ", " && "),
       ("BIT_and_or", " & ", " | "), ("BIT_or_and", " | ", " & "), ("CONST_0_1", "1'b0", "1'b1"), ("CONST_1_0", "1'b1", "1'b0"),
       ("INC_1_2", " + 1", " + 2")]
NOT_CODE = re.compile(r"^\s*(//|/\*|\*|parameter|localparam|input|output|inout|\$|initial|`|module|endmodule|typedef|import|function|task|generate|endgenerate|for\b|genvar)")
EXEC = re.compile(r"^\s*(assign\b|if\b|else\b|end else|case\b|[A-Za-z_][\w\.\[\]:\+\-\*\$ ]*\s*(<=|=)\s|.*\?.*:)")


def sites(fname):
    src = open(os.path.join(RTL, fname)).read()
    lines = src.split("\n")
    out = []
    for i, ln in enumerate(lines):
        code = ln.split("//")[0].rstrip()
        if not code.strip() or NOT_CODE.match(code) or not EXEC.match(code):
            continue
        for oid, a, b in OPS:
            if a in code:
                new = code.replace(a, b, 1)
                old_txt = code.strip()
                if src.count(old_txt) != 1 or new.strip() == old_txt:
                    continue
                out.append({"id": f"F_{fname[:-3]}_L{i + 1}_{oid}", "file": fname, "line": i + 1, "op": oid,
                            "old": old_txt, "new": new.strip()})
        m = re.match(r"^(\s*)(else )?if \((.*)\)\s*(begin|[^;]*;)?\s*$", code)
        if m and ")" in code and code.count("(") == code.count(")") and src.count(code.strip()) == 1 and m.group(3):
            new = code.replace(f"if ({m.group(3)})", f"if (!({m.group(3)}))", 1)
            out.append({"id": f"F_{fname[:-3]}_L{i + 1}_NEG_if", "file": fname, "line": i + 1, "op": "NEG_if",
                        "old": code.strip(), "new": new.strip()})
    return out


def gen(outdir):
    os.makedirs(outdir, exist_ok=True)
    plan = {"seed": SEED, "operators": [o[0] for o in OPS] + ["NEG_if"], "partitions": {"dev": DEV, "eval": EVAL},
            "N": N, "rtl_manifest": {f: hashlib.sha256(open(os.path.join(RTL, f), "rb").read()).hexdigest() for f in sorted(os.listdir(RTL))}}
    rnd = random.Random(SEED)
    for part, mods in (("dev", DEV), ("eval", EVAL)):
        elig = {m: sites(m) for m in mods}
        for m in elig: rnd.shuffle(elig[m])
        sel, k = [], 0
        while len(sel) < N[part] and any(elig.values()):
            m = mods[k % len(mods)]; k += 1
            if elig[m]: sel.append(elig[m].pop(0))
        plan[part] = {"eligible_per_module": {m: len(sites(m)) for m in mods}, "selected": sel}
    json.dump(plan, open(os.path.join(outdir, "plan.json"), "w"), indent=1)
    for part in ("dev", "eval"):
        print(part, "eligible", plan[part]["eligible_per_module"], "selected", len(plan[part]["selected"]))
    print("plan sha256", hashlib.sha256(open(os.path.join(outdir, "plan.json"), "rb").read()).hexdigest())


def run(part, outdir, limit, only=(), exhaustive=False, tag=""):
    import run_mutants_strict as S
    plan = json.load(open(os.path.join(outdir, "plan.json")))
    sel = plan[part]["selected"][:limit] if limit else plan[part]["selected"]
    if only: sel = [x for x in sel if x["id"] in only]
    class A: tests = []; timeout = 900; resume = False
    A.exhaustive = exhaustive
    res = []
    root_work = os.path.join(outdir, part + tag, "jobs"); os.makedirs(root_work, exist_ok=True)
    for s in sel:
        job = {"name": s["id"], "patches": [(s["file"], s["old"], s["new"])], "equiv": False, "list": part}
        os.makedirs(os.path.join(outdir, part + tag), exist_ok=True)
        r = S.run_job(job, A, os.path.join(outdir, part + tag), root_work)
        r["site"] = s
        res.append(r)
        t = r["tests"][-1] if r["tests"] else {}
        print(f"{r['id']:44s} {r['verdict']:30s} {t.get('test', ''):16s} {str(t.get('evidence', {}).get('first_mismatch', t.get('evidence', {}).get('detail', '')))[:70]}", flush=True)
        json.dump(res, open(os.path.join(outdir, part + tag, "results.json"), "w"), indent=1)
    c = {}
    for r in res: c[r["verdict"]] = c.get(r["verdict"], 0) + 1
    print(f"[fresh {part}] n={len(res)} verdicts={c}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("--out", required=True)
    ap.add_argument("--partition", default="dev"); ap.add_argument("--only", nargs="*", default=[]); ap.add_argument("--exhaustive", action="store_true"); ap.add_argument("--tag", default=""); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    gen(a.out) if a.cmd == "gen" else run(a.partition, a.out, a.limit, a.only, a.exhaustive, a.tag)
