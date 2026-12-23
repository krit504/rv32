"""observer.py: cycle-level EXTERNAL observer of the mem_model interface.

Inputs (visible only): per cycle `rst_n`, i_valid/i_addr, d_valid/d_we/d_addr, i_done, d_done (+ completed read data).
It never sees `ready`, the memory's state or its transaction log. Declared policy it checks (rtl/mem_model.sv header):
  * one request in flight; a request is accepted in the first cycle the memory is idle with valid high
    (idle = reset, or the cycle after a done pulse); when both valid in that cycle the D port wins; non-preemptive;
  * `done` is a one-cycle pulse on the owner's port, LATENCY cycles after acceptance (acceptance cycle = cycle 0):
    fixed mode exactly LAT; random mode in [1, 2*LAT-1];
  * masters hold valid and fields until done (no cancellation; a violation is a STIMULUS error, not a DUT error);
  * NO fairness bound: an I request may wait forever behind D traffic; waiting-for-grant is not a violation.
Sampling: every record is the PRE-edge sample (the values in the cycle that ends at the rising edge).
Inference: acceptance cycle and owner are INFERRED from the history (idle + valid + policy), not read from ready.
Output: list of violations (kind, cycle, detail) and the inferred transactions [(accept_cycle, owner, done_cycle)].
"""
import re

LINE = re.compile(r"^V (\d+) ([01]) \| ([01]) (\d+) ([01]) ([01]) (\d+) \| ([01]) ([01]) ([0-9a-f]+) \|\| G ([01]) ([01]) (\d+) ([01x])")


def parse(lines):
    """Split a tb log into (visible records, ground-truth records). Only `vis` may be handed to the observer."""
    vis, gt = [], []
    for ln in lines:
        m = LINE.match(ln)
        if not m:
            continue
        c, rst, iv, ia, dv, dw, da, idn, ddn, rd, ir, dr, st, sd = m.groups()
        vis.append(dict(cyc=int(c), rst_n=int(rst), i_valid=int(iv), i_addr=int(ia), d_valid=int(dv), d_we=int(dw),
                        d_addr=int(da), i_done=int(idn), d_done=int(ddn)))
        gt.append(dict(cyc=int(c), i_ready=int(ir), d_ready=int(dr), state=int(st), sel_d=sd))
    return vis, gt


def observe(vis, lat, random_mode, wait_warn=None):
    lo, hi = (1, 2 * lat - 1) if random_mode else (lat, lat)
    viol, txs = [], []
    busy = None            # (accept_cycle, owner)
    prev = None
    held = {"I": None, "D": None}   # fields captured when valid first seen, until done
    idle_gap_ok = True
    for r in vis:
        c = r["cyc"]
        if not r["rst_n"]:
            busy = None; held = {"I": None, "D": None}; prev = r
            if r["i_done"] or r["d_done"]:
                viol.append(("DONE_IN_RESET", c, ""))
            continue
        # ---- request stability / cancellation (stimulus legality; not a DUT verdict)
        for p, v, f in (("I", r["i_valid"], (r["i_addr"],)), ("D", r["d_valid"], (r["d_we"], r["d_addr"]))):
            if held[p] is not None:
                if not v:
                    viol.append(("STIMULUS_CANCEL_" + p, c, "valid dropped before done"))
                    held[p] = None
                elif held[p] != f:
                    viol.append(("STIMULUS_UNSTABLE_" + p, c, f"{held[p]}->{f}"))
            if v and held[p] is None:
                held[p] = f
        done = {"I": r["i_done"], "D": r["d_done"]}
        # ---- acceptance inference: idle and a valid request -> accepted this cycle, D priority
        if busy is None and (r["d_valid"] or r["i_valid"]):
            busy = (c, "D" if r["d_valid"] else "I")
        # ---- completion checks
        ndone = done["I"] + done["D"]
        if ndone:
            if busy is None:
                viol.append(("EARLY_OR_SPURIOUS_DONE", c, "done with no outstanding request"))
            else:
                acc, own = busy
                other = "I" if own == "D" else "D"
                lat_seen = c - acc
                if done[other]:
                    viol.append(("WRONG_OWNER", c, f"done on {other}, owner by policy is {own} (accepted {acc})"))
                if done[own]:
                    if lat_seen < lo:
                        viol.append(("EARLY_DONE", c, f"latency {lat_seen} < {lo}"))
                    elif lat_seen > hi:
                        viol.append(("LATE_DONE", c, f"latency {lat_seen} > {hi}"))
                    txs.append((acc, own, c))
                busy = None
                for p in ("I", "D"):
                    if done[p]:
                        held[p] = None
            if ndone > 1:
                viol.append(("DUPLICATE_DONE", c, "both done pulses"))
        # a done that stays high two cycles in a row is a duplicate completion
        if prev is not None and prev["rst_n"] and ((prev["i_done"] and r["i_done"]) or (prev["d_done"] and r["d_done"])):
            viol.append(("DUPLICATE_DONE", c, "done held for two cycles"))
        # ---- missing completion: deadline exceeded
        if busy is not None and c - busy[0] >= hi:
            if c - busy[0] > hi:
                viol.append(("MISSING_DONE", c, f"owner {busy[1]} accepted {busy[0]}, no done within {hi}"))
                busy = None
        prev = r
    if busy is not None and vis and vis[-1]["cyc"] - busy[0] > hi:
        viol.append(("MISSING_DONE_AT_END", vis[-1]["cyc"], str(busy)))
    return viol, txs


def truth_transactions(vis, gt):
    """Ground-truth acceptance/ownership from the recorded `ready` pulses (hidden from the observer) and visible done."""
    acc = []
    for g in gt:
        if g["d_ready"]:
            acc.append((g["cyc"], "D"))
        elif g["i_ready"]:
            acc.append((g["cyc"], "I"))
    return acc
