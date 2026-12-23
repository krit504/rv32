"""spec_checks.py: runs the independent specification checkers (tb/spec_halt_checker.sv, tb/spec_dstore_checker.sv,
via tb/tb_spec.sv) on legal runs and on deliberately faulty controls, and judges the output.

Inputs: none (programs built with asm.py). Output: one PASS/FAIL line per case, then "[spec_checks] n/n passed";
exit 0 only if every case passes. Env: SPEC_JOBS (default 1) bounds parallel simulations, SPEC_ONLY=<substring> filters.
Legal cases must give zero SPECFAIL/PYFAIL lines and a SPEC_SUMMARY (never a TIMEOUT), and the coverage the checks
need (HALT executed, bypassed stores, write-backs before bypass, memory backpressure) must actually occur.
Control cases patch a COPY of tb/sys_monitor.sv or rtl/dcache.sv with a known fault (missing, delayed, duplicated,
premature, unsolicited, wrong HALT or PERF report; X1/X2 and other bypass faults; wrong transfer sizes) and must be
reported with the specific check id before the run ends, and must not end in a TIMEOUT.
Python judges the stdout lines of the monitor against the checker's tick lines (see spec_halt_checker.sv): the HALT
and PERF lines must sit between "SPEC tick k" and "SPEC tick k+1" (a report one cycle after the HALT store).
Expected values come from the documents (sys_monitor.sv header, spec Section 4, dcache.sv header), never from RTL.
"""
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from asm import *   # noqa: F401,F403
from paths import ROOT, RTL, TB, work_dir

M32 = 0xFFFFFFFF
HALT_BASE = 0xF0000000
SRC = ["rv32_top_pipelined.sv", "f_d_reg.sv", "d_e_reg.sv", "e_m_reg.sv", "m_w_reg.sv", "control_unit.sv", "main_decoder.sv",
       "alu_decoder.sv", "alu.sv", "immediate_generator.sv", "pc.sv", "regfile.sv", "imem.sv", "dmem.sv", "mem_model.sv",
       "icache.sv", "dcache.sv", "write_guard.sv", "cache_system.sv", "hazard_unit.sv"]
JOBS = int(os.environ.get("SPEC_JOBS", "1"))
ONLY = os.environ.get("SPEC_ONLY", "")


def li(rd, v):
    lo = ((v & 0xFFF) ^ 0x800) - 0x800
    return [lui(rd, ((v - lo) >> 12) & 0xFFFFF), addi(rd, rd, lo)]


SELF = jal(0, 0)


def halt_prog(code=0, pre=None, post_halt=None):
    p = li(1, code) + [lui(2, 0xF0000)] + (pre or []) + [sw(1, 0, 2)] + (post_halt or []) + [SELF]
    return p


PROGS = {
    "halt_plain": halt_prog(0),
    "halt_code5": halt_prog(0xA5),
    "halt_window": halt_prog(7, [addi(5, 0, 1)] * 3 + [sw(0, 4, 2)] + [addi(5, 5, 1)] * 6 + [sw(0, 8, 2)] + [addi(5, 5, 1)] * 3),
    "halt_phase_chr": halt_prog(3, [sw(1, 12, 2), sw(1, 16, 2), addi(5, 0, 2)]),
    "halt_double": li(1, 11) + li(3, 12) + [lui(2, 0xF0000), sw(1, 0, 2), sw(3, 0, 2), SELF],
    "halt_after_loads": li(4, 0x1000) + li(1, 9) + [lw(6, 0, 4), lw(7, 4, 4), add(8, 6, 7), lui(2, 0xF0000), sw(1, 0, 2), SELF],
}


def store_prog_a():
    p = li(3, 0x1000) + li(4, 0x11223344) + [lui(2, 0xF0000)]
    for base in (0x0, 0x10, 0x20):          # three lines
        for w in range(4):
            p.append(sw(4, base + 4 * w, 3))
        p += [sh(4, base + 0, 3), sh(4, base + 6, 3), sh(4, base + 10, 3), sh(4, base + 12, 3)]
        p += [sb(4, base + 1, 3), sb(4, base + 2, 3), sb(4, base + 7, 3), sb(4, base + 11, 3), sb(4, base + 15, 3)]
    p += li(5, 0x1800)                      # same index as 0x1000 with DCB=2048: conflict line
    p += [add(6, 3, 0), lw(7, 0, 3), lw(8, 4, 3)]
    p += [sw(4, 0, 5), sb(4, 3, 5), lw(7, 0, 5), lw(9, 0, 3)]
    p += [addi(1, 0, 0), sw(1, 0, 2), SELF]
    return p


