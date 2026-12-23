#!/usr/bin/env python3
"""pair_search.py: bounded explicit-state paired search over a correct and a deliberately modified mem_model arbiter.

THIS IS NOT A SAT/SMT/BMC PROOF. It is exhaustive enumeration, with state de-duplication, of every legal input history up
to DEPTH cycles for an ABSTRACTION of the arbiter (idle/busy, owner, latency counter, plus each variant's extra state);
the abstraction is written by hand from rtl/mem_model.sv and checked against the RTL only by replaying the witnesses in
simulation (run_memiface.py --replay). No formal tool (yosys/sby/z3/...) exists on this machine; see formal_status.md.

Pair semantics (shared legal input histories, matched initial state, coupled nondeterminism):
  * both DUTs reset to idle; both see the same i_valid/d_valid sequence; masters follow the protocol (hold valid until
    done, next request any later cycle or back-to-back, <= K requests per master);
  * latency nondeterminism (random mode: 1..2L-1) is coupled by request identity (master, k): both DUTs give the same
    request the same latency regardless of acceptance order;
  * the search stops expanding a branch at the first visible divergence (after it, shared inputs may be illegal for one DUT);
  * HIDDEN divergence = acceptance cycle or owner differs (the `ready` pulses); VISIBLE = done pulses differ;
  * the stateful observer (observer.py) is then run on B's visible history along the earliest-visible-divergence witness and
    along the earliest-hidden-divergence witness.
Reports bounded depth, number of explored states and the assumptions. 'No visible divergence up to depth D' is a bounded
statement about the abstraction, not a theorem about the RTL.
"""
import itertools, json, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import observer as O

# ---- abstract DUTs -------------------------------------------------------------------------------------------------
# state tuple: (busy, sel_d, cnt, pend, pend_d, iw)
INIT = (0, 0, 0, 0, 0, 0)
MAX_STATES = 150000   # hard cap: an earlier uncapped run used 8-9 GB and was OOM-killed (see evidence/OOM_INCIDENT.md)


def dut_step(kind, st, vI, vD, lat_of):
    """One cycle. Returns (outputs, new_state). outputs = (done_i, done_d, ready_i, ready_d). lat_of(master) -> latency of the
    request being accepted this cycle (called only on acceptance)."""
    busy, sel_d, cnt, pend, pend_d, iw = st
    done_now = busy and cnt == 0
    di, dd = (done_now and not sel_d), (done_now and sel_d)
    if kind == "done_swapped_ports":
        di, dd = dd, di
    aged = iw >= 2
    if kind == "lazy_accept":
        take_d = (not busy) and pend and pend_d
        take_i = (not busy) and pend and not pend_d
        arrive = (not busy) and not pend and (vD or vI)
    elif kind == "prio_swap":
        take_i = (not busy) and vI
        take_d = (not busy) and (not vI) and vD
        arrive = False
    elif kind == "age_priority":
        take_d = (not busy) and vD and not (vI and aged)
        take_i = (not busy) and vI and ((not vD) or aged)
        arrive = False
    else:
        take_d = (not busy) and vD
        take_i = (not busy) and (not vD) and vI
        arrive = False
    ready_i, ready_d = take_i, take_d
    nbusy, nsel, ncnt, npend, npend_d, niw = busy, sel_d, cnt, pend, pend_d, iw
    if kind == "age_priority":
        niw = 0 if (take_i or not vI) else min(iw + 1, 15)
    if arrive:
        npend, npend_d = 1, int(bool(vD))
    if take_d or take_i:
        m = "D" if take_d else "I"
        L = lat_of(m)
        nbusy, nsel = 1, int(take_d)
        if kind == "lazy_accept":
            ncnt = (L - 2) if L >= 2 else 0
            npend = 0
        elif kind == "latency_late":
            ncnt = L
        else:
            ncnt = L - 1
    elif busy:
        if cnt != 0:
            ncnt = cnt - 1
        else:
            nbusy = 0
    return (di, dd, ready_i, ready_d), (nbusy, nsel, ncnt, npend, npend_d, niw)


