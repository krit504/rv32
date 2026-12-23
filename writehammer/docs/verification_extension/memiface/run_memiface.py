#!/usr/bin/env python3
"""run_memiface.py: external-observer study of the mem_model interface (Part 4, simulation side).

Usage: python3 run_memiface.py --rtl DIR_WITH_mem_model.sv --out WORKDIR [--quick]
For each variant (correct, deliberately modified) x configuration (fixed latency 1/2/3/10, random latency, reset while
busy) x scenario (simultaneous requests, repeated stalls / starved I request, back-to-back, idle gaps, random stress):
  1. compile tb_memiface.sv with the variant, run it, log visible + ground-truth records per cycle;
  2. feed ONLY the visible records to observer.py (policy-aware stateful observer) and to a STATELESS observer
     (per-cycle rules only: no outstanding/owner memory);
  3. compare the observer's inferred acceptance/owner to the independently recorded ready pulses (ground truth).
Writes results.json and prints a table. Variants are applied as exact-once text patches to mem_model.sv.
"""
import argparse, hashlib, json, os, random, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import observer as O

HERE = os.path.dirname(os.path.abspath(__file__))

M2 = ("wire take_d = (state == IDLE) && d_valid;\n    wire take_i = (state == IDLE) && !d_valid && i_valid;",
      "wire take_i = (state == IDLE) && i_valid;\n    wire take_d = (state == IDLE) && !i_valid && d_valid;")
LAZY = [
    ("wire take_d = (state == IDLE) && d_valid;\n    wire take_i = (state == IDLE) && !d_valid && i_valid;",
     "logic pend, pend_d;\n    logic [3:0] iw;\n"
     "    wire arrive = (state == IDLE) && !pend && (d_valid || i_valid);\n"
     "    wire take_d = (state == IDLE) && pend && pend_d;\n    wire take_i = (state == IDLE) && pend && !pend_d;"),
    ("            state <= IDLE;\n            cnt <= '0;", "            state <= IDLE; pend <= 1'b0; pend_d <= 1'b0;\n            cnt <= '0;"),
    ("            lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};",
     "            lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};\n"
     "            if (arrive) begin pend <= 1'b1; pend_d <= d_valid; end\n            if (take_d || take_i) pend <= 1'b0;"),
    ("cnt <= lat_new - 1'b1;", "cnt <= (lat_new >= 2) ? lat_new - 2 : '0;"),
]
AGE = [
    ("wire take_d = (state == IDLE) && d_valid;\n    wire take_i = (state == IDLE) && !d_valid && i_valid;",
     "logic [3:0] iw;\n    wire aged = (iw >= 4'd2);\n"
     "    wire take_d = (state == IDLE) && d_valid && !(i_valid && aged);\n    wire take_i = (state == IDLE) && i_valid && (!d_valid || aged);"),
    ("            state <= IDLE;\n            cnt <= '0;", "            state <= IDLE; iw <= '0;\n            cnt <= '0;"),
    ("            lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};",
     "            lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};\n"
     "            if (take_i || !i_valid) iw <= '0; else if (i_valid && iw != 4'd15) iw <= iw + 1'b1;"),
]
VARIANTS = {
    "V0_correct": [],
    "V1_lazy_accept_hidden": LAZY,            # ready (actual acceptance) one cycle late; done times unchanged for L>=2
    "V2_prio_swap": [M2],                     # = M2_icache_priority
    "V3_age_priority_I_after_2": AGE,         # deviates from D-priority only after the I request waited >= 2 cycles
    "V4_latency_late": [("cnt <= lat_new - 1'b1;", "cnt <= lat_new;")],                              # = M1 (visible error control)
    "V5_done_swapped_ports": [("assign i_done = done_now && !sel_d;\n    assign d_done = done_now && sel_d;",
                               "assign i_done = done_now && sel_d;\n    assign d_done = done_now && !sel_d;")],
    "V6_i_done_missing_high_lines": [("assign i_done = done_now && !sel_d;", "assign i_done = done_now && !sel_d && !addr_q[8];")],
    "V7_latency_early": [("cnt <= lat_new - 1'b1;", "cnt <= (lat_new >= 2) ? lat_new - 2 : '0;")],
}
CONFIGS = [  # (name, LAT, RANDOM, SEED, RST_AT)
    ("fixed1", 1, 0, 5, -1), ("fixed2", 2, 0, 5, -1), ("fixed3", 3, 0, 5, -1), ("fixed10", 10, 0, 5, -1),
    ("rand3_s5", 3, 1, 5, -1), ("rand3_s9", 3, 1, 9, -1), ("rand10_s5", 10, 1, 5, -1),
    ("fixed3_reset_busy", 3, 0, 5, 13), ("rand3_reset_busy", 3, 1, 5, 13),
]


def scenarios(quick):
    S = {}
    S["simultaneous"] = ["I 3 1", "D 3 0 2"]
    S["simultaneous_then_again"] = ["I 3 1", "I 0 2", "D 3 0 2", "D 0 1 3"]
    S["starved_I_behind_D_stream"] = ["I 3 1"] + [f"D {0 if k else 3} {k % 2} {k + 2}" for k in range(8)]
    S["back_to_back_alternating"] = [f"I {0 if k else 3} {k}" for k in range(4)] + [f"D {0 if k else 3} 0 {k}" for k in range(4)]
    S["idle_gaps"] = ["I 3 1", "D 8 0 2", "I 20 3", "D 1 1 4", "I 5 5", "D 30 0 6"]
    for sd in range(1, (5 if quick else 21)):
        r = random.Random(sd)
        L = []
        for _ in range(r.randint(4, 8)): L.append(f"I {r.choice([0,0,1,2,5,12])} {r.randint(0,31)}")
        for _ in range(r.randint(4, 8)): L.append(f"D {r.choice([0,0,1,2,5,12])} {r.randint(0,1)} {r.randint(0,31)}")
        S[f"random_{sd}"] = L
    return S