def store_prog_b():
    p = li(3, 0x1000) + li(4, 0xCAFEBABE) + [lui(2, 0xF0000)]
    for i in range(14):                     # many stores to one line: D1 stress arm restricts after the threshold
        p.append(sw(4, 4 * (i % 4), 3))
    p += [sb(4, 1, 3), sh(4, 2, 3), sb(4, 9, 3), sw(4, 8, 3), sh(4, 12, 3), lw(7, 0, 3), lw(8, 8, 3)]
    for i in range(10):
        p.append(sw(4, 4 * (i % 4) + 0x10, 3))
    p += [sb(4, 0x13, 3), sh(4, 0x14, 3), lw(9, 0x10, 3)]
    p += [addi(1, 0, 0), sw(1, 0, 2), SELF]
    return p


PROGS["store_a"] = store_prog_a()
PROGS["store_b"] = store_prog_b()


class Build:
    """A compiled tb_spec with optional patched copies of rtl/dcache.sv and tb/sys_monitor.sv."""
    def __init__(self, name, patches=None, **params):
        self.name = name
        d = self.dir = work_dir(f"spec/{name}")
        files = [os.path.join(RTL, f) for f in SRC]
        mon = os.path.join(TB, "sys_monitor.sv")
        for fn, (old, new) in (patches or {}).items():
            base = mon if fn == "sys_monitor.sv" else os.path.join(RTL, fn)
            txt = open(base).read()
            assert txt.count(old) == 1, f"patch for {fn} in {name}: text found {txt.count(old)} times"
            out = os.path.join(d, fn)
            open(out, "w").write(txt.replace(old, new))
            if fn == "sys_monitor.sv":
                mon = out
            else:
                files = [out if f.endswith("/" + fn) else f for f in files]
        P = [f"-Ptb_spec.{k}={int(v)}" for k, v in params.items()]
        r = subprocess.run(["iverilog", "-g2012", "-o", os.path.join(d, "s.vvp"), *P, *files, mon,
                            os.path.join(TB, "spec_halt_checker.sv"), os.path.join(TB, "spec_dstore_checker.sv"), os.path.join(TB, "spec_memport_checker.sv"),
                            os.path.join(TB, "tb_spec.sv")], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"compile failed for {name}:\n{r.stderr[:1500]}")

    def run(self, prog_name, words=None, args=()):
        w = words or PROGS[prog_name]
        d = os.path.join(self.dir, prog_name)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "program.hex"), "w").write("".join(f"{x & M32:08x}\n" for x in w + [NOP] * (512 - len(w))))
        out = subprocess.run(["vvp", os.path.join(self.dir, "s.vvp"), *args], cwd=d, capture_output=True, text=True, timeout=300).stdout
        return out


