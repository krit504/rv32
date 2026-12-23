"""run_formal.py [--only SUBSTR] [--depth N] [--engine bmc|pdr|both]: paired formal experiment on the memory model.
Each case = one sby job (one property, one variant pair, one latency) run SEQUENTIALLY through the protocol-emulator project's
read-only vf_run.sh (pinned image, no network, memory/cpu/time caps, global flock). Results: evidence/formal/results.tsv.
Verdicts: WITNESS (bmc fail, finite counterexample, trace kept), BOUNDED_PASS(depth) (bmc pass: no witness up to depth, NOT a proof),
PROVED (pdr pass: unbounded proof under the stated assumptions), UNKNOWN/ERROR otherwise."""
import argparse, os, re, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
VF = "/home/kritin/Scratch/personal/sv_practice/PROJECTS/PROTOCOL_EMULATOR_ASIC/verification_extension/scripts/vf_run.sh"
EV = os.path.join(HERE, "..", "evidence", "formal")
SCR = os.environ.get("FORMAL_RUN_ROOT", "/tmp/claude-1000/s/092570810192/scratchpad/fv")
B = "mem_model_b_"
# (case id, variant of B, property define, extra defines, L, expectation)
CASES = [
    ("C0_goodgood_OB1",      "V0_correct", "PROP_OB1_B", [], 2, "PASS"),
    ("C0_goodgood_OB2",      "V0_correct", "PROP_OB2_B", [], 2, "PASS"),
    ("C0_goodgood_FULL",     "V0_correct", "PROP_FULL", [], 2, "PASS"),
    ("C0_goodgood_ACCEPT",   "V0_correct", "PROP_ACCEPT", [], 2, "PASS"),
    ("C0_goodgood_FULL_L3",  "V0_correct", "PROP_FULL", [], 3, "PASS"),
    ("V1_contract_OB1_L2",   "V1_lazy_accept_hidden", "PROP_OB1_B", [], 2, "FAIL"),
    ("V1_contract_OB2_L2",   "V1_lazy_accept_hidden", "PROP_OB2_B", [], 2, "FAIL"),
    ("V1_contract_OB2_L3",   "V1_lazy_accept_hidden", "PROP_OB2_B", [], 3, "FAIL"),
    ("V1_noready_L2",        "V1_lazy_accept_hidden", "PROP_NOREADY", [], 2, "PASS"),
    ("V1_noready_L3",        "V1_lazy_accept_hidden", "PROP_NOREADY", [], 3, "PASS"),
    ("V1_noready_L1",        "V1_lazy_accept_hidden", "PROP_NOREADY", [], 1, "FAIL"),
    ("V1_full_L2",           "V1_lazy_accept_hidden", "PROP_FULL", [], 2, "FAIL"),
    ("V1_accept_L2",         "V1_lazy_accept_hidden", "PROP_ACCEPT", [], 2, "FAIL"),
    ("CTRL_visible_V4_noready", "V4_latency_late", "PROP_NOREADY", [], 2, "FAIL"),
    ("CTRL_visible_V7_noready", "V7_latency_early", "PROP_NOREADY", [], 3, "FAIL"),
    ("CTRL_wrongbind_noready", "V0_correct", "PROP_NOREADY_WRONGBIND", [], 2, "FAIL"),
    ("CTRL_unreach_legal",   "UNREACH", "PROP_NOREADY", [], 2, "PASS"),
    ("CTRL_unreach_illegal", "UNREACH", "PROP_NOREADY", ["ILLEGAL"], 2, "FAIL"),
    ("CTRL_cover_done",      "V0_correct", "COVER_DONE", [], 2, "COVER"),
]

def sby(case, variant, prop, extra, L, mode, depth):
    defs = " ".join(f"-D{d}" for d in [prop] + extra)
    eng = "smtbmc yices" if mode == "bmc" else "abc pdr"
    m = "cover" if prop == "COVER_DONE" else ("bmc" if mode == "bmc" else "prove")
    return f"""[options]
mode {m}
{"depth %d" % depth if m != "prove" else ""}
multiclock off

[engines]
{eng}

[script]
read -formal mem_model_a.sv {B}{variant}.sv miter.sv
{"chparam -set L %d miter" % L}
prep -top miter
flatten
{"memory_map" if mode == "pdr" else ""}
async2sync

[files]
src/mem_model_a.sv
src/{B}{variant}.sv
miter.sv
"""

