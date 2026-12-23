"""vx_cache_experiment.py: D$ residency vs forced-eviction experiment for D1, D2, D7 (verification_extension, Part 3).

Usage: python3 tests/vx_cache_experiment.py --out DIR     (needs RTL_DIR-free: patches copies of rtl/ itself)
ONE fixed program, window (0x1000..0x10FF touched; conflict lines at +0x800), seed and latency per row; only the D$ size
changes (DCB 2048: the +0x800 lines conflict -> eviction; DCB 8192: all resident).  Program steps: sw (dirty), sb partial store
on the dirty line, a second dirty line, a CLEAN line fill, conflicting loads (dirty + clean victims), reload word / byte of the
dirty lines.  Variant "flush" additionally loads +0x2000 aliases (conflict at every tested size) so every dirty line is written
back, making MEMHASH a view of committed memory.
Per row: REGHASH, selected regs, MEMHASH (architectural: D$ dirty data overlaid via dbg_word), counters dc_wb/dc_fill/dc_miss
(from CACHEWIN), whether the signature equals the unmutated core's at the SAME size/latency (detected = differs).
Limits: counters are the RTL's own cnt_* (completed write-backs), not an independent count of accepted requests; the committed
memory is observed only after the flush variant, not as a raw array read.
"""
import argparse, json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import *   # noqa
from paths import ROOT, RTL, TB, CORE_RTL
from run_mutants_strict import apply
from mutants.dcache_mutants import MUTANTS

M = {m[0]: m for m in MUTANTS}
NAMES = ["D1_store_hit_not_dirty", "D2_dirty_victim_not_written_back", "D7_writeback_to_wrong_address"]


def program(flush):
    p = [lui(1, 0xF0000), lui(31, 1),                       # x31 = 0x1000 window base
         lui(2, 0xA5A5A), addi(2, 2, 0x5A5),                # x2 pattern
         sw(2, 0, 31), addi(3, 0, 0x7E), sb(3, 1, 31),      # dirty word + partial store on it
         sw(2, 0x40, 31),                                   # second dirty line (0x1040)
         lw(4, 0x100, 31),                                  # clean fill (0x1100)
         lui(30, 0), addi(30, 30, 0x7FF), addi(30, 30, 1),   # x30 = 0x800
         add(30, 30, 31),                                   # x30 = 0x1800 (alias of 0x1000 in a 2 KiB cache)
         lw(5, 0, 30), lw(6, 0x40, 30), lw(7, 0x100, 30),   # evict dirty, dirty, clean victims (2 KiB) / plain fills (8 KiB)
         lw(8, 0, 31), lw(9, 0x40, 31), lbu(10, 1, 31)]     # reload the dirty lines and the partially stored byte
    if flush:
        p += [lui(29, 2), add(29, 29, 31), lw(11, 0, 29), lw(12, 0x40, 29), lw(13, 0x100, 29)]   # +0x2000 aliases
    p += [addi(26, 0, 0), sw(26, 0, 1)]                 # halt, exit code 0 (x26 = 0)
    return p


def build_run(rtl_dir, work, flush, dcb, lat, randlat):
    os.makedirs(work, exist_ok=True)
    w = program(flush)
    open(os.path.join(work, "program.hex"), "w").write("".join(f"{x & 0xFFFFFFFF:08x}\n" for x in w + [NOP] * (256 - len(w))))
    srcs = [os.path.join(rtl_dir, os.path.basename(f)) for f in CORE_RTL]
    cmd = ["iverilog", "-g2012", "-o", os.path.join(work, "p.vvp"), "-Ptb_prog.CACHES=1", f"-Ptb_prog.LAT={lat}",
           f"-Ptb_prog.RANDLAT={randlat}", "-Ptb_prog.MEM_SEED=7", f"-Ptb_prog.DCB={dcb}", "-Ptb_prog.MEMW=16384",
           "-Ptb_prog.HASH=1", "-Ptb_prog.MAXCYC=200000"] + srcs + [os.path.join(TB, "sys_monitor.sv"), os.path.join(TB, "tb_prog.sv")]
    c = subprocess.run(cmd, capture_output=True, text=True)
    if c.returncode:
        return {"error": "compile: " + c.stderr[-200:]}
    r = subprocess.run(["vvp", "p.vvp"], cwd=work, capture_output=True, text=True, timeout=300)
    o = r.stdout
    g = lambda pat: (re.search(pat, o).group(1) if re.search(pat, o) else None)
    cw = re.search(r"CACHEWIN .*dc_miss=(\d+) dc_fill=(\d+) dc_wb=(\d+)", o)
    regs = {int(m.group(1)): m.group(2) for m in re.finditer(r"^REG (\d+) (\w+)", o, re.M)}
    return {"halt": g(r"^HALT (\d+)"), "timeout": "TIMEOUT" in o, "reghash": g(r"REGHASH (\w+)"), "memhash": g(r"MEMHASH (\w+)"),
            "x8": regs.get(8), "x9": regs.get(9), "x10": regs.get(10), "dc_miss": cw and int(cw.group(1)), "dc_fill": cw and int(cw.group(2)),
            "dc_wb": cw and int(cw.group(3)), "rc": r.returncode}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
    rows = []
    rtls = {"BASE": RTL}
    for n in NAMES:
        d = os.path.join(a.out, "rtl_" + n); shutil.rmtree(d, ignore_errors=True); shutil.copytree(RTL, d)
        err = apply(d, [(M[n][1], M[n][2], M[n][3])])[1]
        assert not err, err
        rtls[n] = d
    for flush in (False, True):
        for dcb in (2048, 8192):
            for lat, rl in ((1, 0), (10, 0), (5, 1)):
                base = None
                for name, d in rtls.items():
                    res = build_run(d, os.path.join(a.out, f"w_{name}_f{int(flush)}_d{dcb}_l{lat}_r{rl}"), flush, dcb, lat, rl)
                    res.update(variant=name, flush=flush, dcb=dcb, lat=lat, randlat=rl)
                    if name == "BASE": base = res
                    else: res["detected"] = (res.get("reghash"), res.get("memhash")) != (base.get("reghash"), base.get("memhash"))
                    rows.append(res)
    json.dump(rows, open(os.path.join(a.out, "results.json"), "w"), indent=1)
    print("variant                          flush dcb  lat rl  wb fill miss  reg-diff mem-diff detected")
    bases = {(r["flush"], r["dcb"], r["lat"], r["randlat"]): r for r in rows if r["variant"] == "BASE"}
    for r in rows:
        b = bases[(r["flush"], r["dcb"], r["lat"], r["randlat"])]
        print(f"{r['variant']:32s} {int(r['flush'])}  {r['dcb']:5d} {r['lat']:3d} {r['randlat']}  {r.get('dc_wb')!s:3s} {r.get('dc_fill')!s:3s} {r.get('dc_miss')!s:3s}  "
              f"{r.get('reghash') != b.get('reghash')!s:8s} {r.get('memhash') != b.get('memhash')!s:8s} {r.get('detected', '-')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