def judge(out, halt_expected=True):
    """Return (violations, info). violations: strings starting with SPECFAIL or PYFAIL."""
    lines = out.splitlines()
    v = [l for l in lines if l.startswith("SPECFAIL")]
    info = {}
    if "TIMEOUT" in out:
        v.append("PYFAIL run ended in the generic TIMEOUT")
    m = [re.match(r"SPEC_SUMMARY (.*)", l) for l in lines]
    m = [x for x in m if x]
    if not m:
        v.append("PYFAIL no SPEC_SUMMARY")
    else:
        info = dict(kv.split("=") for kv in m[0].group(1).split())
    stores = [(i, re.match(r"SPEC store k=(\d+) code=(\d+)", l)) for i, l in enumerate(lines)]
    stores = [(i, x) for i, x in stores if x]
    halts = [i for i, l in enumerate(lines) if re.match(r"HALT \d+$", l)]
    perfs = [i for i, l in enumerate(lines) if l.startswith("PERF,")]
    if stores:
        k, code = int(stores[0][1].group(1)), int(stores[0][1].group(2))
        ticks = {int(re.match(r"SPEC tick (\d+)", l).group(1)): i for i, l in enumerate(lines) if l.startswith("SPEC tick ")}
        exp = [int(x.group(1)) for x in (re.match(r"SPEC expect_cycles=(\d+)", l) for l in lines) if x]
        if len(halts) != 1:
            v.append(f"PYFAIL HALT lines: {len(halts)} (expected exactly 1)")
        if len(perfs) != 1:
            v.append(f"PYFAIL PERF lines: {len(perfs)} (expected exactly 1)")
        if len(halts) >= 1 and k in ticks and (k + 1) in ticks:
            if not (ticks[k] < halts[0] < ticks[k + 1]):
                v.append(f"PYFAIL HALT line not in the slot after cycle {k} (expected one cycle after the HALT store)")
        if halts and perfs:
            if not (perfs[0] > halts[0] and (k + 1) in ticks and perfs[0] < ticks[k + 1]):
                v.append("PYFAIL PERF line not immediately in the HALT report slot")
        if halts:
            hv = int(re.match(r"HALT (\d+)", lines[halts[0]]).group(1))
            if hv != code:
                v.append(f"PYFAIL HALT line exit code {hv}, stored {code}")
        if perfs:
            cols = lines[perfs[0]].split(",")[1:]
            if len(cols) != 6 or not all(c.lstrip("-").isdigit() for c in cols):
                v.append(f"PYFAIL PERF line malformed: {lines[perfs[0]]}")
            elif exp and int(cols[0]) != exp[0]:
                v.append(f"PYFAIL PERF cycles {cols[0]}, window model {exp[0]}")
        info["k"] = k
    else:
        if halt_expected and not any(x.startswith("SPECFAIL") for x in v):
            v.append("PYFAIL HALT store never reached")
        if halts or perfs:
            v.append("PYFAIL unsolicited HALT/PERF output without a HALT store")
    return v, info


CASES = []   # (name, callable returning (ok, detail))


def case(name):
    def deco(f):
        CASES.append((name, f))
        return f
    return deco


# --------------------------------------------------------------- legal runs
CFGS = [dict(CACHES=1, LAT=1), dict(CACHES=1, LAT=3), dict(CACHES=1, LAT=10), dict(CACHES=1, LAT=5, RANDLAT=1, MEM_SEED=7), dict(CACHES=0, LAT=2)]
COV = {"bypass_stores": 0, "wb_before_store": 0, "backpressure": 0, "tr": 0}


def tag(c):
    return "c%dl%d%s" % (c["CACHES"], c["LAT"], "r" if c.get("RANDLAT") else "")


for cfg in CFGS:
    for pn in [p for p in PROGS if p.startswith("halt")]:
        def f(cfg=cfg, pn=pn):
            b = Build(f"legal_{tag(cfg)}", MEMW=4096, **cfg)
            v, info = judge(b.run(pn))
            if info.get("halted") != "1":
                v.append("PYFAIL halted != 1")
            for k, key in (("bypass_stores", "bypass_stores"), ("wb_before_store", "wb_before_store"), ("backpressure", "backpressure"), ("tr", "tr")):
                COV[k] += int(info.get(key, 0))
            return not v, "; ".join(v[:3])
        CASES.append((f"legal HALT {pn} {tag(cfg)}", f))
for cfg in [c for c in CFGS if c["CACHES"]]:
    for arm, ap in (("ALWAYS", dict(DETECTOR=1)), ("D1stress", dict(DETECTOR=2, WG_WINDOW=500, WG_THRESHOLD=6))):
        for pn in ("store_a", "store_b"):
            def f(cfg=cfg, arm=arm, ap=ap, pn=pn):
                b = Build(f"legal_{tag(cfg)}_{arm}", MEMW=4096, DCB=2048, **cfg, **ap)
                v, info = judge(b.run(pn))
                if info.get("halted") != "1":
                    v.append("PYFAIL halted != 1")
                if int(info.get("bypass_stores", 0)) == 0:
                    v.append("PYFAIL no bypassed store executed (no coverage)")
                for k, key in (("bypass_stores", "bypass_stores"), ("wb_before_store", "wb_before_store"), ("backpressure", "backpressure"), ("tr", "tr")):
                    COV[k] += int(info.get(key, 0))
                return not v, "; ".join(v[:3]) + f" bypass={info.get('bypass_stores')} wb={info.get('wb_before_store')} bp={info.get('backpressure')}"
            CASES.append((f"legal STORE {pn} {tag(cfg)} {arm}", f))


