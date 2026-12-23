"""vx_survivors.py: post-hoc investigation of the 12 FRESH2 survivors (research evidence, NOT a re-evaluation).
For each survivor a list of experiments is run: baseline vs mutant on identical stimulus (tb/tb_spec.sv, VCD, +noabort) and the two waveforms
are diffed (activation inside the mutated module, propagation outside, observation classes, architectural fingerprint, checker failures).
Stimulus and configuration are chosen from the *mechanism* of the mutated line (which parameter enables the code path, which data value makes
the changed condition differ), never from a checker. Nothing here is added to the suite; the survivors stay survivors in FRESH2.
Usage: python3 tests/vx_survivors.py --plan PLAN_SURVIVORS.json --out DIR [--only ID ...]
"""
import argparse, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_checks as SC
from spec_checks import li, lui, addi, sw, lw, SELF, NOP
import vx_activation as VA
from paths import RTL, TB, work_dir

HALT = [lui(2, 0xF0000), addi(1, 0, 0), sw(1, 0, 2), SELF]


class B2:
    """tb_spec build with any number of text patches per rtl file: {file: [(old, new), ...]}; params are tb_spec parameters."""
    def __init__(self, name, patches=None, **params):
        d = self.dir = work_dir(f"surv/{name}")
        files = [os.path.join(RTL, f) for f in SC.SRC]
        for fn, pairs in (patches or {}).items():
            txt = open(os.path.join(RTL, fn)).read()
            for old, new in pairs:
                assert txt.count(old) == 1, (name, fn, old[:50], txt.count(old))
                txt = txt.replace(old, new)
            out = os.path.join(d, fn); open(out, "w").write(txt)
            files = [out if f.endswith("/" + fn) else f for f in files]
        P = [f"-Ptb_spec.{k}={int(v)}" for k, v in params.items()]
        r = subprocess.run(["iverilog", "-g2012", "-o", os.path.join(d, "s.vvp"), *P, *files, os.path.join(TB, "sys_monitor.sv"),
                            os.path.join(TB, "spec_halt_checker.sv"), os.path.join(TB, "spec_dstore_checker.sv"), os.path.join(TB, "spec_memport_checker.sv"),
                            os.path.join(TB, "tb_spec.sv")], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr[:1200])

    def run(self, tag, words, vcd):
        d = os.path.join(self.dir, tag); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "program.hex"), "w").write("".join(f"{x & SC.M32:08x}\n" for x in words + [NOP] * (900 - len(words))))
        return subprocess.run(["vvp", os.path.join(self.dir, "s.vvp"), f"+vcd={vcd}", "+noabort", "+maxcyc=20000"], cwd=d, capture_output=True, text=True, timeout=300).stdout


def storm(n, stride=16, nops=0, base=0x1000, loads=False):
    p = li(3, base) + li(4, 0x11223344)
    for i in range(n):
        p.append(sw(4, 0, 3)); p.append(addi(3, 3, stride))
        if loads and i % 4 == 3: p.append(lw(5, -stride, 3))
        p += [NOP] * nops
    return p + HALT


def bursts(k_hot, gap, k_low, reps, base=0x1000, stride=16):
    p = li(3, base) + li(4, 0x11223344)
    for _ in range(reps):
        for _ in range(k_hot): p += [sw(4, 0, 3), addi(3, 3, stride)]
        p += [NOP] * gap
        for _ in range(k_low): p += [sw(4, 0, 3), addi(3, 3, stride)]
        p += [NOP] * gap
    return p + HALT


def xorshift_first(seed=1):
    x = seed & 0xFFFFFFFF
    x1 = (x ^ (x << 13)) & 0xFFFFFFFF; x2 = x1 ^ (x1 >> 17); x3 = (x2 ^ ((x2 << 5) & 0xFFFFFFFF)) & 0xFFFFFFFF
    return x3 & 0xFFFF


def summ(out):
    return {"summary": [l for l in out.splitlines() if l.startswith("SPEC_SUMMARY")], "arch": [l for l in out.splitlines() if l.startswith("ARCH")],
            "specfail": [l[:150] for l in out.splitlines() if l.startswith("SPECFAIL")][:3], "timeout": "TIMEOUT" in out}


