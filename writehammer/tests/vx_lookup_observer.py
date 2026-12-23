"""vx_lookup_observer.py: what observation would expose G_icache_L85 (cnt_lookup + 1 -> - 1)? An independent observer counts the cycles in which
u_icache.state == LOOKUP (enum value 0) from the waveform and compares it with the exported ic_cnt_lookup, exactly as C1/C2 do for cnt_miss/cnt_stall.
Run on baseline and mutant (store_a, LAT=3). Result: the exact LOOKUP-cycle relation is off by 3 even on the baseline (register/sampling alignment not worked out here), so only the weaker observer 'a free-running event counter never decreases' is demonstrated. Post-hoc; not part of the suite."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_checks as SC, vx_activation as VA
from vx_survivors import B2
site = [s for s in json.load(open(sys.argv[1]))["f2"]["selected"] if s["id"] == "G_icache_L85_ADD_SUB"][0]
res = {}
for nm, patches in (("baseline", None), ("mutant", {site["file"]: [(site["old"], site["new"])]})):
    b = B2("lookup_" + nm, patches, CACHES=1, LAT=3)
    vcd = os.path.join(sys.argv[2], nm + ".vcd")
    b.run("store_a", SC.store_prog_a(), vcd)
    v = VA.parse_vcd(vcd); os.remove(vcd)
    st, cnt = v["tb_spec.dut.g_dcache.u_caches.u_icache.state"], v["tb_spec.dut.ic_cnt_lookup"]
    end = max(t for t, _ in cnt)
    n = sum(VA.value_at(st, 10000 * k + 9000) == "0" for k in range(end // 10000 + 1))
    final = int(VA.value_at(cnt, end + 1), 2)
    vals = [int(x, 2) for _, x in cnt if set(x) <= set("01")]
    dec = next((i for i in range(1, len(vals)) if vals[i] < vals[i - 1]), None)
    res[nm] = {"monotonic_nondecreasing": dec is None, "first_decrease_index": dec, "cycles_state_LOOKUP_counted_from_waveform": n, "exported_ic_cnt_lookup_final": final, "equal_without_alignment (offset of 3 in the BASELINE: relation NOT established, only monotonicity is)": n == final}
    print(nm, res[nm])
json.dump(res, open(os.path.join(sys.argv[2], "lookup_observer.json"), "w"), indent=1)