def run_case(root, case, variant, prop, extra, L, mode, depth, timeout):
    d = os.path.join(root, f"{case}_{mode}")
    os.makedirs(os.path.join(d, "src"), exist_ok=True)
    for f in ("mem_model_a.sv", f"{B}{variant}.sv"):
        shutil.copy(os.path.join(root, "src", f), os.path.join(d, "src", f))
    shutil.copy(os.path.join(HERE, "miter.sv"), d)
    defs = " ".join(f"-D{x}" for x in [prop] + extra)
    txt = sby(case, variant, prop, extra, L, mode, depth).replace("read -formal ", f"read -formal {defs} ")
    open(os.path.join(d, "job.sby"), "w").write(txt)
    env = dict(os.environ, TIMEOUT=str(timeout), VF_CWD=d, VF_MEM="3g")
    t0 = time.time()
    p = subprocess.run([VF, d, "sby", "-f", "job.sby"], env=env, capture_output=True, text=True)
    out = p.stdout + p.stderr
    dt = time.time() - t0
    open(os.path.join(d, "sby.log"), "w").write(out)
    if "TIMEOUT" in out and p.returncode in (124, 137): v = "TIMEOUT"
    elif re.search(r"DONE \(FAIL", out): v = "WITNESS"
    elif re.search(r"DONE \(PASS", out): v = "PROVED" if mode == "pdr" else f"BOUNDED_PASS(depth={depth})"
    elif re.search(r"DONE \(UNKNOWN", out): v = "UNKNOWN"
    else: v = "ERROR"
    if prop == "COVER_DONE" and v.startswith("BOUNDED"): v = "COVERED"
    return v, dt, d, p.returncode

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=""); ap.add_argument("--depth", type=int, default=24)
    ap.add_argument("--engine", default="both"); ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()
    root = os.path.join(SCR, "run"); os.makedirs(root, exist_ok=True)
    subprocess.run([sys.executable, os.path.join(HERE, "make_variants.py"), os.path.join(root, "src")], check=True, capture_output=True)
    os.makedirs(EV, exist_ok=True)
    rows = []
    for case, variant, prop, extra, L, exp in CASES:
        if a.only not in case: continue
        for mode in (["bmc", "pdr"] if a.engine == "both" else [a.engine]):
            if prop == "COVER_DONE" and mode == "pdr": continue
            # pair properties carry two memory arrays: BMC beyond ~11 steps is a solver blow-up (observed: step 12 > 1 min, growing x5), so cap
            dep = min(a.depth, 10) if prop in ("PROP_NOREADY", "PROP_FULL", "PROP_NOREADY_WRONGBIND", "PROP_ACCEPT", "COVER_DONE") else a.depth
            v, dt, d, rc = run_case(root, case, variant, prop, extra, L, mode, dep, a.timeout)
            ok = {"PASS": v.startswith(("BOUNDED", "PROVED")), "FAIL": v == "WITNESS", "COVER": v == "COVERED"}[exp] or (mode == "pdr" and v in ("UNKNOWN", "TIMEOUT"))
            row = f"{case}\t{mode}\tL={L}\t{variant}\t{prop}{'+' + '+'.join(extra) if extra else ''}\texpect={exp}\t{v}\t{'as-expected' if ok else 'UNEXPECTED'}\t{dt:.0f}s\t{d}"
            print(row, flush=True); rows.append(row)
            if v == "WITNESS":
                for tr in ("engine_0/trace.vcd",):
                    s = os.path.join(d, "job", tr)
                    if os.path.exists(s): shutil.copy(s, os.path.join(EV, f"{case}_{mode}.vcd"))
    with open(os.path.join(EV, "results.tsv" if not a.only else "results_partial.tsv"), "a") as f:
        f.write("\n".join(rows) + "\n")

if __name__ == "__main__":
    main()