def diff_run(site, base_cfg, params, progs, od, scope):
    """one experiment: baseline vs mutant, per program. base_cfg = config patches applied to BOTH builds (they are stimulus, not the mutant)."""
    pb = {k: list(v) for k, v in base_cfg.items()}
    pm = {k: list(v) for k, v in base_cfg.items()}; pm.setdefault(site["file"], []).append((site["old"], site["new"]))
    tag = re.sub(r"\W", "_", site["id"] + str(sorted(params.items())) + str(len(base_cfg)))[:90]
    bb, bm = B2(tag + "_b", pb, **params), B2(tag + "_m", pm, **params)
    res = []
    for name, words in progs:
        vb, vm = os.path.join(od, "b.vcd"), os.path.join(od, "m.vcd")
        ob, om = bb.run(name, words, vb), bm.run(name, words, vm)
        A, M = VA.parse_vcd(vb), VA.parse_vcd(vm)
        d = VA.diff(A, M)
        inmod = {n: v for n, v in d.items() if f".{scope}." in n or n.endswith(f".{scope}")}
        outmod = {n: v for n, v in d.items() if n not in inmod}
        obs = {}
        for cls, pat in VA.CLASSES:
            m = {n: v for n, v in (VA.final_diff(A, M, pat) if cls == "ARCH" else outmod).items() if pat.search(n)} if cls != "ARCH" else VA.final_diff(A, M, pat)
            if m: obs[cls] = sorted(m)[:5]
        sb, sm = summ(ob), summ(om)
        res.append({"program": name, "activated": bool(inmod), "act_signals": sorted(inmod, key=lambda n: inmod[n][0])[:4],
                    "first_act_ps": min((v[0] for v in inmod.values()), default=None), "outside_module_diffs": len(outmod),
                    "observed": obs, "arch_equal": sb["arch"] == sm["arch"], "summary_equal": sb["summary"] == sm["summary"],
                    "baseline": sb, "mutant": sm, "_A": A if os.environ.get("KEEP_VCD") else None, "_M": M if os.environ.get("KEEP_VCD") else None})
        for f in (vb, vm):
            if os.path.exists(f): os.remove(f)
    return res


def strip(r):
    return [{k: v for k, v in x.items() if not k.startswith("_")} for x in r]