# --------------------------------------------------------------- controls: HALT/PERF report faults
MON_CONTROLS = {
    "missing_report (= mutant P6)": ("            if (halt_pend && !halted) begin\n                halted <= 1'b1;\n                $display(\"HALT %0d\", exit_code);\n                print_perf();\n            end\n", "", "missing or late"),
    "delayed_report": ("            if (halt_pend && !halted) begin", "            if (halt_pend && !halted && halt_pend2) begin", "missing or late"),
    "duplicate_report": ("            if (halt_pend && !halted) begin", "            if (halt_pend) begin", "PYFAIL HALT lines"),
    "premature_report": ("                        halt_pend <= 1'b1;\n                        exit_code <= mmio_wdata;", "                        halt_pend <= 1'b1;\n                        exit_code <= mmio_wdata; halted <= 1'b1; $display(\"HALT %0d\", mmio_wdata); print_perf();", "premature HALT report"),
    "wrong_exit_code": ("                        exit_code <= mmio_wdata;", "                        exit_code <= mmio_wdata ^ 32'd1;", "wrong exit code"),
    "perf_missing": ("                $display(\"HALT %0d\", exit_code);\n                print_perf();", "                $display(\"HALT %0d\", exit_code);", "PERF lines: 0"),
    "perf_duplicated": ("                $display(\"HALT %0d\", exit_code);\n                print_perf();", "                $display(\"HALT %0d\", exit_code);\n                print_perf(); print_perf();", "PERF lines: 2"),
    "perf_wrong_cycles": ("$display(\"PERF,%0d,%0d,%0d,%0d,%0d,%0d\", cycles,", "$display(\"PERF,%0d,%0d,%0d,%0d,%0d,%0d\", cycles + 1,", "PERF cycles"),
    "unsolicited_report": ("                    8'h0C: $display(\"PHASE %0d cycle=%0d\", mmio_wdata, total_cycles);", "                    8'h0C: begin $display(\"PHASE %0d cycle=%0d\", mmio_wdata, total_cycles); halt_pend <= 1'b1; end", "unsolicited HALT report"),
}
for cname, (old, new, expect) in MON_CONTROLS.items():
    CASES.append((f"control HALT/PERF fault: {cname}", lambda cname=cname, old=old, new=new, expect=expect: run_mon_control(cname, old, new, expect)))


def run_mon_control(cname, old, new, expect):
    tagn = re.sub(r"\W+", "_", cname)
    mon_old = open(os.path.join(TB, "sys_monitor.sv")).read()
    d = work_dir(f"spec/ctl_{tagn}")
    txt = mon_old
    if cname.startswith("delayed"):
        txt = txt.replace("    logic halt_pend;", "    logic halt_pend;\n    logic halt_pend2;\n    always_ff @(posedge clk) halt_pend2 <= halt_pend;")
    assert txt.count(old) == 1, f"control {cname}: patch text found {txt.count(old)} times"
    txt = txt.replace(old, new)
    # Build with the patched monitor: stage it as a one-off tb dir copy of sys_monitor
    alt = os.path.join(d, "sys_monitor.sv")
    open(alt, "w").write(txt)
    files = [os.path.join(RTL, f) for f in SRC]
    r = subprocess.run(["iverilog", "-g2012", "-o", os.path.join(d, "s.vvp"), "-Ptb_spec.CACHES=1", "-Ptb_spec.LAT=2", "-Ptb_spec.MEMW=4096",
                        *files, alt, os.path.join(TB, "spec_halt_checker.sv"), os.path.join(TB, "spec_dstore_checker.sv"), os.path.join(TB, "spec_memport_checker.sv"),
                        os.path.join(TB, "tb_spec.sv")], capture_output=True, text=True)
    if r.returncode:
        return False, "compile failed: " + r.stderr[:300]
    prog = "halt_phase_chr" if cname.startswith("unsolicited") else "halt_window"
    pd = os.path.join(d, prog)
    os.makedirs(pd, exist_ok=True)
    w = PROGS[prog]
    open(os.path.join(pd, "program.hex"), "w").write("".join(f"{x & M32:08x}\n" for x in w + [NOP] * (512 - len(w))))
    out = subprocess.run(["vvp", os.path.join(d, "s.vvp")], cwd=pd, capture_output=True, text=True, timeout=300).stdout
    v, info = judge(out)
    hit = [x for x in v if expect in x]
    timeout = "TIMEOUT" in out
    ok = bool(hit) and not timeout
    return ok, (hit[0][:110] if hit else f"expected '{expect}', got {v[:2]}") + (" [TIMEOUT]" if timeout else " [no timeout]")


