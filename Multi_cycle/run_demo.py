#!/usr/bin/env python3
"""Pipelined-core demo runner: build the full source set, run the 21-check regression, fail closed.

    python3 run_demo.py                                  # default: caches on, latency 10, forwarding on
    python3 run_demo.py --caches 0 --latency 3 --fwd 0 [--watchdog N] [--image FILE] [--workdir DIR] [--trace]

Pass requires ALL of: vvp exit 0, exactly one "DEMO_RESULT PASS checks=21/21" line, no
"DEMO_RESULT FAIL" line, no FAIL register line. Anything else (missing image, compile error,
watchdog, X/Z, mismatch, truncated output) exits nonzero. Runs in its own work directory so
program.hex in the source tree is never overwritten.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# Complete source set. The testbench is the last entry; top is tb_rv32_top_pipelined.
CORE = ("rv32i_pipelined.sv f_d_reg.sv d_e_reg.sv e_m_reg.sv m_w_reg.sv control_unit.sv main_decoder.sv "
        "alu_decoder.sv ALU.sv immediate_generator.sv pc.sv regfile.sv imem.sv dmem.sv hazard_unit.sv "
        "icache.sv dcache.sv backing_mem.sv").split()
TB = "tb_rv32i_pipelined.sv"
TOP = "tb_rv32_top_pipelined"


def run(a):
    work = a.workdir or tempfile.mkdtemp(prefix="rv32demo_")
    os.makedirs(work, exist_ok=True)
    img = os.path.join(work, "program.hex")
    if a.image:
        if not os.path.isfile(a.image):
            # keep going on purpose: a missing image must be caught by the testbench, not skipped here
            if os.path.exists(img): os.remove(img)
        else:
            shutil.copy(a.image, img)
    else:
        subprocess.run([sys.executable, os.path.join(HERE, "encode.py"), img], check=True, stdout=subprocess.DEVNULL)
    vvp = os.path.join(work, "demo.vvp")
    P = f"-P{TOP}."
    tbf = os.path.join(HERE, a.tb or TB)
    # a legacy testbench without parameters (the pre-repair one) is compiled as-is, so the runner can be shown rejecting it
    params = [f"{P}FORWARDING={a.fwd}", f"{P}CACHES_ON={a.caches}", f"{P}MEM_LATENCY={a.latency}",
              f"{P}WATCHDOG={a.watchdog}"] if "parameter int WATCHDOG" in open(tbf).read() else []
    cmd = ["iverilog", "-g2012", "-s", TOP, "-o", vvp] + params + [os.path.join(HERE, f) for f in CORE] + [tbf]
    c = subprocess.run(cmd, capture_output=True, text=True)
    if c.returncode != 0:
        print("DEMO_RUNNER FAIL reason=compile_error\n" + c.stderr, file=sys.stderr); return 2
    r = subprocess.run(["vvp", vvp] + (["+TRACE"] if a.trace else []), cwd=work, capture_output=True, text=True)
    out = r.stdout + r.stderr
    open(os.path.join(work, "run.log"), "w").write(out)
    passes = re.findall(r"^DEMO_RESULT PASS checks=21/21 retired=(\d+) cycles=(\d+)", out, re.M)
    fails = re.findall(r"^DEMO_RESULT FAIL reason=(\S+)", out, re.M)
    reg_fail = re.findall(r"^FAIL\s+x\d+", out, re.M)
    why = None
    if r.returncode != 0: why = f"vvp_exit_{r.returncode}" + (f" ({fails[0]})" if fails else "")
    elif fails: why = "tb_reported_fail:" + fails[0]
    elif reg_fail: why = "register_mismatch_lines"
    elif len(passes) != 1: why = f"expected_exactly_one_pass_line_got_{len(passes)}"
    if why:
        print(f"DEMO_RUNNER FAIL reason={why} fwd={a.fwd} caches={a.caches} latency={a.latency} workdir={work}")
        return 1
    print(f"DEMO_RUNNER PASS checks=21/21 retired={passes[0][0]} cycles={passes[0][1]} fwd={a.fwd} caches={a.caches} latency={a.latency} workdir={work}")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fwd", type=int, default=1, choices=(0, 1))
    p.add_argument("--caches", type=int, default=1, choices=(0, 1))
    p.add_argument("--latency", type=int, default=10)
    p.add_argument("--watchdog", type=int, default=20000)
    p.add_argument("--image"); p.add_argument("--workdir"); p.add_argument("--tb")
    p.add_argument("--trace", action="store_true")
    sys.exit(run(p.parse_args()))
