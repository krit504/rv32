"""vx_guard_on_survivors.py: run the project's own UNMODIFIED guard unit test (tests/write_guard_test.py, via guard_mutants.run) against the
FRESH2 survivors that live in write_guard.sv. Question answered: does an existing checker examine the affected behaviour at all?
The mutation suite used for FRESH2 does not contain write_guard_test.py. Post-hoc analysis, not an evaluation."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard_mutants as G
plan = json.load(open(sys.argv[1]))["f2"]["selected"]
out = {}
for s in plan:
    if s["file"] != "write_guard.sv": continue
    r = G.run((s["id"], s["old"], s["new"]))
    out[s["id"]] = list(r)
    print(r[0], r[1], str(r[2])[:150], flush=True)
json.dump(out, open(sys.argv[2], "w"), indent=1)