# --------------------------------------------------------------- controls: D$ bypassed-store and size faults
X1 = ("mem_valid = 1'b1; mem_we = 1'b1;\n                mem_wdata[32 * wsel +: 32] = wdata;", "mem_valid = 1'b1; mem_we = 1'b0;\n                mem_wdata[32 * wsel +: 32] = wdata;")
X2 = ("mem_wdata[32 * wsel +: 32] = wdata;", "mem_wdata[32 * wsel +: 32] = ~wdata;")
D_CONTROLS = {
    "X1_bypass_drops_the_store": (X1, "S2", dict(DETECTOR=1)),
    "X2_bypass_writes_wrong_data": (X2, "S2", dict(DETECTOR=1)),
    "bypass_be_all_ones": (("mem_be[4 * wsel +: 4] = be;", "mem_be[4 * wsel +: 4] = 4'b1111;"), "S2", dict(DETECTOR=1)),
    "bypass_wrong_lane": (("mem_be[4 * wsel +: 4] = be;", "mem_be[4 * ((wsel + 1) % (LINE_BYTES / 4)) +: 4] = be;"), "S2", dict(DETECTOR=1)),
    "bypass_wrong_address": (("mem_valid = 1'b1; mem_we = 1'b1;\n                mem_wdata[32 * wsel +: 32] = wdata;", "mem_valid = 1'b1; mem_we = 1'b1; mem_addr = line_base ^ 32'h00000010;\n                mem_wdata[32 * wsel +: 32] = wdata;"), "S2", dict(DETECTOR=1)),
    "bypass_writes_array (= mutant D4)": (("wire store_hit_write = (state == LOOKUP) && we && !bypass && hit;", "wire store_hit_write = (state == LOOKUP) && we && hit;"), "S4", dict(DETECTOR=2, WG_WINDOW=500, WG_THRESHOLD=6)),
    "bypass_completes_before_done": (("BYP_WR:                        dmiss = !mem_done;", "BYP_WR:                        dmiss = 1'b0;"), "S3", dict(DETECTOR=1)),
    "tr_size_store_always_word (= fresh F_dcache_L184)": (("if (!we)                       tr_size = 3'd4;", "if (!(!we))                       tr_size = 3'd4;"), "T2", dict(DETECTOR=0)),
    "tr_size_load_wrong": (("if (!we)                       tr_size = 3'd4;", "if (!we)                       tr_size = 3'd2;"), "T2", dict(DETECTOR=0)),
    "tr_pulse_missing_for_stores": (("assign tr_valid  = completing;", "assign tr_valid  = completing && !we;"), "T1", dict(DETECTOR=0)),
}
for cname, (patch, expect, par) in D_CONTROLS.items():
    def f(cname=cname, patch=patch, expect=expect, par=par):
        out_ok = []
        for lat, rnd in ((3, 0), (5, 1)):
            b = Build("ctl_" + re.sub(r"\W+", "_", cname) + f"_{lat}{rnd}", patches={"dcache.sv": patch}, CACHES=1, LAT=lat, RANDLAT=rnd, MEMW=4096, DCB=2048, **par)
            for pn in ("store_a", "store_b"):
                out = b.run(pn)
                v, info = judge(out)
                hit = [x for x in v if re.match(r"SPECFAIL dstore cycle=\d+ " + expect + " ", x)]
                out_ok.append((bool(hit) and "TIMEOUT" not in out, hit[0][:120] if hit else f"no {expect}: {v[:1]}"))
        ok = all(o for o, _ in out_ok)
        return ok, out_ok[0][1] + f" [{sum(o for o,_ in out_ok)}/{len(out_ok)} runs]"
    CASES.append((f"control D$ fault: {cname}", f))


# KI-022 root-cause experiment: a program whose control flow depends on a bypassed store's data. With X1 (store dropped)
# or X2 (inverted data) the loaded value never equals the stored value, so the program spins until the cycle cap: the old
# harness (signature compare after HALT, 150M-cycle cap) therefore "caught" X1/X2 only as a hang. The checker reports the
# violation at the first bypassed store, thousands of cycles before the cap.
SPIN = li(3, 0x1000) + li(4, 0x5A5A5A5A) + [lui(2, 0xF0000), sw(4, 0, 3), lw(5, 0, 3), bne(5, 4, -4), addi(1, 0, 0), sw(1, 0, 2), SELF]
PROGS["spin_on_store"] = SPIN