# ---- per-mutant experiments: (title, tb params, base config patches, programs) ----
TOP = "rv32_top_pipelined.sv"
def experiments(mid):
    S = [("store_a", SC.PROGS.get("store_a") or SC.store_prog_a()), ("storm60", storm(60, nops=1))]
    if "L103" in mid or "L163" in mid:
        d3 = dict(CACHES=1, LAT=1, DETECTOR=4, WG_MODE=1, WG_WINDOW=40, WG_THRESHOLD=4)
        sweep = [(f"burst_h{h}_g{g}_l{l}", bursts(h, g, l, 6)) for h in (6, 8) for g in (14, 30, 60) for l in (1, 2, 3)]
        return [("D3 adaptive, small window, storm", d3, {}, [("storm60", storm(60, nops=1)), ("storm120", storm(120, nops=0))]),
                ("D3 adaptive, burst/low-rate sweep (reach cnt==THRESHOLD/2 at a window end)", d3, {}, sweep)]
    if "L150" in mid or "L87" in mid:
        out = []
        for det, nm in ((2, "D1"), (3, "D2")):
            out.append((f"{nm} counters, line storm", dict(CACHES=1, LAT=1, DETECTOR=det, WG_WINDOW=500, WG_THRESHOLD=3, WG_M=16), {},
                        [("storm60", storm(60, stride=16, nops=0)), ("storm_lines", storm(100, stride=48, nops=0)), ("storm_loads", storm(80, stride=16, nops=0, loads=True))]))
        return out
    if "L185" in mid:
        rate = xorshift_first(1)
        cfg = {TOP: [("parameter int WG_PLACEBO_RATE = 0,", f"parameter int WG_PLACEBO_RATE = {rate},")]}
        cfg0 = {TOP: [("parameter int WG_PLACEBO_RATE = 0,", "parameter int WG_PLACEBO_RATE = 30000,")]}
        return [("PLACEBO, rate chosen = x3[15:0] of the first completed store (the one value where < and <= differ)", dict(CACHES=1, LAT=1, DETECTOR=6), cfg, [("store_a", S[0][1]), ("storm20", storm(20, nops=1))]),
                ("PLACEBO, generic rate 30000/65536", dict(CACHES=1, LAT=1, DETECTOR=6), cfg0, [("storm60", storm(60, nops=1))])]
    if "L109" in mid:
        return [("random latency L=5, load/store traffic", dict(CACHES=1, LAT=5, RANDLAT=1, MEM_SEED=7), {}, [("storm60", storm(60, nops=1, loads=True)), ("halt_after_loads", SC.PROGS["halt_after_loads"])]),
                ("random latency L=3, other seed", dict(CACHES=1, LAT=3, RANDLAT=1, MEM_SEED=11), {}, [("storm60", storm(60, nops=1, loads=True))])]
    if "L127" in mid or "L129" in mid or "L130" in mid:
        cfg = {TOP: [("parameter int INJECT_STALL_SEED = 0,", "parameter int INJECT_STALL_SEED = 3,")]}
        return [("stall injection enabled (seed 3), storm + loads", dict(CACHES=1, LAT=2), cfg, [("storm60", storm(60, nops=1, loads=True)), ("halt_after_loads", SC.PROGS["halt_after_loads"])]),
                ("stall injection enabled (seed 3), CACHES=0", dict(CACHES=0, LAT=2), cfg, [("halt_after_loads", SC.PROGS["halt_after_loads"])])]
    if "L174" in mid:
        return [("default config, loads and stores", dict(CACHES=1, LAT=1), {}, [("store_a", S[0][1]), ("halt_after_loads", SC.PROGS["halt_after_loads"])])]
    if "L198" in mid:
        return [("OBSERVE=0 (the only configuration that elaborates the mutated generate branch)", dict(CACHES=1, LAT=1), {TOP: [("parameter bit OBSERVE = 1'b1,", "parameter bit OBSERVE = 1'b0,")]}, [("store_a", S[0][1])])]
    if "L85" in mid:
        return [("default config", dict(CACHES=1, LAT=3), {}, [("store_a", S[0][1]), ("halt_after_loads", SC.PROGS["halt_after_loads"])])]
    return []


SCOPES = {"icache.sv": "u_icache", "write_guard.sv": "u_write_guard", "cache_system.sv": "u_caches", "mem_model.sv": "u_mem", TOP: "dut"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--plan", required=True); ap.add_argument("--out", required=True); ap.add_argument("--only", nargs="*", default=[])
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    plan = json.load(open(a.plan))["f2"]["selected"]
    for site in plan:
        if a.only and site["id"] not in a.only: continue
        out = {"id": site["id"], "site": site, "experiments": []}
        for title, params, cfg, progs in experiments(site["id"]):
            try:
                r = diff_run(site, cfg, params, progs, a.out, SCOPES.get(site["file"], site["file"][:-3]))
            except Exception as e:                      # keep the failure: an experiment that could not be built is itself a result
                out["experiments"].append({"title": title, "error": str(e)[:300]}); continue
            out["experiments"].append({"title": title, "params": params, "runs": strip(r),
                                       "activated": sum(x["activated"] for x in r), "observed": sum(bool(x["observed"]) for x in r),
                                       "arch_differs": sum(not x["arch_equal"] for x in r), "summary_differs": sum(not x["summary_equal"] for x in r),
                                       "checker_fails": sum(bool(x["mutant"]["specfail"]) for x in r), "runs_n": len(r)})
            e = out["experiments"][-1]
            print(f"{site['id']:36s} act={e['activated']}/{e['runs_n']} obs={e['observed']} arch_diff={e['arch_differs']} summary_diff={e['summary_differs']} chk={e['checker_fails']}  {title[:60]}", flush=True)
        json.dump(out, open(os.path.join(a.out, site["id"] + ".json"), "w"), indent=1)


if __name__ == "__main__":
    main()