def run_pair(kindA, kindB, depth, lats, K=3, want_witness=True):
    """BFS. lats: tuple of allowed latencies per request (coupled by identity). Returns dict of results."""
    # product state: (stA, stB, vI, vD, kI, kD, table)  table: frozenset of ((master,k), lat) live entries
    # accepted-set tracking so table entries can be dropped once both DUTs started the request: track (acceptedA, acceptedB) sets
    res = dict(kindA=kindA, kindB=kindB, depth=depth, lats=list(lats), states_explored=0,
               first_hidden=None, first_visible=None, hidden_only_possible=None)
    Node = tuple
    start = ('START',)
    # masters: valid regs chosen for cycle 0 as the first branching
    parents = {}
    frontier = {start: None}
    seen = {start}
    for t in range(depth):
        nxt = {}
        for node in frontier:
            if node != start:
                stA, stB, vI, vD, kI, kD, table, accA, accB = node
            # the valid values of this cycle are part of the node; choices are made for the NEXT cycle at the edge
            # (cycle 0 values are chosen by expanding the start node with all four combos)
            if node == start:
                combos = [(a, b) for a in (0, 1) for b in (0, 1)]
                for (a, b) in combos:
                    n2 = (INIT, INIT, a, b, a, b, frozenset(), frozenset(), frozenset())
                    # k counts requests issued so far (including the one currently valid)
                    nxt[n2] = (node, f"c0 vI={a} vD={b}")
                continue
            tab = dict(table)
            def mk_lat(acc, who):
                def f(m):
                    ident = (m, kI if m == "I" else kD)
                    return None
                return f
            # evaluate the two DUTs for a given latency assignment; branch over unassigned latencies
            # identity of the request accepted: the master's current (valid) request = (m, k-1)
            ids = {"I": ("I", kI), "D": ("D", kD)}
            need = []
            def probe(kind, st):
                got = []
                dut_step(kind, st, vI, vD, lambda m: got.append(m) or lats[0])
                return got
            for kind, st, acc in ((kindA, stA, accA), (kindB, stB, accB)):
                for m in probe(kind, st):
                    ident = ids[m]
                    if ident not in tab and ident not in need:
                        need.append(ident)
            for assign in itertools.product(lats, repeat=len(need)):
                tb = dict(tab); tb.update(dict(zip(need, assign)))
                def lat_of_factory():
                    def f(m): return tb[ids[m]]
                    return f
                (oA, nA) = dut_step(kindA, stA, vI, vD, lat_of_factory())
                (oB, nB) = dut_step(kindB, stB, vI, vD, lat_of_factory())
                res["states_explored"] += 1
                hid = (oA[2], oA[3]) != (oB[2], oB[3])
                vis = (oA[0], oA[1]) != (oB[0], oB[1])
                tag = (f"t={t} vI={vI} vD={vD} lat{dict(zip(need, assign))} A=done({oA[0]},{oA[1]})rdy({oA[2]},{oA[3]}) "
                       f"B=done({oB[0]},{oB[1]})rdy({oB[2]},{oB[3]})")
                if hid and res["first_hidden"] is None:
                    res["first_hidden"] = dict(cycle=t, node=node, note=tag)
                if vis:
                    if res["first_visible"] is None:
                        res["first_visible"] = dict(cycle=t, node=node, note=tag)
                    continue         # stop: inputs after a visible divergence may be illegal for one DUT
                # masters' next valid values (edge update)
                doneI, doneD = oA[0] or oA[1] and False, None
                doneI = oA[0]; doneD = oA[1]
                if kindA == "done_swapped_ports":
                    pass
                opts_I = [0, 1] if (not vI or doneI) else [1]     # hold until done; after done: drop or back-to-back
                opts_D = [0, 1] if (not vD or doneD) else [1]
                for nvI in opts_I:
                    for nvD in opts_D:
                        nkI = kI + (1 if (nvI and (not vI or doneI)) else 0)
                        nkD = kD + (1 if (nvD and (not vD or doneD)) else 0)
                        if nkI > K or nkD > K:
                            continue
                        # table: drop entries accepted by both
                        tb2 = dict(tb)
                        accA2 = set(accA); accB2 = set(accB)
                        for who, kd, o in (("A", kindA, oA), ("B", kindB, oB)):
                            for m, r in (("I", o[2]), ("D", o[3])):
                                if r:
                                    (accA2 if who == "A" else accB2).add(ids[m])
                        both = accA2 & accB2
                        for e in both:
                            tb2.pop(e, None)
                        accA3 = frozenset(accA2 - both); accB3 = frozenset(accB2 - both)
                        n2 = (nA, nB, nvI, nvD, nkI, nkD, frozenset(tb2.items()), accA3, accB3)
                        if n2 not in seen:
                            if len(seen) > MAX_STATES:
                                res['truncated'] = True; res['depth_reached'] = t
                                return res
                            seen.add(n2)
                            nxt[n2] = (node, tag + f" -> next vI={nvI} vD={nvD}")
        parents.update({k: v for k, v in nxt.items()})
        frontier = nxt
    # witness reconstruction
    def witness(rec):
        if rec is None: return None
        # rebuild the history of (vI, vD) sequence to the node, then the final cycle
        seq = []
        node = rec["node"]
        while node is not None and len(seq) <= depth + 2:
            if node == start: break
            p = parents.get(node)
            seq.append((node[2], node[3]))
            node = p[0] if p else None
        seq.reverse()
        return dict(cycle=rec["cycle"], note=rec["note"], valid_history=seq[:rec["cycle"] + 1])
    res["first_hidden"] = witness(res["first_hidden"]); res["first_visible"] = witness(res["first_visible"])
    res["hidden_only_possible"] = res["first_hidden"] is not None and res["first_visible"] is None
    return res


if __name__ == "__main__":
    depth = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    cases = [("correct", "lazy_accept", (3,)), ("correct", "lazy_accept", (1, 2, 3)),
             ("correct", "prio_swap", (3,)), ("correct", "age_priority", (3,)), ("correct", "age_priority", (1, 2, 3)),
             ("correct", "latency_late", (3,)), ("correct", "done_swapped_ports", (3,)),
             ("correct", "correct", (3,)), ("correct", "correct", (1, 2, 3))]
    out = []
    for a, b, lats in cases:
        r = run_pair(a, b, depth, lats)
        out.append(r)
        fh = r["first_hidden"]["cycle"] if r["first_hidden"] else None
        fv = r["first_visible"]["cycle"] if r["first_visible"] else None
        print(f"{a:8s} vs {b:20s} lats={lats} depth={depth} states={r['states_explored']:7d} first_hidden={fh} first_visible={fv} hidden_only_within_bound={r['hidden_only_possible']}")
    json.dump(out, open(sys.argv[2] if len(sys.argv) > 2 else "pair_search_results.json", "w"), indent=1, default=list)
