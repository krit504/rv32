"""replay_all.py: for every formal WITNESS of the matrix, replay the sby counterexample on the concrete RTL (replay.py) and compare the
first divergence step with the step at which the formal engine reported the assertion failure. Writes evidence/formal/replay_results.tsv.
Controls that are EXPECTED to have no witness are not replayed. Replay property: contract witnesses (OB1/OB2) use PROP_FULL (ready or done
differs from the unmodified model), the others the property of the case."""
import glob, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_formal as RF
EV = RF.EV
root = os.path.join(RF.SCR, "run")
rows = []
for case, variant, prop, extra, L, exp in RF.CASES:
    if exp != "FAIL" or "ILLEGAL" in extra or prop == "PROP_NOREADY_WRONGBIND": continue   # wrongbind / illegal-input witnesses are not valid replays on the legal model pair
    for mode in ("bmc", "pdr"):
        d = os.path.join(root, f"{case}_{mode}")
        vcd = os.path.join(EV, f"{case}_{mode}.vcd")
        if not os.path.exists(vcd): continue
        lf = open(os.path.join(d, "job", "engine_0", "logfile.txt")).read() if mode == "bmc" else ""
        m = re.findall(r"in step (\d+)", lf)
        fstep = m[-1] if m else "n/a(pdr: trace depth)"
        rp = {"PROP_OB1_B": "PROP_FULL", "PROP_OB2_B": "PROP_FULL"}.get(prop, prop)
        r = subprocess.run([sys.executable, os.path.join(HERE, "replay.py"), vcd, variant, str(L), "--prop", rp], capture_output=True, text=True,
                           env=dict(os.environ, REPLAY_ROOT=os.environ.get("REPLAY_ROOT", RF.SCR)))
        mm = re.search(r"first_divergence_step=(-?\d+) of (\d+)", r.stdout)
        rows.append(f"{case}\t{mode}\tformal_fail_step={fstep}\treplay_first_divergence={mm.group(1) if mm else 'ERR'}\ttrace_steps={mm.group(2) if mm else 'ERR'}\t{(re.search(r"B_first_accept_step=.*", r.stdout) or [""])[0] if "B_first" in r.stdout else ""}\t{'CONFIRMED_ON_RTL' if r.returncode == 0 else 'NOT_REPRODUCED'}")
        print(rows[-1], flush=True)
open(os.path.join(EV, "replay_results.tsv"), "w").write("\n".join(rows) + "\n")
