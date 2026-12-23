"""vx_fresh_extended.py: vx_fresh_mutants.py (unchanged generator/plan logic) with the independent specification checkers
(spec_checks legal runs) appended to the suite. Same arguments: gen|run --out DIR --partition P [--only IDS] [--exhaustive] [--tag T]."""
import argparse
import run_mutants_strict as R
import mutation_verdict as V
import vx_fresh_mutants as F

V.CONTRACTS["spec_checks"] = V.Contract("spec_checks", V._PT, 46)
R.SUITE.append(("spec_checks", ["tests/spec_checks.py"], {"SPEC_ONLY": "legal", "SPEC_LEGAL_ONLY": "1"}))

import os
if os.environ.get("VX_ONLY_SPEC"):       # mechanism experiments: run only the new checkers
    R.SUITE[:] = [t for t in R.SUITE if t[0] == "spec_checks"]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("--out", required=True)
    ap.add_argument("--partition", default="dev"); ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--exhaustive", action="store_true"); ap.add_argument("--tag", default=""); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    F.gen(a.out) if a.cmd == "gen" else F.run(a.partition, a.out, a.limit, a.only, a.exhaustive, a.tag)
