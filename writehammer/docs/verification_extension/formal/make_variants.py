"""make_variants.py OUT_DIR: writes mem_model_a.sv (unmodified rtl/mem_model.sv, module renamed mem_model_a) and one
mem_model_b_<V>.sv per variant of memiface/run_memiface.py (patch applied exactly once per hunk, module renamed
mem_model_b), plus two formal-only controls. The RTL under test is never edited in place."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "memiface"))
import run_memiface as RM
RTL = os.path.join(HERE, "..", "..", "..", "rtl", "mem_model.sv")
src = open(RTL).read()
out = sys.argv[1]
os.makedirs(out, exist_ok=True)

def write(name, patches, mod):
    s = src
    for old, new in patches:
        assert s.count(old) == 1, (name, old[:60], s.count(old))
        s = s.replace(old, new)
    s = re.sub(r"\bmodule mem_model\b", f"module {mod}", s)
    # formal observation port only (no logic change): the internal acceptance event = the edge where the request is latched
    s = s.replace("    output logic [8*LINE_BYTES-1:0] d_rdata\n);", "    output logic [8*LINE_BYTES-1:0] d_rdata,\n    output logic                    dbg_accept\n);", 1)
    s = s.replace("endmodule", "    assign dbg_accept = (state == IDLE) && (take_d || take_i);\nendmodule")
    open(os.path.join(out, f"{mod}_{name}.sv" if mod.endswith("_b") else f"{mod}.sv"), "w").write(s)

write("A", [], "mem_model_a")
for v, p in RM.VARIANTS.items():
    write(v, p, "mem_model_b")
# formal-only control: fault whose trigger needs an ILLEGAL input history (a master drops valid while its request is in
# flight): done is suppressed once when that happens. Unreachable under the legal-master assumptions.
UNREACH = [("assign d_done = done_now && sel_d;", "logic illegal_seen;\n    always_ff @(posedge clk or negedge rst_n) if (!rst_n) illegal_seen <= 1'b0; else if (state == BUSY && sel_d && !d_valid && !done_now) illegal_seen <= 1'b1;\n    assign d_done = done_now && sel_d && !illegal_seen;")]
write("UNREACH", UNREACH, "mem_model_b")
print("variants:", sorted(os.listdir(out)))