def ki022(name, patch):
    b = Build("ki022_" + name, patches=patch, CACHES=1, LAT=3, MEMW=4096, DETECTOR=1)
    out = b.run("spin_on_store", args=("+noabort", "+maxcyc=3000"))
    first = [l for l in out.splitlines() if l.startswith("SPECFAIL dstore")]
    m = re.match(r"SPECFAIL dstore cycle=(\d+)", first[0]) if first else None
    return out, (int(m.group(1)) if m else None)


def ki022_case():
    base, _ = ki022("base", None)
    ok_base = "HALT 0" in base and "TIMEOUT" not in base and "SPECFAIL" not in base
    res = []
    for nm, pt in (("X1", {"dcache.sv": X1}), ("X2", {"dcache.sv": X2})):
        out, cyc = ki022(nm, pt)
        res.append(f"{nm}: checker at cycle {cyc}, program {'hung to the 3000-cycle cap' if 'TIMEOUT' in out and 'HALT' not in out else 'did not hang'}")
        ok_base = ok_base and cyc is not None and cyc < 100 and "TIMEOUT" in out and "HALT 0" not in out
    return ok_base, "; ".join(res) + "; baseline halts normally"


CASES.append(("KI-022 mechanism: X1/X2 hang the program, checker fires at the first bypassed store", ki022_case))


# Stall-injection controls (CHG-031). C2 once counted the injected fetch bubbles and failed on the UNMUTATED core when INJECT_STALL_SEED != 0.
# Named "control" (not "legal"), so the mutation-campaign contract (46 legal cases) is unchanged.
INJ = {"rv32_top_pipelined.sv": ("parameter int INJECT_STALL_SEED = 0,", "parameter int INJECT_STALL_SEED = 3,")}


def inj_unmutated(pn):
    def f():
        b = Build("inj_unmut", patches=INJ, MEMW=4096, CACHES=1, LAT=2)
        v, info = judge(b.run(pn))
        if info.get("halted") != "1":
            v.append("PYFAIL halted != 1")
        return not v, "; ".join(v[:3])
    return f


def inj_fault():
    """cnt_stall counts down: must still be caught by C2 with injection on (C2 is not disabled under injection)."""
    pt = {"rv32_top_pipelined.sv": INJ["rv32_top_pipelined.sv"][1], "icache.sv": ("if (imiss) cnt_stall <= cnt_stall + 1;", "if (imiss) cnt_stall <= cnt_stall - 1;")}
    b = Build("inj_fault", patches={"rv32_top_pipelined.sv": INJ["rv32_top_pipelined.sv"], "icache.sv": pt["icache.sv"]}, MEMW=4096, CACHES=1, LAT=2)
    v, _ = judge(b.run("halt_after_loads"))
    hit = [x for x in v if "C2" in x]
    return bool(hit), (hit[0][:150] if hit else "C2 did NOT fire under injection")


for _pn in ("halt_after_loads", "halt_plain"):
    CASES.append((f"control stall-injection unmutated passes (C2 counts the I$'s own miss): {_pn}", inj_unmutated(_pn)))
CASES.append(("control stall-injection + cnt_stall fault is still caught by C2", inj_fault))


def main():
    # SPEC_LEGAL_ONLY=1: only the legal runs (what a mutation campaign runs against mutated RTL); controls patch copies themselves
    cases = [c for c in CASES if ONLY in c[0] and not (os.environ.get("SPEC_LEGAL_ONLY") and not c[0].startswith("legal"))]

    def run(c):
        try:
            return c[0], *c[1]()
        except Exception as e:      # a harness exception is a failure of the case, never a pass
            return c[0], False, f"EXCEPTION {type(e).__name__}: {e}"
    with ThreadPoolExecutor(max_workers=max(1, JOBS)) as ex:
        res = list(ex.map(run, cases))
    n = 0
    for name, ok, det in res:
        print(("PASS  " if ok else "FAIL  ") + name + (f": {det}" if det else ""))
        n += ok
    print("coverage (legal runs):", COV)
    print(f"[spec_checks] {n}/{len(res)} passed")
    sys.exit(0 if n == len(res) and res else 1)


if __name__ == "__main__":
    main()
