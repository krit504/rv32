#!/usr/bin/env python3
"""Negative controls for the demo runner. Each control must FAIL (nonzero) for its intended reason,
and the positive control must pass. Also demonstrates the old weakness (fixed 60-cycle wait, exit 0).

    python3 demo_selftest.py [--keep]
"""
import os, re, subprocess, sys, tempfile, shutil, subprocess as sp
HERE = os.path.dirname(os.path.abspath(__file__))
RUN = [sys.executable, os.path.join(HERE, "run_demo.py")]
tmp = tempfile.mkdtemp(prefix="rv32selftest_")
results = []

def good_image(name="good.hex"):
    p = os.path.join(tmp, name)
    subprocess.run([sys.executable, os.path.join(HERE, "encode.py"), p], check=True, stdout=subprocess.DEVNULL)
    return p

def lines(p): return open(p).read().split("\n")[:-1] if open(p).read().endswith("\n") else open(p).read().split("\n")

def variant(name, edit):
    src = lines(good_image(name + "_src.hex")); edit(src)
    p = os.path.join(tmp, name + ".hex"); open(p, "w").write("\n".join(src) + "\n"); return p

def control(name, args, want_rc_zero, reason=None, image=None):
    wd = os.path.join(tmp, "w_" + name)
    r = sp.run(RUN + args + (["--image", image] if image else []) + ["--workdir", wd], capture_output=True, text=True)
    log = open(os.path.join(wd, "run.log")).read() if os.path.exists(os.path.join(wd, "run.log")) else ""
    ok = (r.returncode == 0) if want_rc_zero else (r.returncode != 0 and (reason is None or re.search(reason, r.stdout + r.stderr + log)))
    results.append((name, ok, r.returncode, (r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else ""))

# positive controls
control("positive_default", [], True)
control("positive_nocache", ["--caches", "0"], True)

# 1 corrupted instruction (addi x1,x0,5 -> addi x1,x0,6): value mismatch, not a hang
control("corrupt_instruction", [], False, r"register_mismatch", variant("corrupt", lambda s: s.__setitem__(0, "00600093")))
# 2 missing completion: instr 8 becomes jal x0,0 (spin) => final instruction never retires => watchdog
control("missing_completion_spin", ["--watchdog", "3000"], False, r"watchdog_expired\(bound=3000 cycles, retired=9/27\)",
        variant("spin", lambda s: s.__setitem__(8, "0000006f")))
# 3 missing completion via too-small watchdog on a good image
control("watchdog_too_small", ["--watchdog", "40"], False, r"watchdog_expired")
# 4 missing image
control("missing_image", ["--image", os.path.join(tmp, "does_not_exist.hex")], False, r"missing_image")
# 5 unknown injected through a four-state image word
control("unknown_injection", [], False, r"unknown_state", variant("xinj", lambda s: s.__setitem__(5, "xxxxxxxx")))
# 6 truncated image (program-derived length must disagree with the expected program)
control("truncated_image", [], False, r"image_length_mismatch|retired_count_mismatch|register_mismatch", variant("trunc", lambda s: s.__delitem__(slice(24, None))))
# 7 missing checks: testbench copy with a shrunken check list
tbsrc = open(os.path.join(HERE, "tb_rv32i_pipelined.sv")).read()
tbp = os.path.join(tmp, "tb_short.sv"); open(tbp, "w").write(tbsrc.replace("localparam int NUM_CHECKS = 21;", "localparam int NUM_CHECKS = 20;"))
control("missing_checks", ["--tb", tbp], False, r"missing_checks")

# 8 old weakness: original testbench (git HEAD) at the default config exits 0 while printing FAIL lines
ORIG = os.path.join(HERE, "selftest_data", "tb_rv32i_pipelined.original.sv")  # verbatim copy of the pre-repair tb (git HEAD f88f3a19)
if os.path.isfile(ORIG):
    class old: returncode = 0; stdout = open(ORIG).read()
    otb = os.path.join(tmp, "tb_old.sv"); open(otb, "w").write(old.stdout)
    ow = os.path.join(tmp, "w_old"); os.makedirs(ow)
    subprocess.run([sys.executable, os.path.join(HERE, "encode.py"), os.path.join(ow, "program.hex")], check=True, stdout=subprocess.DEVNULL)
    from run_demo import CORE, TOP
    sp.run(["iverilog", "-g2012", "-s", TOP, "-o", os.path.join(ow, "o.vvp")] + [os.path.join(HERE, f) for f in CORE] + [otb], check=True, capture_output=True)
    r = sp.run(["vvp", os.path.join(ow, "o.vvp")], cwd=ow, capture_output=True, text=True)
    m = re.search(r"(\d+) PASS, (\d+) FAIL", r.stdout)
    results.append(("old_tb_weakness(exit0_with_FAIL)", r.returncode == 0 and m and int(m.group(2)) > 0, r.returncode, m.group(0) if m else "no summary"))
    # and the new runner, given the OLD testbench, must reject it (no DEMO_RESULT PASS line)
    control("runner_rejects_old_tb", ["--tb", otb], False, r"expected_exactly_one_pass_line_got_0|register_mismatch_lines")
else:
    results.append(("old_tb_weakness", False, -1, "original tb copy missing"))

# 9 failure propagates through a pipe under pipefail
r = sp.run(["bash", "-o", "pipefail", "-c", f"{' '.join(RUN)} --image /nonexistent.hex --workdir {tmp}/w_pipe | cat"], capture_output=True, text=True)
results.append(("pipefail_propagation", r.returncode != 0, r.returncode, ""))

bad = [r for r in results if not r[1]]
for n, ok, rc, last in results: print(f"{'OK  ' if ok else 'BAD '} {n:40s} rc={rc}  {last[:110]}")
print(f"SELFTEST {'PASS' if not bad else 'FAIL'} {len(results)-len(bad)}/{len(results)}")
if "--keep" not in sys.argv: shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if bad else 0)
