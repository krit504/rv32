"""vx_activation.py: experimental classification of one mutant by differential simulation (baseline vs mutant, VCD).

Usage: python3 tests/vx_activation.py --plan PLAN.json --id MUTANT_ID --out DIR [--part dev|eval] [--programs a,b] [--cfgs c1l3,...]
For every (program, configuration) the same stimulus runs on the unmutated RTL and on the mutant (tb/tb_spec.sv with
+vcd), and the two waveforms are compared signal by signal. Per mutant it reports, from the waveforms and not from reading
the patch:
  ACTIVATION   first time and number of clock cycles at which any signal inside the mutated module differs
               (the patched expression changed a value); signals that differ (first 6)
  PROPAGATION  differing signals outside the mutated module (module-boundary and downstream)
  OBSERVATION  differing signals at observation points, by class: ARCH (register file, backing memory),
               IFACE (memory-port pins, MMIO pins), TRACE (tr_*, aw_*, counters)
  EXAMINED     which frozen files (tests/*.py, tb/*.sv, excluding the new spec_* files) mention each diverging
               observation signal, and whether the new spec checkers fail (SPECFAIL ids)
The result is written to DIR/<id>.json and DIR/<id>.md; both VCDs of the first activating run are kept gzip-compressed.
Resource use: one simulation at a time, programs of a few hundred cycles. Nothing here edits RTL in place."""
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_checks as SC
from paths import ROOT, RTL, TB

SCOPE = {"icache.sv": "u_icache", "dcache.sv": "u_dcache", "mem_model.sv": "u_mem", "hazard_unit.sv": "u_hazard_unit",
         "regfile.sv": "u_regfile", "write_guard.sv": "u_write_guard", "cache_system.sv": "u_caches", "main_decoder.sv": "main_dec", "alu_decoder.sv": "alu_dec", "alu.sv": "u_alu"}
CLASSES = [("ARCH", re.compile(r"u_regfile\.regs|\.mem\[|dbg_dmem")),
           ("IFACE", re.compile(r"(dc_mem_|ic_mem_|\.mmio_|\.i_valid|\.d_valid|\.i_done|\.d_done|\.i_ready|\.d_ready|\.d_rdata|\.i_rdata|\.d_we\b|\.d_addr\b|\.i_addr\b)")),
           ("TRACE", re.compile(r"(dc_tr_|dc_aw_|_cnt_|refill_cnt|write_cnt|\.tr_|\.aw_|\.cnt_)"))]
CFGS = {"c1l1": dict(CACHES=1, LAT=1), "c1l3": dict(CACHES=1, LAT=3), "c1l5r": dict(CACHES=1, LAT=5, RANDLAT=1, MEM_SEED=7)}


def parse_vcd(path):
    names, sig, t = {}, {}, 0
    scope = []
    with open(path) as f:
        for ln in f:
            ln = ln.strip()
            if ln.startswith("$scope"):
                scope.append(ln.split()[2])
            elif ln.startswith("$upscope"):
                scope.pop()
            elif ln.startswith("$var"):
                p = ln.split()
                names.setdefault(p[3], []).append(".".join(scope + [p[4]]))
            elif ln.startswith("#"):
                t = int(ln[1:])
            elif ln and ln[0] in "01xzXZ" and not ln.startswith("$"):
                for n in names.get(ln[1:], []):
                    sig.setdefault(n, []).append((t, ln[0]))
            elif ln.startswith("b"):
                v, i = ln[1:].split()
                for n in names.get(i, []):
                    sig.setdefault(n, []).append((t, v))
    return sig


def value_at(ch, t):
    v = None
    for tt, x in ch:
        if tt > t:
            break
        v = x
    return v


def diff(a, b):
    """name -> (first time, number of timestamps with a differing value) over the union of change times."""
    out = {}
    for n in set(a) & set(b):
        ca, cb = a[n], b[n]
        times = sorted({t for t, _ in ca} | {t for t, _ in cb})
        ia = ib = 0
        va = vb = None
        first, cnt = None, 0
        for t in times:
            while ia < len(ca) and ca[ia][0] <= t:
                va = ca[ia][1]; ia += 1
            while ib < len(cb) and cb[ib][0] <= t:
                vb = cb[ib][1]; ib += 1
            if va != vb:
                cnt += 1
                if first is None:
                    first = t
        if first is not None:
            out[n] = (first, cnt)
    return out