def apply(src, edits):
    for old, new in edits:
        assert src.count(old) == 1, f"patch text found {src.count(old)} times: {old[:60]!r}"
        src = src.replace(old, new)
    return src


def stateless(vis, lat, random_mode):
    """Per-cycle rules only, no memory of outstanding requests: done on a port needs that port's valid; no two dones."""
    v = []
    for r in vis:
        if not r["rst_n"]: continue
        if r["i_done"] and not r["i_valid"]: v.append(("DONE_WITHOUT_VALID_I", r["cyc"]))
        if r["d_done"] and not r["d_valid"]: v.append(("DONE_WITHOUT_VALID_D", r["cyc"]))
        if r["i_done"] and r["d_done"]: v.append(("TWO_DONES", r["cyc"]))
    return v


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rtl", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--quick", action="store_true"); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    base_src = open(os.path.join(a.rtl, "mem_model.sv")).read()
    scen = scenarios(a.quick)
    results = []
    for vname, edits in VARIANTS.items():
        vdir = os.path.join(a.out, vname); os.makedirs(vdir, exist_ok=True)
        src = apply(base_src, edits)
        vsrc = os.path.join(vdir, "mem_model.sv"); open(vsrc, "w").write(src)
        for cname, lat, rnd, seed, rst_at in CONFIGS:
            exe = os.path.join(vdir, f"{cname}.vvp")
            cmd = ["iverilog", "-g2012", "-s", "tb_memiface", "-o", exe, f"-Ptb_memiface.LAT={lat}", f"-Ptb_memiface.RANDOM={rnd}",
                   f"-Ptb_memiface.SEED={seed}", f"-Ptb_memiface.RST_AT={rst_at}", "-Ptb_memiface.NCYC=260",
                   os.path.join(HERE, "tb_memiface.sv"), vsrc]
            c = subprocess.run(cmd, capture_output=True, text=True)
            if c.returncode: raise SystemExit(f"compile failed {vname}/{cname}: {c.stderr[:300]}")
            for sname, lines in scen.items():
                wd = os.path.join(vdir, f"{cname}__{sname}"); os.makedirs(wd, exist_ok=True)
                open(os.path.join(wd, "scenario.txt"), "w").write("\n".join(lines) + "\n")
                r = subprocess.run(["vvp", exe], cwd=wd, capture_output=True, text=True, timeout=120)
                open(os.path.join(wd, "trace.log"), "w").write(r.stdout)
                vis, gt = O.parse(r.stdout.splitlines())
                ok_run = r.returncode == 0 and "END " in r.stdout and len(vis) > 200
                viol, txs = O.observe(vis, lat, bool(rnd))
                dut_viol = [x for x in viol if not x[0].startswith("STIMULUS")]
                stim_viol = [x for x in viol if x[0].startswith("STIMULUS")]
                sv = stateless(vis, lat, bool(rnd))
                truth = O.truth_transactions(vis, gt)
                inferred = [(t[0], t[1]) for t in txs]
                # compare inferred acceptances (only completed transactions) with the ready pulses
                truth_set = set(truth)
                hidden = [t for t in inferred if t not in truth_set]
                lats = []
                done_by_acc = {}
                for acc, own, dn in txs: done_by_acc[acc] = dn
                for cyc, own in truth:
                    if cyc in done_by_acc: lats.append(done_by_acc[cyc] - cyc)
                results.append(dict(variant=vname, config=cname, scenario=sname, ran=ok_run, n_cycles=len(vis),
                                    first_violation=(dut_viol[0] if dut_viol else None), n_violations=len(dut_viol),
                                    violation_kinds=sorted({x[0] for x in dut_viol}), stimulus_violations=len(stim_viol),
                                    stateless_first=(sv[0] if sv else None),
                                    n_true_accepts=len(truth), n_inferred=len(inferred),
                                    inferred_not_in_truth=hidden[:5], n_inferred_not_in_truth=len(hidden),
                                    latencies_seen=sorted(set(lats)),
                                    first_truth_vs_inferred_divergence=(hidden[0] if hidden else None),
                                    trace=os.path.join(wd, "trace.log"), trace_sha256=hashlib.sha256(r.stdout.encode()).hexdigest()))
    json.dump(results, open(os.path.join(a.out, "results.json"), "w"), indent=1)
    # summary per variant x config
    print(f"{'variant':30s} {'config':20s} runs ok  observer-detects  stateless-detects  inferred!=ready")
    for vname in VARIANTS:
        for cname, *_ in CONFIGS:
            rs = [r for r in results if r["variant"] == vname and r["config"] == cname]
            print(f"{vname:30s} {cname:20s} {sum(r['ran'] for r in rs):2d}/{len(rs):2d}   {sum(r['n_violations'] > 0 for r in rs):3d}/{len(rs):2d}          "
                  f"{sum(r['stateless_first'] is not None for r in rs):3d}/{len(rs):2d}         {sum(r['n_inferred_not_in_truth'] > 0 for r in rs):3d}/{len(rs):2d}")
    return 0 if all(r["ran"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