def diff_times(a, b, name):
    ca, cb = a[name], b[name]
    times = sorted({t for t, _ in ca} | {t for t, _ in cb})
    out = []
    for t in times:
        if value_at(ca, t) != value_at(cb, t):
            out.append(t)
    return out


def final_diff(a, b, pat):
    r = {}
    for n in set(a) & set(b):
        if pat.search(n) and a[n][-1][1] != b[n][-1][1]:
            r[n] = (a[n][-1][1], b[n][-1][1])
    return r


def consumers(sigtail):
    hits = set()
    for root, _, files in os.walk(ROOT):
        if "/work" in root or "/docs" in root or "/.git" in root or "third_party" in root or "evidence" in root or "__pycache__" in root:
            continue
        for fn in files:
            if not (fn.endswith(".py") or fn.endswith(".sv")) or fn.startswith("spec_") or fn in ("tb_spec.sv", "vx_activation.py") or fn.startswith("vx_"):
                continue
            p = os.path.join(root, fn)
            if re.search(r"\b" + re.escape(sigtail) + r"\b", open(p, errors="ignore").read()):
                hits.add(os.path.relpath(p, ROOT))
    return sorted(hits)


def build_run(name, patch, prog, cfg, vcd):
    patches = {patch[0]: (patch[1], patch[2])} if patch else None
    b = SC.Build(name, patches=patches, MEMW=4096, DCB=2048, **cfg)
    d = os.path.join(b.dir, prog)
    os.makedirs(d, exist_ok=True)
    w = SC.PROGS[prog]
    open(os.path.join(d, "program.hex"), "w").write("".join(f"{x & SC.M32:08x}\n" for x in w + [SC.NOP] * (512 - len(w))))
    out = subprocess.run(["vvp", os.path.join(b.dir, "s.vvp"), f"+vcd={vcd}", "+noabort", "+maxcyc=4000"], cwd=d, capture_output=True, text=True, timeout=300).stdout
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True); ap.add_argument("--id", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--part", default="dev"); ap.add_argument("--programs", default="store_a,store_b,halt_after_loads,halt_window")
    ap.add_argument("--cfgs", default="c1l1,c1l3,c1l5r"); ap.add_argument("--det", default="0")
    ap.add_argument("--extra", default="", help="KEY=VAL,... tb_spec parameter overrides for every run (e.g. DETECTOR=4,WG_MODE=1,WG_WINDOW=40,WG_THRESHOLD=4)")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    site = next(s for s in plan[a.part]["selected"] if s["id"] == a.id)
    os.makedirs(a.out, exist_ok=True)
    scope_inst = SCOPE.get(site["file"], site["file"].replace(".sv", ""))
    res = {"id": a.id, "site": site, "runs": []}
    wave_saved = False
    for prog in a.programs.split(","):
        for cn in a.cfgs.split(","):
            cfg = dict(CFGS[cn])
            extra = {}
            if prog.startswith("store"):        # bypass arms so the restricted-store path is exercised
                extra = dict(DETECTOR=2, WG_WINDOW=500, WG_THRESHOLD=6)
            if a.extra:
                extra = {k: int(v) for k, v in (kv.split("=") for kv in a.extra.split(","))}
            tagn = f"{prog}_{cn}"
            vb, vm = os.path.join(a.out, f"b_{tagn}.vcd"), os.path.join(a.out, f"m_{tagn}.vcd")
            base = SC.Build(f"act_base_{tagn}", MEMW=4096, DCB=2048, **cfg, **extra)
            mut = SC.Build(f"act_{a.id}_{tagn}", patches={site["file"]: (site["old"], site["new"])}, MEMW=4096, DCB=2048, **cfg, **extra)
            ob = _run(base, prog, vb)
            om = _run(mut, prog, vm)
            A, B = parse_vcd(vb), parse_vcd(vm)
            d = diff(A, B)
            inmod = {n: v for n, v in d.items() if f".{scope_inst}." in n or n.endswith(f".{scope_inst}")}
            outmod = {n: v for n, v in d.items() if n not in inmod}
            obs = {}
            for cls, pat in CLASSES:
                m = {n: v for n, v in outmod.items() if pat.search(n)}
                if cls == "ARCH":
                    m = {n: v for n, v in final_diff(A, B, pat).items()}
                if m:
                    obs[cls] = {n: (list(v) if isinstance(v, tuple) else v) for n, v in sorted(m.items(), key=lambda kv: str(kv[1]))[:6]}
            qual = {}
            for q, done in (("dut.dc_mem_rdata", "tb_spec.dut.dc_mem_done"), ("dut.ic_mem_rdata", "tb_spec.dut.ic_mem_done")):
                nm = "tb_spec." + q
                if nm in d and done in A:
                    ts = diff_times(A, B, nm)
                    wen = "tb_spec.dut.dc_mem_we" if "dc_" in q else None
                    rd_done = sum(value_at(A[done], t) == "1" and (wen is None or value_at(A[wen], t) == "0") for t in ts)
                    qual[nm] = {"differing_timestamps": len(ts), "while_done_high": sum(value_at(A[done], t) == "1" for t in ts),
                                "while_READ_done_high (the only cycle where rdata is defined)": rd_done}
            sf_b = [l for l in ob.splitlines() if l.startswith("SPECFAIL")]
            sf_m = [l for l in om.splitlines() if l.startswith("SPECFAIL")]
            arch_b = [l for l in ob.splitlines() if l.startswith("ARCH")]
            arch_m = [l for l in om.splitlines() if l.startswith("ARCH")]
            run = {"program": prog, "cfg": cn, "extra": extra, "arch_equal": arch_b == arch_m, "arch_baseline": arch_b[:1], "arch_mutant": arch_m[:1],
                   "summary_equal": [l for l in ob.splitlines() if l.startswith("SPEC_SUMMARY")] == [l for l in om.splitlines() if l.startswith("SPEC_SUMMARY")], "baseline_specfail": len(sf_b),
                   "activated": bool(inmod), "first_activation_ps": min((v[0] for v in inmod.values()), default=None),
                   "activation_signals": sorted(inmod, key=lambda n: inmod[n][0])[:6],
                   "activation_cycles_proxy": max((v[1] for v in inmod.values()), default=0),
                   "propagated_outside_module": len(outmod), "propagated_examples": sorted(outmod, key=lambda n: outmod[n][0])[:6],
                   "observed": obs, "diff_vs_done_qualifier": qual, "mutant_specfail": [l[:160] for l in sf_m[:3]]}
            res["runs"].append(run)
            if run["activated"] and not wave_saved:
                for src, dst in ((vb, "baseline"), (vm, "mutant")):
                    with open(src, "rb") as fi, gzip.open(os.path.join(a.out, f"{a.id}_{dst}_{tagn}.vcd.gz"), "wb") as fo:
                        shutil.copyfileobj(fi, fo)
                res["waveforms"] = [f"{a.id}_baseline_{tagn}.vcd.gz", f"{a.id}_mutant_{tagn}.vcd.gz"]
                wave_saved = True
            for f_ in (vb, vm):
                if os.path.exists(f_):
                    os.remove(f_)
    sigs = {n.split(".")[-1].split("[")[0] for r in res["runs"] for c in r["observed"].values() for n in c}
    res["consumers"] = {s: consumers(s) for s in sorted(sigs)}
    res["summary"] = {"activated_runs": sum(r["activated"] for r in res["runs"]), "runs": len(res["runs"]),
                      "propagated_runs": sum(r["propagated_outside_module"] > 0 for r in res["runs"]),
                      "observed_runs": sum(bool(r["observed"]) for r in res["runs"]),
                      "new_checker_fail_runs": sum(bool(r["mutant_specfail"]) for r in res["runs"]),
                      "baseline_specfail": sum(r["baseline_specfail"] for r in res["runs"])}
    json.dump(res, open(os.path.join(a.out, a.id + ".json"), "w"), indent=1)
    print(a.id, res["summary"])


def _run(b, prog, vcd):
    d = os.path.join(b.dir, prog)
    os.makedirs(d, exist_ok=True)
    w = SC.PROGS[prog]
    open(os.path.join(d, "program.hex"), "w").write("".join(f"{x & SC.M32:08x}\n" for x in w + [SC.NOP] * (512 - len(w))))
    return subprocess.run(["vvp", os.path.join(b.dir, "s.vvp"), f"+vcd={vcd}", "+noabort", "+maxcyc=4000"], cwd=d, capture_output=True, text=True, timeout=300).stdout


if __name__ == "__main__":
    main()
